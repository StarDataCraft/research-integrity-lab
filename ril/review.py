"""The review committee: six reviewers, each reading the same evidence with one question.

A reviewer is a function, not a persona. It must point at a location or a run, or stay
silent. Reviewers read each other's raw evidence, so agreement between two of them is
not independent confirmation, and the report never counts votes."""
from __future__ import annotations

import ast
import re

from .model import Direction as D, Finding, Kind, Status, Strength as S

SEV = {"high": 0, "medium": 1, "low": 2}


def methodology(a):
    for f in a.findings:
        if f.reviewer == "methodology":
            yield f
    tables = {}
    for c in a.ing.claims:
        if "table_cell" in c.attrs["types"]:
            tables.setdefault(c.source.file, []).append(c)
    for doc, cs in tables.items():
        text = (a.root / doc).read_text(errors="replace")
        if m := re.search(r"[^.\n]*haven't yet tested[^.\n]*|[^.\n]*not (?:been )?verified[^.\n]*", text, re.I):
            yield Finding("untested_submissions", f"The authors say these {len(cs)} table values were not checked by them.", "confirmed", "mechanical", "medium",
                          cs[0].source, action="Treat each row as a claim by its submitter.", evidence=dict(statement=re.sub(r"[*_]|\s+", " ", m.group(0)).strip()[:140]))
    for f, info in a.ing.scripts.items():
        src = info.get("source", "")
        if re.search(r"eval_split\('test'\)|evaluate\(.*eval_input|score\(self\.Xt", src) and not re.search(r"valid(ation)?_|X_val|\bval_", src):
            ln = next(i for i, l in enumerate(src.splitlines(), 1) if re.search(r"eval_split\('test'\)|evaluate\(|score\(self\.Xt", l))
            yield Finding("no_validation_split", "The script reports test performance and defines no validation split, so any tuning had only test data to look at.",
                          source=_src(a, f, ln), severity="medium", action="Say how settings were chosen; hold out a validation split.")


def statistical(a):
    yield from (f for f in a.findings if f.reviewer == "statistical")


def software(a):
    for f, info in a.ing.scripts.items():
        src = info.get("source", "")
        clock = {n.lineno for n in ast.walk(ast.parse(src)) if isinstance(n, ast.Call) and ast.unparse(n.func) == "time.clock"}   # calls, not mentions
        for i, l in enumerate(src.splitlines(), 1):
            if re.search(r"for \w+ in \{['\"]", l) and re.search(r"seed\(", src):
                yield Finding("set_iteration_order", "A loop runs over a set of strings after the random seed is fixed. Python randomises that order per process, so the "
                              "seed does not fix the result.", "suspected", "mechanical", "high", _src(a, f, i), action="Iterate over a list.")
            if m := re.search(r"int\(\s*[\w.]*err\w*(?:\.item\(\))?\s*\*", l):
                yield Finding("float_truncation", "A count is rebuilt with int(rate * n). int() truncates, so rounding error can lose one.",
                              "suspected", "mechanical", "low", _src(a, f, i), action="Count directly, or use round().")
            if i in clock:
                yield Finding("removed_api", "time.clock() was removed in Python 3.8.", "confirmed", "mechanical", "high", _src(a, f, i), action="Use time.perf_counter() or pin Python below 3.8.")
            if re.search(r"^\s*except(?: Exception(?: as \w+)?)?:\s*$", l):
                yield Finding("swallowed_exception", "A broad except hides why a run produced nothing.", "suspected", "heuristic", "medium", _src(a, f, i),
                              action="Re-raise, or exit non-zero when jobs fail.")
        if info.get("splits") and not info.get("seeds"):
            yield Finding("unseeded_split", "Data are split at random with no seed.", "confirmed", "mechanical", "medium", _src(a, f, info["splits"][0][0]), action="Pass random_state.")
    if not any((a.root / n).exists() for n in ("requirements.txt", "environment.yml", "pyproject.toml", "setup.py", "Pipfile", "setup.cfg")):
        used = sorted({m for i in a.ing.scripts.values() for m in i.get("imports", ())} & {"numpy", "torch", "pandas", "sklearn", "tensorflow", "rpy2", "scipy"})
        yield Finding("no_dependency_file", f"No file records dependency versions (the code imports {', '.join(used)}).", "confirmed", "mechanical", "medium",
                      _src(a, a.ing.documents[0], 1), action="Commit pinned versions.")
    elif (a.root / "requirements.txt").exists() and re.search(r">=|^\w[\w-]*\s*$", (a.root / "requirements.txt").read_text(), re.M):
        yield Finding("unpinned_dependencies", "requirements.txt gives lower bounds only, so a fresh install gets versions the authors never ran.",
                      "confirmed", "mechanical", "medium", _src(a, "requirements.txt", 1), action="Pin exact versions.")


