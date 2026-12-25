"""Counterexample generation for a claim of the form 'model M scores s on data (X, y)'.

Each challenge says beforehand what result would count against the claim, and passed
challenges are recorded as well as failed ones. A time budget stops the queue; what was
not run is reported as not run."""
from __future__ import annotations

import time

import numpy as np
from sklearn.base import clone
from sklearn.dummy import DummyClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import StratifiedShuffleSplit
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler


def challenge(model, X, y, claimed: float, *, budget_s=60, n=10, seed=0, noise=0.1):
    X, y = np.asarray(X, float), np.asarray(y)
    rng = np.random.default_rng(seed)
    splits = list(StratifiedShuffleSplit(n, test_size=0.25, random_state=seed).split(X, y))
    t0, log = time.time(), []
    score = lambda m, X=X, y=y, sp=splits: np.array([clone(m).fit(X[a], y[a]).score(X[b], y[b]) for a, b in sp])

    def record(name, question, fails_if, fn):
        if time.time() - t0 > budget_s:
            log.append(dict(name=name, question=question, fails_if=fails_if, result="not_run", detail="time budget spent"))
            return
        bad, detail = fn()
        log.append(dict(name=name, question=question, fails_if=fails_if, result="claim_challenged" if bad else "claim_survived", detail=detail))

    base = score(model)
    chance = score(DummyClassifier(strategy="most_frequent"))

    record("other_splits", "Does the score hold on other random splits?", "the claim exceeds every one of the repeat scores",
           lambda: (claimed > base.max(), dict(claimed=claimed, mean=base.mean(), low=base.min(), high=base.max())))

    def control():
        s = np.array([clone(model).fit(X[a], rng.permutation(y[a])).score(X[b], y[b]) for a, b in splits])
        return s.mean() > chance.mean() + 0.05, dict(shuffled_label_score=s.mean(), majority=chance.mean())
    record("shuffled_labels", "Does the pipeline score well when labels carry no information?", "it beats the majority class by over 5 points", control)

    def simpler():
        s = score(make_pipeline(StandardScaler(), LogisticRegression(max_iter=1000)))
        d = base - s
        return d.mean() <= 0, dict(logistic=s.mean(), model=base.mean(), majority=chance.mean())
    record("simpler_baseline", "Does a plain logistic regression do as well?", "the model's mean is not above it", simpler)

    def drop_top():
        one = [score(LogisticRegression(max_iter=300), X[:, [j]], sp=splits[:3]).mean() for j in range(X.shape[1])]
        j = int(np.argmax(one))
        s = score(model, np.delete(X, j, 1)) if X.shape[1] > 1 else chance
        return one[j] > 0.97 and base.mean() - s.mean() > 0.1, dict(feature=j, alone=one[j], without_it=s.mean(), with_it=base.mean())
    record("drop_strongest_feature", "Does one feature carry the whole result (possible target leakage)?",
           "a single feature scores over 0.97 alone and removing it costs over 10 points", drop_top)

    def shift():
        sd = X.std(0)
        s = np.array([clone(model).fit(X[a], y[a]).score(X[b] + noise * sd * rng.normal(size=X[b].shape), y[b]) for a, b in splits])
        lost = (base.mean() - s.mean()) / max(1e-9, base.mean() - chance.mean())
        return lost > 0.5, dict(noisy=s.mean(), clean=base.mean(), share_of_gain_lost=lost)
    record("input_noise", f"Does the gain survive noise of {noise} standard deviations?", "over half of the gain over the majority class is lost", shift)
    return log
