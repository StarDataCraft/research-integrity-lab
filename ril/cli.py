"""Command line.

  ril check PATH            inspect your own project; executes nothing
  ril trace SCRIPT          run one script in the sandbox and follow rows through scikit-learn
  ril audit audit.json ...  run full audits and write their reports
  ril replay audit.json ... re-derive every verdict and fail if one changed
  ril marked-copy           typeset the marked copy (needs Chrome)
  ril queue | ledger | portfolio
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import leakage, prioritize, report, runner, stats
from .audit import Audit
from .ingest import ingest
from .ledger import Ledger
from .model import Finding, Kind, Source, Status


def parse_sizes(items):
    return {k: int(v) for k, v in (i.split("=", 1) for i in items or ())}


def check(path, sizes=None):
    ing = ingest(path)
    found = stats.review_claims(ing, sizes)
    for f, info in ing.scripts.items():
        if "source" in info:
            found += leakage.scan_code(f, info["source"])

    class Ctx:      # the reviewers that need no execution
        root, findings = ing.root, found
    Ctx.ing = ing
    from .review import methodology, novelty, software
    out = []
    for fn in (methodology, software, novelty):
        out += list(fn(Ctx))
    keys = {f.key() for f in out}
    return ing, out + [f for f in found if f.key() not in keys]


def trace(script, args=(), python=None, timeout=300):
    script = Path(script).resolve()
    rec = runner.run(["python", "ril_tracer.py", script.name, *args], script.parent, python=python, timeout=timeout,
                     overlay={"ril_tracer.py": Path(__file__).parent / "tracer.py"}, label="trace")
    line = next((l for l in rec["stdout"].splitlines() if l.startswith("RIL-TRACE ")), None)
    found = [Finding(t["check"], t["message"], "confirmed", "mechanical", "high", Source(script.name, t["line"]), "tracer", evidence=t["evidence"])
             for t in json.loads(line[10:])] if line else []
    return rec, found


def show(found):
    for f in sorted(found, key=lambda f: (f.certainty != "confirmed", {"high": 0, "medium": 1, "low": 2}[f.severity])):
        print(f"{f.certainty:9} {f.severity:6} {str(f.source or ''):32} {f.check}: {f.message}\n{'':17} -> {f.action}")


def run_audits(paths, ledger, results, fresh=False):
    out = []
    for p in paths:
        a = Audit(p, ledger, results, fresh).all()
        out.append(a)
        st = [ledger.status(c.id)[0] for c in a.ing.claims]
        print(f"{a.name}: {len(st)} claims; " + ", ".join(f"{st.count(s)} {s.value.replace('_', ' ')}" for s in report.ORDER if s in st))
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(prog="ril", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--db", default="results/ledger.sqlite")
    ap.add_argument("--results", default="results")
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("check"); c.add_argument("path"); c.add_argument("--size", action="append", metavar="COLUMN=N", help="test cases behind a table column, or *=N")
    c.add_argument("--format", choices=["text", "sarif", "github", "json"], default="text"); c.add_argument("--fail-on", choices=["never", "confirmed", "any"], default="never")
    t = sub.add_parser("trace"); t.add_argument("script"); t.add_argument("args", nargs="*"); t.add_argument("--timeout", type=int, default=300)
    for name in ("audit", "replay"):
        s = sub.add_parser(name); s.add_argument("specs", nargs="+"); s.add_argument("--fresh", action="store_true", help="ignore stored run records and execute everything again")
    q = sub.add_parser("queue"); q.add_argument("project", nargs="?"); q.add_argument("-n", type=int, default=10)
    l = sub.add_parser("ledger"); l.add_argument("claim", nargs="?", help="claim id; without it, list all")
    sub.add_parser("portfolio")
    k = sub.add_parser("marked-copy"); k.add_argument("out", nargs="?", default="docs/marked-copy.pdf")
    a = ap.parse_args(argv)

    if a.cmd == "check":
        ing, found = check(a.path, parse_sizes(a.size))
        if a.format == "text":
            print(f"{len(ing.claims)} testable claims in {len(ing.documents)} documents, {len(ing.scripts)} scripts read, {len(found)} findings.\n")
            show(found)
            for s, cl in prioritize.queue(ing.claims, found)[:5]:
                print(f"\nverify next ({s['score']}): {cl.source}  {cl.text[:110]}")
                for x in cl.attrs["questions"][:2]:
                    print(f"    ? {x}")
        elif a.format == "github":
            print("\n".join(report.github_annotations(found)))
        else:
            print(json.dumps(report.sarif(found) if a.format == "sarif" else [f.to_dict() for f in found], indent=1, ensure_ascii=False))
        return int(a.fail_on == "any" and bool(found) or a.fail_on == "confirmed" and any(f.certainty == "confirmed" and f.severity != "low" for f in found))
    if a.cmd == "trace":
        rec, found = trace(a.script, a.args, timeout=a.timeout)
        print(f"{rec['diagnosis']}: {rec['diagnosis_reason']}  [{rec['isolation']}]")
        show(found)
        return int(bool(found))

    if a.cmd == "replay":
        led, changed = Ledger(), []
        for au in run_audits(a.specs, led, a.results, a.fresh):
            f = Path(a.results) / au.name / "claims.lock.json"
            changed += [f"{au.name}: {d}" for d in report.diff_lock(json.loads(f.read_text()), report.lock(led, au.name))]
            fresh = sum(not r["reused"] for r in au.runs.values())
            print(f"  {fresh} runs executed now, {len(au.runs) - fresh} taken from stored records")
        print("\n".join(changed) if changed else "Every verdict is unchanged.")
        return int(bool(changed))

    led = Ledger(a.db)
    if a.cmd == "audit":
        for au in run_audits(a.specs, led, a.results, a.fresh):
            d = Path(a.results) / au.name
            st = {c.id: led.status(c.id)[0] for c in au.ing.claims}
            pending = [r for r in prioritize.queue(au.ing.claims, au.findings, st) if st[r[1].id] in (Status.NOT_EVALUATED, Status.INCONCLUSIVE, Status.SUPPORTED)]
            report.write_json(d / "claims.lock.json", report.lock(led, au.name))
            (d / "AUDIT.md").write_text(report.audit_md(led, au.name, pending))
            report.write_json(d / "findings.sarif", report.sarif(led.findings(au.name)))
            (d / "badge.svg").write_text(report.badge(list(st.values())))
    elif a.cmd == "queue":
        cl = led.nodes(a.project, Kind.CLAIM)
        for s, n in prioritize.queue(cl, led.findings(a.project) if a.project else (), {c.id: led.status(c.id)[0] for c in cl})[:a.n]:
            print(f"{s['score']:6} {n.project:18} {n.source}  {n.text[:90]}\n       " + "; ".join(f"{k} {v['level']} ({v['why']})" for k, v in s["factors"].items()))
    elif a.cmd == "ledger":
        if a.claim:
            print(json.dumps(led.entry(a.claim) | dict(history=led.history(a.claim)), indent=1, ensure_ascii=False))
        else:
            for n in led.nodes(kind=Kind.CLAIM):
                print(f"{n.id}  {led.status(n.id)[0].value:32} {n.source}  {n.text[:80]}")
    elif a.cmd == "marked-copy":
        from .markedcopy import build
        print(build(led, json.loads((Path(a.results) / "evaluation.json").read_text()), Path("docs/summary.zh.html").read_text(), Path(a.out)))
    elif a.cmd == "portfolio":
        for p, meta in led.projects().items():
            st = [led.status(n.id)[0] for n in led.nodes(p, Kind.CLAIM)]
            print(f"{p:18} {meta['repo']}@{meta['commit'][:8]}  " + ", ".join(f"{st.count(s)} {report.LABEL[s].lower()}" for s in report.ORDER if s in st))
    return 0


if __name__ == "__main__":
    sys.exit(main())
