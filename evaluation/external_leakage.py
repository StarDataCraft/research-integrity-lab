"""External test of the static leakage scan on somebody else's labels.

Data: tests/inputs of github.com/malusamayo/leakage-analysis (ASE'22, Yang et al.),
real notebooks from GitHub and Kaggle plus small cases, with the expected leaking
`fit` calls written by those authors. A file counts as leaking when its list is not empty.
"""
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from ril.leakage import scan_code  # noqa: E402

CHECKS = {"test_preprocessing.py": {"preprocessing_before_split", "transformer_fitted_on_test"},
          "test_overlap.py": {"oversampling_before_split"}}


def evaluate(root):
    root, rows = Path(root), []
    for t, checks in CHECKS.items():
        body = re.sub(r"\n\s+'", " '", (root / "tests" / t).read_text())
        for name, labels in re.findall(r'^\s+template\("([^"]+)",\s*(\[.*?\])', body, re.M):
            text = (root / "tests/inputs" / name).read_text()
            try:
                hits = [f for f in scan_code(name, text) if f.check in checks]
                err = ""
            except SyntaxError as e:
                hits, err = [], f"does not parse: {e.msg}"
            rows.append(dict(task=t[5:-3], file=name, truth=labels != "[]", found=bool(hits), lines=[f.source.line for f in hits], error=err))
    return rows


def summary(rows):
    c = lambda t, f: sum(r["truth"] is t and r["found"] is f for r in rows)
    tp, fn, fp, tn = c(True, True), c(True, False), c(False, True), c(False, False)
    return dict(files=len(rows), tp=tp, fn=fn, fp=fp, tn=tn, recall=round(tp / max(1, tp + fn), 3), precision=round(tp / max(1, tp + fp), 3))


if __name__ == "__main__":
    rows = evaluate(sys.argv[1])
    print(json.dumps(dict(all=summary(rows), rows=rows), indent=1))
