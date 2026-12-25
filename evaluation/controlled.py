"""Controlled projects with labelled, injected errors. ALL DATA AND CLAIMS HERE ARE SYNTHETIC.

`build(out)` writes one small project per case: README.md, train.py and sometimes
results.csv. truth.json says what was injected. Each script-level error comes in two
styles: `plain`, and `disguised` (own functions, other names, NumPy instead of a helper),
because a checker that only knows one spelling of an error is not worth much. Clean
controls include code that looks suspicious but is correct.

Caveat, stated in the report too: the same author wrote the checks and these cases.
"""
from __future__ import annotations

import json
from pathlib import Path

HEAD = '''import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import train_test_split
from sklearn.preprocessing import StandardScaler
from sklearn.pipeline import make_pipeline

rng = np.random.default_rng(7)
X = rng.normal(size=(400, 12))
y = (X[:, 0] + X[:, 1] + rng.normal(scale=1.5, size=400) > 0).astype(int)
'''
NOISE = HEAD.replace("size=(400, 12)", "size=(120, 2000)").replace("y = (X[:, 0] + X[:, 1] + rng.normal(scale=1.5, size=400) > 0).astype(int)", "y = rng.integers(0, 2, 120)   # labels are pure noise")
END = '\nprint(f"accuracy: {acc:.3f}")\n'

SCRIPTS = {
 "preprocessing_before_split": (HEAD + '''
X = StandardScaler().fit_transform(X)
X_train, X_test, y_train, y_test = train_test_split(X, y, random_state=0)
acc = LogisticRegression().fit(X_train, y_train).score(X_test, y_test)''' + END,
 HEAD + '''
def prepare(table):
    centre, spread = table.mean(axis=0), table.std(axis=0)
    return (table - centre) / spread

ready = prepare(X)
a, b, c, d = train_test_split(ready, y, random_state=0)
clf = LogisticRegression()
clf.fit(a, c)
acc = clf.score(b, d)''' + END),
 "selection_before_split": (NOISE + '''
from sklearn.feature_selection import SelectKBest
X = SelectKBest(k=20).fit_transform(X, y)
X_train, X_test, y_train, y_test = train_test_split(X, y, random_state=0)
acc = LogisticRegression().fit(X_train, y_train).score(X_test, y_test)''' + END,
 NOISE + '''
from sklearn.feature_selection import SelectKBest
class Picker:
    def __init__(self, k):
        self.inner = SelectKBest(k=k)
    def shrink(self, table, target):
        self.inner.fit(table, target)
        return self.inner.transform(table)

small = Picker(20).shrink(X, y)
a, b, c, d = train_test_split(small, y, random_state=0)
acc = LogisticRegression().fit(a, c).score(b, d)''' + END),
 "tuned_on_test": (HEAD + '''
X_train, X_test, y_train, y_test = train_test_split(X, y, random_state=0)
best = 0
for C in [0.001, 0.01, 0.1, 1, 10]:
    score = LogisticRegression(C=C).fit(X_train, y_train).score(X_test, y_test)
    if score > best:
        best = score
acc = best''' + END,
 HEAD + '''
a, b, c, d = train_test_split(X, y, random_state=0)
def quality(strength):
    return LogisticRegression(C=strength).fit(a, c).score(b, d)
acc = quality(sorted([0.001, 0.01, 0.1, 1, 10], key=quality)[-1])''' + END),
 "trained_on_test": (HEAD + '''
X_train, X_test, y_train, y_test = train_test_split(X, y, random_state=0)
model = LogisticRegression().fit(X, y)
acc = model.score(X_test, y_test)''' + END,
 HEAD + '''
a, b, c, d = train_test_split(X, y, random_state=0)
everything, answers = np.vstack([a, b]), np.concatenate([c, d])
model = LogisticRegression().fit(everything, answers)
acc = model.score(b, d)''' + END),
 "duplicates_across_split": (HEAD + '''
from sklearn.neighbors import KNeighborsClassifier
from sklearn.utils import resample
X, y = resample(X, y, n_samples=1200, random_state=0)
X_train, X_test, y_train, y_test = train_test_split(X, y, random_state=0)
acc = KNeighborsClassifier(1).fit(X_train, y_train).score(X_test, y_test)''' + END,
 HEAD + '''
from sklearn.neighbors import KNeighborsClassifier
order = rng.integers(0, len(X), 1200)      # "augment" by drawing rows again
bigger, answers = X[order], y[order]
a, b, c, d = train_test_split(bigger, answers, random_state=0)
acc = KNeighborsClassifier(1).fit(a, c).score(b, d)''' + END),
 "scored_on_training_data": (HEAD + '''
from sklearn.tree import DecisionTreeClassifier
model = DecisionTreeClassifier(random_state=0).fit(X, y)
acc = model.score(X, y)''' + END,
 HEAD + '''
from sklearn.tree import DecisionTreeClassifier
from sklearn.metrics import accuracy_score
def evaluate(m, table, answers):
    return accuracy_score(answers, m.predict(table))
model = DecisionTreeClassifier(random_state=0)
model.fit(X, y)
acc = evaluate(model, X, y)''' + END),
 "target_leakage": (HEAD + '''
df = pd.DataFrame(X, columns=[f"f{i}" for i in range(12)])
df["outcome"] = y
target = df["outcome"]
features = df
X_train, X_test, y_train, y_test = train_test_split(features, target, random_state=0)
acc = LogisticRegression().fit(X_train, y_train).score(X_test, y_test)''' + END,
 HEAD + '''
df = pd.DataFrame(X, columns=[f"f{i}" for i in range(12)])
df["status_code"] = 3 * y + 1       # written into the record after the outcome is known
df["outcome"] = y
a, b, c, d = train_test_split(df.drop(columns=["outcome"]), df["outcome"], random_state=0)
acc = LogisticRegression().fit(a, c).score(b, d)''' + END),
 "temporal_leakage": (HEAD + '''
df = pd.DataFrame(X, columns=[f"f{i}" for i in range(12)])
df["date"] = pd.to_datetime("2024-01-01") + pd.to_timedelta(np.arange(400), "D")
df["y"] = y
df = df.sort_values("date")
X_train, X_test, y_train, y_test = train_test_split(df.drop(columns=["date", "y"]), df["y"], random_state=0)
acc = LogisticRegression().fit(X_train, y_train).score(X_test, y_test)''' + END,
 HEAD + '''
walk = np.cumsum(rng.normal(size=(400, 1)), axis=0)       # one row per day, strongly autocorrelated
later = (np.roll(walk[:, 0], -1) > walk[:, 0]).astype(int)
a, b, c, d = train_test_split(np.hstack([walk, X]), later, random_state=0)
acc = LogisticRegression().fit(a, c).score(b, d)''' + END),
}