def reproducibility(a):
    for rid, r in a.runs.items():
        if r["diagnosis"] != "completed" and not a.values[rid]:
            yield Finding(f"run_{r['diagnosis']}", f"`{r['command']}` ({rid}, Python {r['python']}): {r['diagnosis_reason']}"[:400], "confirmed", "mechanical",
                          "high" if r["diagnosis"] == "silent_failure" else "medium", action=a.spec["runs"][rid].get("fix", "Document or supply what is missing."),
                          evidence=dict(run=r["run_id"], exit_code=r["exit_code"], seconds=r["seconds"]))


def skeptic(a):
    """Alternative explanations -- only ones an executed check speaks to."""
    for c in a.ing.claims:
        for e in a.ledger.evidence(c.id):
            if e.direction in (D.THREATENS, D.CONTRADICTS) and e.strength == S.EXECUTED:
                yield Finding("executed_" + e.direction.value, e.summary, "confirmed", "mechanical", "high" if e.direction == D.THREATENS else "medium", c.source,
                              claim_id=c.id, action="Restate the claim with this result beside it.", evidence=e.data | dict(run=e.provenance.get("run")))


def novelty(a):
    """Offline, this reviewer can only ask whether a priority claim cites prior work.
    `RIL_LITERATURE` may name a callable (module:function) that searches; its hits are leads."""
    import importlib
    import os
    hook = os.environ.get("RIL_LITERATURE")
    for c in a.ing.claims:
        if "novelty" in c.attrs["types"]:
            doc = (a.root / c.source.file).read_text(errors="replace")
            cites = bool(re.search(r"arxiv|doi\.org|\\cite|\[\d+\]|et al", c.text + doc[:1500], re.I))
            leads = []
            if hook:
                mod, fn = hook.split(":")
                leads = getattr(importlib.import_module(mod), fn)(c.text)
            yield Finding("priority_claim", "A priority claim" + (" (hedged by its author)" if c.attrs["hedged"] else "") + ". No comparison with earlier work was found beside it."
                          + ("" if hook else " No literature search was run."), "suspected", "heuristic", "low", c.source, claim_id=c.id,
                          action="Cite the closest earlier work.", evidence=dict(cites_something=cites, leads=leads))


REVIEWERS = {"methodology": methodology, "statistical": statistical, "software": software,
             "reproducibility": reproducibility, "skeptic": skeptic, "novelty": novelty}


def committee(a) -> list[Finding]:
    out, seen = [], {}
    for name, fn in REVIEWERS.items():
        for f in fn(a):
            f.reviewer = name
            if f.key() in seen and f.source:
                continue
            seen[f.key()] = f
            out.append(f)
    return sorted(out, key=lambda f: (f.certainty != "confirmed", SEV[f.severity]))


def _src(a, file, line):
    from .model import Source
    try:
        info = a.ing.scripts.get(file, {}).get("source") or (a.root / file).read_text(errors="replace")
        q = info.splitlines()[line - 1].strip()[:200]
    except Exception:
        q = ""
    return Source(file, line, quote=q)
