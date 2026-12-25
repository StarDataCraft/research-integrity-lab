"""Experiment 2: are injected errors found, and is clean work left alone?

Reported per layer, because the layers cost and prove different things: `static` reads
text only, `trace` runs the script and follows rows, `numbers` recomputes statistics."""
import csv
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from controlled import build  # noqa: E402
from ril import stats  # noqa: E402
from ril.cli import check, trace  # noqa: E402

ANSWERS = {   # which findings count as having identified the injected error
 "preprocessing_before_split": {"preprocessing_before_split", "transformer_saw_test_rows"},
 "selection_before_split": {"preprocessing_before_split", "transformer_saw_test_rows"},
 "tuned_on_test": {"test_set_selection", "test_set_scored_repeatedly"},
 "trained_on_test": {"train_on_test", "model_saw_test_rows"},
 "duplicates_across_split": {"oversampling_before_split", "model_saw_test_rows"},
 "scored_on_training_data": {"evaluated_on_training_data", "scored_on_training_rows"},
 "target_leakage": {"target_leakage", "feature_equals_target"}, "temporal_leakage": {"temporal_leakage"},
 "group_overlap": {"group_overlap"}, "too_few_runs": {"too_few_runs"}, "difference_within_noise": {"difference_within_noise"}, "best_of_many": {"difference_within_noise"},
 "misleading_aggregate": {"misleading_aggregate"}, "unequal_datasets": {"unequal_datasets"},
 "causal_wording": {"unsupported_causal_wording"}, "percent_count_mismatch": {"percent_count_mismatch"},
 "ambiguous_percentage": {"absolute_or_relative"}, "leaderboard_overread": {"leaderboard_resolution"}}
ERROR_CHECKS = set().union(*ANSWERS.values())     # findings that assert an error; advice such as 'no dependency file' is not counted


def one(d, truth):
    err, layers = truth["injected"], {}
    sizes = {"*": 2000, "test": 2000} if truth["kind"] == "text" else None
    _, found = check(d, sizes)
    hits = {f.check for f in found if f.check in ERROR_CHECKS}
    if err == "leaderboard_overread" or truth["kind"] == "text":       # resolution finding counts only if some pair is tied
        hits -= {f.check for f in found if f.check == "leaderboard_resolution" and not f.evidence["tied"]}
    layers["static"] = sorted(hits) if truth["kind"] == "script" else []
    numbers = sorted(hits) if truth["kind"] != "script" else []
    if truth["kind"] == "table":
        rows = list(csv.DictReader(open(d / "results.csv")))
        fs = stats.review_results(rows, dataset="dataset", baseline="baseline")
        numbers = sorted({f.check for f in fs if f.check in ERROR_CHECKS})
    layers["numbers"] = numbers
    layers["trace"] = sorted({f.check for f in trace(d / "train.py")[1]}) if truth["kind"] == "script" else []
    want = ANSWERS.get(err, set())
    return dict(case=d.name, injected=err, **layers, found_by=[k for k, v in layers.items() if want & set(v)],
                any_error_reported=any(layers.values()))


def run(source=None):
    with tempfile.TemporaryDirectory() as t:
        truth = build(t, source) if source else build(t)
        with ThreadPoolExecutor(2) as ex:
            rows = list(ex.map(lambda k: one(Path(t) / k, truth[k]), truth))
    bad, clean = [r for r in rows if r["injected"]], [r for r in rows if not r["injected"]]
    script = [r for r in bad if r["case"].endswith(("__plain", "__disguised", "__fresh"))]
    share = lambda rs, l=None: dict(found=sum(bool(r["found_by"]) if l is None else l in r["found_by"] for r in rs), of=len(rs))
    return dict(rows=rows, summary=dict(
        injected=share(bad), scripts_static=share(script, "static"), scripts_trace=share(script, "trace"),
        plain=share([r for r in script if r["case"].endswith("plain")]), disguised=share([r for r in script if r["case"].endswith("disguised")]),
        disguised_static=share([r for r in script if r["case"].endswith("disguised")], "static"),
        disguised_trace=share([r for r in script if r["case"].endswith("disguised")], "trace"),
        clean_flagged=dict(found=sum(r["any_error_reported"] for r in clean), of=len(clean)),
        missed=[r["case"] for r in bad if not r["found_by"]], false_alarms=[r["case"] for r in clean if r["any_error_reported"]]))


if __name__ == "__main__":
    import json
    from controlled_fresh import cases as fresh
    r = run(fresh if "--fresh" in sys.argv else None)
    print(json.dumps(r["summary"], indent=1))
    for x in r["rows"]:
        print(x["case"], x["found_by"], {k: x[k] for k in ("static", "numbers", "trace") if x[k]})
