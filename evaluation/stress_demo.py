"""Counterexample engine on two claims about SYNTHETIC data: one sound, one produced by
selecting features before splitting on pure noise. Writes results/stress.json."""
import json
import sys
from pathlib import Path

import numpy as np
from sklearn.datasets import make_classification
from sklearn.ensemble import RandomForestClassifier
from sklearn.feature_selection import SelectKBest
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import train_test_split

R = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(R))
from ril.stress import challenge  # noqa: E402

out = {}
X, y = make_classification(600, 12, n_informative=5, n_redundant=0, class_sep=1.2, n_clusters_per_class=3, random_state=1)
a, b, c, d = train_test_split(X, y, random_state=0)
m = RandomForestClassifier(100, random_state=0)
s = m.fit(a, c).score(b, d)
out["sound_claim"] = dict(claim=f"random forest reaches {s:.3f}", challenges=challenge(m, X, y, s))
r = np.random.default_rng(7)
N, t = r.normal(size=(120, 2000)), r.integers(0, 2, 120)
S = SelectKBest(k=20).fit_transform(N, t)
a, b, c, d = train_test_split(S, t, random_state=0)
s = LogisticRegression().fit(a, c).score(b, d)
fresh = np.random.default_rng(8)     # the honest question: does it work on rows the selection never saw?
keep = SelectKBest(k=20).fit(N, t)
N2, t2 = fresh.normal(size=(2000, 2000)), fresh.integers(0, 2, 2000)
out["leaky_claim"] = dict(claim=f"logistic regression reaches {s:.3f} (labels are pure noise)", challenges=challenge(LogisticRegression(), S, t, s),
                          fresh_rows=float(LogisticRegression().fit(S, t).score(keep.transform(N2), t2)))
(R / "results/stress.json").write_text(json.dumps(out, indent=1, default=float) + "\n")
for k, v in out.items():
    print(k, v["claim"], v.get("fresh_rows", ""))
    for x in v["challenges"]:
        print("  ", x["result"], x["name"], {a: round(float(b), 3) for a, b in x["detail"].items()})
