import csv
import json

import numpy as np
import pytest

from ril import leakage, runner, stats
from ril.cli import check, main, trace
from ril.ingest import classify_sentence, ingest
from ril.ledger import Ledger
from ril.model import Direction as D, Evidence, Kind, Node, Source, Status, Strength as S, decide_status
from ril.report import diff_lock, sarif
from ril.stress import challenge

ev = lambda d, s=S.EXECUTED: Evidence("c", d, s, f"{d}{s}")


@pytest.mark.parametrize("evidence,status", [
    ([], Status.NOT_EVALUATED),
    ([ev(D.NEUTRAL)], Status.INCONCLUSIVE),                                  # a failed run is not a refutation
    ([ev(D.CONTRADICTS, S.HEURISTIC)], Status.NOT_EVALUATED),                # a pattern match moves nothing
    ([ev(D.SUPPORTS, S.SAVED_OUTPUT)], Status.SUPPORTED),
    ([ev(D.SUPPORTS)], Status.VERIFIED),
    ([ev(D.CONTRADICTS)], Status.CONTRADICTED),
    ([ev(D.SUPPORTS), ev(D.THREATENS)], Status.PARTIAL),                     # right number, wrong meaning
    ([ev(D.SUPPORTS), ev(D.CONTRADICTS)], Status.PARTIAL),
    ([ev(D.THREATENS)], Status.INCONCLUSIVE),
    ([ev(D.SUPPORTS, S.SAVED_OUTPUT), ev(D.CONTRADICTS)], Status.CONTRADICTED)])
def test_status_rules(evidence, status):
    assert decide_status(evidence)[0] == status


def test_ledger_keeps_history(tmp_path):
    c = Node(Kind.CLAIM, "p", "accuracy is 0.9", Source("README.md", 3), {"types": ["metric"]})
    led = Ledger(tmp_path / "l.sqlite")
    led.add_project("p", {}); led.add_nodes([c])
    led.add_evidence(Evidence(c.id, D.SUPPORTS, S.EXECUTED, "run 1"))
    led.add_evidence(Evidence(c.id, D.THREATENS, S.EXECUTED, "duplicate rows"))
    again = Ledger(tmp_path / "l.sqlite")
    assert [h[0] for h in again.history(c.id)] == ["not_evaluated", "independently_verified", "partially_verified"]
    assert again.entry(c.id)["threats"] == ["duplicate rows"]
    with pytest.raises(KeyError):
        led.add_evidence(Evidence("nope", D.SUPPORTS, S.EXECUTED, "x"))


@pytest.mark.parametrize("claimed,measured,verdict", [
    ("4.09", 4.0857, "exact"), ("19.4", 19.479, "truncated"), ("70.4", 70.527, "last_digit"), ("32", 63, "outside"), ("32", 33, "outside"),
    ("4.09", [4.24, 3.89, 3.84, 3.79, 4.73], "inside_spread"), ("4.09", [4.24, 3.89], "outside"), ("13,334", 13344, "outside"), ("4.07e-03", 0.00407, "exact")])
def test_compare(claimed, measured, verdict):
    assert runner.compare(claimed, measured)["verdict"] == verdict


def test_statistics_against_known_values():
    lo, hi = stats.wilson(8, 10)
    assert (round(lo, 4), round(hi, 4)) == (0.4902, 0.9433)
    assert stats.holm([0.01, 0.04, 0.03]) == pytest.approx([0.03, 0.06, 0.06])
    assert stats.two_proportion_p(.8, 1000, .8, 1000) == 1
    assert stats.mcnemar_p(10, 0) == pytest.approx(2 / 1024)
    assert stats.count_matches_percent("5.00%", 102, 2007)[0] is False and stats.count_matches_percent("4.09%", 82, 2007)[0]
    assert not stats.possible_percent("33.0", 10) and stats.possible_percent("30.0", 10)
    assert stats.expected_max_noise(.9, 10000, 2) == pytest.approx(0.003 / np.sqrt(np.pi), rel=1e-3)
    assert stats.seeds_needed(1, 1) == 17                                     # textbook value for d = 1, 80% power
    assert stats.majority_check(.95, [95, 5]) and not stats.majority_check(.99, [95, 5])


def test_claims_and_non_claims():
    assert "comparison" in classify_sentence("This method improves accuracy by 5%.")["types"]
    assert classify_sentence("Please install version 3.5 first.") is None and classify_sentence("Is accuracy 90%?") is None


def test_locations(tmp_path):
    (tmp_path / "README.md").write_text("# T\n\nIntro.\n\n| Model | Accuracy |\n|---|---|\n| A | 0.91 |\n")
    c, = ingest(tmp_path).claims
    assert (c.source.line, c.attrs["row"], c.source.section) == (7, "A", "T")


