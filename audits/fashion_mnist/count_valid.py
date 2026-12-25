"""LAB FILE. Asks the author's own JobManager how many grid entries scikit-learn accepts,
using its own sanity check, then times the ones quick enough to re-run."""
import json
import logging
import sys

sys.path.insert(0, ".")
import benchmark.runner as r

jm = r.JobManager(num_worker=1, num_repeat=1)
n = {}
for j in jm.valid_jobs:
    n[j.clf_name] = n.get(j.clf_name, 0) + 1
print("RIL " + json.dumps({"accepted": len(jm.valid_jobs), "accepted_without_gp": len(jm.valid_jobs) - n.get("GaussianProcessClassifier", 0), "per_type": n}))