RES = lambda rows: "dataset,method,seed,accuracy\n" + "\n".join(",".join(map(str, r)) for r in rows) + "\n"


def _runs(means, sd, n, seed=0, sets=("A",)):
    import numpy as np
    r = np.random.default_rng(seed)
    return [(d, m, s, round(float(mu[i] if isinstance(mu, (list, tuple)) else mu) + float(r.normal(0, sd)), 4))
            for i, d in enumerate(sets) for m, mu in means.items() for s in range(n)]


TABLES = {
 "too_few_runs": [_runs(dict(baseline=.80, ours=.83), 0, 1), _runs(dict(baseline=.70, ours=.74, other=.71), 0.004, 2)],
 "difference_within_noise": [_runs(dict(baseline=.800, ours=.803), .015, 5, 3), _runs(dict(baseline=.90, ours=.902), .01, 8, 2)],
 "misleading_aggregate": [_runs(dict(baseline=[.80, .81, .79, .40], ours=[.79, .80, .78, .62]), .001, 5, 0, "ABCD"),
                          _runs(dict(baseline=[.9, .9, .9, .9, .5], ours=[.89, .895, .885, .895, .7]), .001, 3, 0, "ABCDE")],
 "unequal_datasets": [[r for r in _runs(dict(baseline=[.8, .5, .7], ours=[.82, .52, .72]), .003, 5, 0, "ABC") if not (r[1] == "ours" and r[0] == "B")],
                      [r for r in _runs(dict(baseline=[.6, .9], ours=[.61, .9]), .003, 4, 0, "AB") if not (r[1] == "baseline" and r[0] == "B")]],
 "best_of_many": [_runs({"baseline": .80, **{f"variant{i}": .80 for i in range(20)}}, .01, 5, 11),
                  _runs({"baseline": .60, **{f"v{i}": .60 for i in range(12)}}, .02, 6, 4)],
}
TEXT = {
 "causal_wording": ["Our gating layer causes the 4.2% accuracy gain on the benchmark.", "The higher F1 score of 0.81 results in part from curriculum order, which drives the improvement."],
 "percent_count_mismatch": ["```\neval: split test. loss 0.31. error 6.40%. misses: 91\n```", "```\ntest | error 12.5% | misses 52\n```"],
 "ambiguous_percentage": ["The method improves accuracy by 5%.", "Fine-tuning reduces the error rate by 12%, a large gain."],
 "leaderboard_overread": ["| Model | Accuracy |\n|---|---|\n| Alpha | 0.912 |\n| Beta | 0.915 |\n| Gamma | 0.917 |\n| Delta | 0.918 |\n\nDelta is the best model.",
                          "| System | test accuracy |\n|---|---|\n| one | 88.1 |\n| two | 88.4 |\n| three | 88.2 |\n\nSystem two wins."],
}

