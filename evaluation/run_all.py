"""Run every experiment and write results/evaluation.json. Usage: python evaluation/run_all.py"""
import json
import sys
from pathlib import Path

R = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(R), str(R / "evaluation")]
import controlled_fresh  # noqa: E402
import exp1_extraction, exp2_errors, exp3_failures, exp4_priority, exp5_review, external_leakage  # noqa: E402
from ril.audit import Audit, fetch  # noqa: E402
from ril.ledger import Ledger  # noqa: E402

out = {"first_runs": json.loads((R / "evaluation/first_runs.json").read_text())}
out["exp1_extraction"] = exp1_extraction.run(fetch("titipata/detecting-scientific-claim", "7a6547c907e20c6df734e956b7fd04f9dd0faac5"), exp1_extraction.readme_units())
ext = external_leakage.evaluate(fetch("malusamayo/leakage-analysis", "a7d038bfec6b8ddbe21d87dde54b806aecdd79f7"))
out["external_leakage"] = dict(development_half=external_leakage.summary(ext[0::2]), held_out_half=external_leakage.summary(ext[1::2]), rows=ext)
dev, fresh = exp2_errors.run(), exp2_errors.run(controlled_fresh.cases)
out["exp2_errors"] = dict(development=dev, fresh=fresh)
out["exp3_failures"] = exp3_failures.run()
led = Ledger()
audits = [Audit(R / f"audits/{p}/audit.json", led, R / "results").all() for p in ("compas", "lecun1989", "fashion_mnist")]
out["exp4_priority"] = exp4_priority.run(audits)
out["exp5_review"] = exp5_review.run(dev["rows"] + fresh["rows"])
(R / "results/evaluation.json").write_text(json.dumps(out, indent=1, default=lambda x: x.item()) + "\n")
print(json.dumps({"exp1": {k: v for k, v in out["exp1_extraction"].items() if k != "readme_errors"}, "external": {k: v for k, v in out["external_leakage"].items() if k != "rows"},
                  "exp2_dev": dev["summary"], "exp2_fresh": fresh["summary"], "exp3": {k: v for k, v in out["exp3_failures"].items() if k != "rows"},
                  "exp4": out["exp4_priority"], "exp5": out["exp5_review"]}, indent=1))