def test_data_overlap_is_counted():
    X = np.arange(40.).reshape(20, 2)
    f = {x.check: x for x in leakage.check_data(X[:15], X[12:], groups=(["a"], ["b"]), dates=([1, 5], [3]))}
    assert f["duplicate_rows_across_split"].evidence["test_rows_in_train"] == 3
    assert "temporal_overlap" in f and "group_overlap" not in f and all(x.certainty == "confirmed" for x in f.values())


def test_sandbox_blocks_network_and_keeps_source_untouched(tmp_path):
    (tmp_path / "a.py").write_text("import os,socket\nopen('new.txt','w').write('x')\ntry:\n s=socket.create_connection(('1.1.1.1',53),2);print('OPEN')\nexcept OSError:print('closed')")
    r = runner.run(["python", "a.py"], tmp_path)
    assert r["stdout"] == "closed\n" and "new.txt" in r["new_files"] and not (tmp_path / "new.txt").exists()


@pytest.mark.parametrize("src,want", [("import no_such_pkg", "missing_dependency"), ("open('data/x.csv')", "missing_dataset"), ("import time;time.clock()", "environment_failure"),
                                      ("1/0", "implementation_failure"), ("import logging;logging.error('job failed! reason: x')", "silent_failure"), ("while 1: pass", "resource_limit")])
def test_failures_are_told_apart(tmp_path, src, want):
    (tmp_path / "m.py").write_text(src)
    assert runner.run(["python", "m.py"], tmp_path, timeout=3)["diagnosis"] == want


BASE = "import numpy as np\nfrom sklearn.model_selection import train_test_split\nfrom sklearn.preprocessing import StandardScaler\nfrom sklearn.linear_model import LogisticRegression\nr=np.random.default_rng(0);X=r.normal(size=(200,4));y=(X[:,0]>0)*1\n"


def test_tracer_sees_through_indirection_and_spares_clean_code(tmp_path):
    (tmp_path / "bad.py").write_text(BASE + "def f(t): return StandardScaler().fit(t).transform(t)\na,b,c,d=train_test_split(f(X),y)\nLogisticRegression().fit(a,c).score(b,d)")
    (tmp_path / "ok.py").write_text(BASE + "a,b,c,d=train_test_split(X,y)\ns=StandardScaler().fit(a)\nLogisticRegression().fit(s.transform(a),c).score(s.transform(b),d)")
    assert [f.check for f in trace(tmp_path / "bad.py")[1]] == ["transformer_saw_test_rows"]
    assert trace(tmp_path / "ok.py")[1] == []
    assert not [f for f in leakage.scan_code("ok.py", (tmp_path / "ok.py").read_text())]


def test_results_table():
    rows = list(csv.DictReader("method,seed,accuracy\na,0,.80\na,1,.82\na,2,.78\nb,0,.81\nb,1,.83\nb,2,.79".splitlines()))
    assert [f.check for f in stats.review_results(rows, baseline="a")] == ["difference_within_noise"]


def test_stress_catches_a_single_giveaway_feature_and_respects_budget():
    r = np.random.default_rng(0); y = r.integers(0, 2, 200)
    from sklearn.linear_model import LogisticRegression
    X = np.c_[r.normal(size=(200, 3)), y + r.normal(scale=.01, size=200)]
    assert {c["name"]: c["result"] for c in challenge(LogisticRegression(), X, y, 1.0)}["drop_strongest_feature"] == "claim_challenged"
    assert {c["result"] for c in challenge(LogisticRegression(), X, y, 1.0, budget_s=-1)} == {"not_run"}


def test_cli_and_replay_diff(tmp_path, capsys):
    (tmp_path / "README.md").write_text("The method improves accuracy by 5%.\n")
    (tmp_path / "t.py").write_text(BASE + "X=StandardScaler().fit_transform(X)\na,b,c,d=train_test_split(X,y)\n")
    assert main(["check", str(tmp_path), "--fail-on", "any", "--format", "github"]) == 1
    assert "::warning file=t.py,line=6" in capsys.readouterr().out
    assert sarif(check(tmp_path)[1])["runs"][0]["results"]
    one = lambda s: {"claims": [dict(id="1", at="R:1", quote="q", status=s)]}
    assert diff_lock(one("a"), one("a")) == [] and "a -> b" in diff_lock(one("a"), one("b"))[0]


def test_audits_bind_measurements_and_hold_no_verdicts():
    from pathlib import Path
    for f in Path(__file__).parents[1].glob("audits/*/audit.json"):
        spec = json.loads(f.read_text())
        assert len(spec["commit"]) == 40 and not any({"status", "verdict"} & set(c) for c in spec["checks"])