CLEAN = {
 "pipeline_after_split": HEAD + '''
X_train, X_test, y_train, y_test = train_test_split(X, y, random_state=0)
acc = make_pipeline(StandardScaler(), LogisticRegression()).fit(X_train, y_train).score(X_test, y_test)''' + END,
 "scaler_fitted_on_train": HEAD + '''
X_train, X_test, y_train, y_test = train_test_split(X, y, random_state=0)
scaler = StandardScaler().fit(X_train)
X_train, X_test = scaler.transform(X_train), scaler.transform(X_test)
acc = LogisticRegression().fit(X_train, y_train).score(X_test, y_test)''' + END,
 "tuned_on_validation": HEAD + '''
X_rest, X_test, y_rest, y_test = train_test_split(X, y, random_state=0)
X_train, X_val, y_train, y_val = train_test_split(X_rest, y_rest, random_state=1)
best, best_model = 0, None
for C in [0.001, 0.01, 0.1, 1, 10]:
    m = LogisticRegression(C=C).fit(X_train, y_train)
    s = m.score(X_val, y_val)
    if s > best:
        best, best_model = s, m
acc = best_model.score(X_test, y_test)''' + END,
 "selection_inside_cv": NOISE + '''
from sklearn.feature_selection import SelectKBest
from sklearn.model_selection import cross_val_score
acc = cross_val_score(make_pipeline(SelectKBest(k=20), LogisticRegression()), X, y, cv=5).mean()''' + END,
 "refit_after_reporting": HEAD + '''
X_train, X_test, y_train, y_test = train_test_split(X, y, random_state=0)
acc = LogisticRegression().fit(X_train, y_train).score(X_test, y_test)
production = LogisticRegression().fit(X, y)      # deliberate: refit on everything for release, after the score is fixed''' + END,
 "manual_scaling_done_right": HEAD + '''
a, b, c, d = train_test_split(X, y, random_state=0)
mu, sd = a.mean(axis=0), a.std(axis=0)
acc = LogisticRegression().fit((a - mu) / sd, c).score((b - mu) / sd, d)''' + END,
 "chronological_split": HEAD + '''
df = pd.DataFrame(X); df["date"] = pd.to_datetime("2024-01-01") + pd.to_timedelta(np.arange(400), "D")
df["y"] = y
df = df.sort_values("date")
tr, te = df.iloc[:300], df.iloc[300:]
f = list(range(12))
acc = LogisticRegression().fit(tr[f].values, tr["y"]).score(te[f].values, te["y"])''' + END,
 "clear_improvement_table": RES(_runs(dict(baseline=.80, ours=.86), .01, 8, 2)),
 "consistent_datasets_table": RES(_runs(dict(baseline=[.8, .5, .7], ours=[.85, .56, .74]), .004, 5, 5, "ABC")),
 "careful_text": "Across 5 seeds the gated model scores 0.842 ± 0.006 accuracy and the baseline 0.811 ± 0.007.\n\nThe gap is associated with gating; we ran no ablation.",
 "consistent_count_text": "```\neval: split test. loss 0.31. error 6.40%. misses: 128\n```",
 "resolved_leaderboard": "| Model | Accuracy |\n|---|---|\n| Alpha | 0.70 |\n| Beta | 0.80 |\n| Gamma | 0.90 |\n",
}


def cases():
    for err, (plain, disguised) in SCRIPTS.items():
        yield f"{err}__plain", err, "script", plain
        yield f"{err}__disguised", err, "script", disguised
    for err, ts in TABLES.items():
        for i, t in enumerate(ts):
            yield f"{err}__{i + 1}", err, "table", RES(t)
    for err, ts in TEXT.items():
        for i, t in enumerate(ts):
            yield f"{err}__{i + 1}", err, "text", t
    for name, body in CLEAN.items():
        yield f"clean__{name}", None, "script" if "import" in body else "table" if body.startswith("dataset,") else "text", body


def build(out, source=cases):
    out, truth = Path(out), {}
    for name, err, kind, body in source():
        d = out / name
        d.mkdir(parents=True, exist_ok=True)
        (d / "README.md").write_text(f"# SYNTHETIC CONTROLLED CASE: {name}\n\n" + (body if kind == "text" else "Synthetic project for testing a checker.") + "\n")
        if kind == "script":
            (d / "train.py").write_text(body)
        if kind == "table":
            (d / "results.csv").write_text(body)
        truth[name] = dict(injected=err, kind=kind)
    (out / "truth.json").write_text(json.dumps(truth, indent=1))
    return truth
