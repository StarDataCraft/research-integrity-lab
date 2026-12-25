"""Verification prioritisation from features known *before* any check is run.

Each factor is a small ordinal score with a stated reason, so the ranking can be argued
with. It is an order of work, not a probability that a claim is wrong."""
from __future__ import annotations

import re

from .model import Status


def score(claim, *, findings=(), status=Status.NOT_EVALUATED, runnable=None, duplicates=0) -> dict:
    a, t = claim.attrs, claim.text
    types = set(a["types"])
    central = bool(types & {"comparison", "novelty"}) or "printed_output" in types or a.get("origin") == "auditor"
    f = {}
    f["importance"] = (3, "a comparison, priority claim or headline output") if central else \
                      (2, "a reported metric") if "metric" in types or "finding" in types else (1, "a descriptive count")
    f["consequence"] = (3, "people or policy") if re.search(r"defendant|patient|race|gender|black|white|safety|clinical|violen", t, re.I) else \
                       (2, "others would build on it") if types & {"comparison", "metric", "finding"} else (1, "limited")
    weak = sum((not a["uncertainty"], bool(a["causal"]), not a["numbers"], any(x.claim_id == claim.id for x in findings)))
    f["evidence_weakness"] = (min(3, 1 + weak), f"{weak} of: no uncertainty, causal wording, no number, a finding attached")
    known = runnable if runnable is not None else "printed_output" in types or claim.source.file.endswith(".ipynb")
    f["cost"] = (1, "code sits beside the claim") if known else (3, "no code beside the claim") if "table_cell" in types else (2, "needs a new check")
    f["information_gain"] = (3, "stated exactly, so one run can refute it") if a["numbers"] and not a["hedged"] else (2, "hedged or approximate") if a["numbers"] else (1, "nothing to compare with")
    if "table_cell" in types and duplicates > 5:
        f["information_gain"] = (1, "one of many similar rows")
    v = {k: x[0] for k, x in f.items()}
    s = v["importance"] * v["consequence"] * v["evidence_weakness"] * v["information_gain"] / v["cost"]
    if status in (Status.VERIFIED, Status.CONTRADICTED):
        s *= 0.1
    return dict(score=round(s, 2), factors={k: dict(level=x[0], why=x[1]) for k, x in f.items()})


def queue(claims, findings=(), statuses=None):
    statuses = statuses or {}
    cells = sum("table_cell" in c.attrs["types"] for c in claims)
    rows = [(score(c, findings=findings, status=statuses.get(c.id, Status.NOT_EVALUATED), duplicates=cells), c) for c in claims]
    return sorted(rows, key=lambda r: -r[0]["score"])     # stable: ties keep document order
