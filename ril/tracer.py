"""Run a script with scikit-learn instrumented, and follow individual rows.

usage: python tracer.py script.py [args...]      (executed inside the sandbox)

Every row gets an origin id the first time it is seen. Transformers pass ids on to
their output rows; train_test_split passes them to its parts. That makes three facts
observable, however the script is written:

* an estimator was fitted on rows that were (or later became) test rows
* a model was scored on rows it was fitted on
* how many differently configured models were scored on the same test rows

Limits: rows changed by plain NumPy/pandas code lose their id unless they keep a
DataFrame index; only scikit-learn estimators are instrumented; pipelines are followed
from the outside. Lost rows make the tracer miss leaks, not invent them.
"""
import hashlib
import json
import runpy
import sys

import numpy as np

ids, events, tests, depth = {}, [], {}, [0]
trains, exact = [], []
counter = [0]


def caller():
    f = sys._getframe(1)
    while f and not f.f_code.co_filename.endswith(SCRIPT):
        f = f.f_back
    return f.f_lineno if f else 0


def origins(X):
    """Origin id per row; rows never seen before get fresh ids."""
    try:
        n = X.shape[0] if hasattr(X, "shape") else len(X)
        if n > 200_000:
            return None
        if hasattr(X, "tocsr"):
            X = X.tocsr()
            keys = [b"s" + X[i].indices.tobytes() + X[i].data.tobytes() for i in range(n)]
        elif hasattr(X, "index") and X.index.is_unique and not hasattr(X.index, "levels"):
            keys = [("i%s" % (k,)).encode() for k in X.index]
            vals = np.asarray(X)
            if vals.dtype != object:
                for k, r in zip(keys, vals.reshape(n, -1)):     # let NumPy copies find their way back
                    ids.setdefault(_h(np.asarray(r, float).tobytes()), ids.setdefault(_h(k), _new()))
        else:
            a = np.asarray(X)
            if a.dtype == object:
                keys = [repr(r).encode() for r in a.reshape(n, -1).tolist()]
            else:
                keys = [np.asarray(r, float).tobytes() for r in a.reshape(n, -1)]
        return [ids.setdefault(_h(k), _new()) for k in keys]
    except Exception:
        return None


def _h(b):
    return hashlib.blake2b(b, digest_size=12).digest()


def _new():
    counter[0] += 1
    return counter[0]


def inherit(out, o):
    try:
        n = out.shape[0]
        if o is None or n != len(o):
            return
        if hasattr(out, "tocsr"):
            out = out.tocsr()
            keys = [b"s" + out[i].indices.tobytes() + out[i].data.tobytes() for i in range(n)]
        else:
            keys = [np.asarray(r, float).tobytes() for r in np.asarray(out).reshape(n, -1)]
        for k, i in zip(keys, o):
            ids[_h(k)] = i
    except Exception:
        pass


def wrap(cls, name):
    orig = cls.__dict__.get(name)
    if orig is None or getattr(orig, "_ril", False) or not callable(orig):
        return

    def f(self, X=None, *a, **k):
        if X is None or depth[0]:
            return orig(self, X, *a, **k) if X is not None else orig(self, *a, **k)
        o = origins(X)
        depth[0] += 1
        try:
            out = orig(self, X, *a, **k)
        finally:
            depth[0] -= 1
        if name in ("transform", "fit_transform"):
            inherit(out, o)
        if o is not None:
            kind = "fit" if name.startswith("fit") else "score" if name in ("score", "predict", "predict_proba", "decision_function") else name
            try:
                conf = type(self).__name__ + repr(sorted(self.get_params(deep=False).items(), key=str))
            except Exception:
                conf = type(self).__name__
            events.append((kind, type(self).__name__, id(self), conf, caller(), frozenset(o), hasattr(self, "transform") and not hasattr(self, "predict")))
        return out

    f._ril = True
    f.__name__, f.__doc__ = name, orig.__doc__
    try:
        f.__wrapped__ = orig
    except Exception:
        pass
    setattr(cls, name, f)


def install():
    import inspect
    import sklearn.model_selection as ms
    from sklearn.utils import all_estimators
    for _, cls in all_estimators():
        for k in inspect.getmro(cls):
            if k.__module__.startswith("sklearn"):
                for m in ("fit", "fit_transform", "transform", "predict", "predict_proba", "decision_function", "score"):
                    try:
                        wrap(k, m)
                    except Exception:
                        pass
    orig = ms.train_test_split

    def tts(*arrays, **k):
        before = [origins(a) if getattr(a, "ndim", 2) != 1 else None for a in arrays]
        parts = orig(*arrays, **k)
        for i, o in enumerate(before):
            if o is not None:
                tr, te = origins(parts[2 * i]), origins(parts[2 * i + 1])
                if te and not any(set(o) <= t for t in trains):     # re-splitting a training part yields validation rows
                    tests[frozenset(te)] = caller()
                if tr:
                    trains.append(set(tr))
                for y in arrays:
                    if getattr(y, "ndim", 2) == 1 and len(y) == len(o):
                        determines(arrays[i], y)
        return parts

    ms.train_test_split = tts


def determines(X, y):
    """A column that maps one-to-one onto a class label is usually the label in disguise."""
    try:
        A, y = np.asarray(X, float), np.asarray(y)
        k = len(np.unique(y))
        if A.ndim != 2 or not 1 < k <= 20 or len(y) < 30:
            return
        for j in range(A.shape[1]):
            u = np.unique(A[:, j])
            if len(u) == k and all(len(np.unique(y[A[:, j] == v])) == 1 for v in u):
                exact.append((caller(), list(X.columns)[j] if hasattr(X, "columns") else j, len(y)))
    except Exception:
        pass


def report():
    found, seen = [], set()

    def add(check, line, msg, ev):
        if (check, line) not in seen:
            seen.add((check, line)); found.append(dict(check=check, line=line, message=msg, evidence=ev))

    for line, col, n in exact:
        add("feature_equals_target", line, f"Feature {col!r} determines the label exactly in all {n} rows.", dict(feature=str(col), rows=n))
    fits = {}
    for kind, name, oid, conf, line, o, transformer in events:
        if kind == "fit":
            fits[oid] = (name, line, o)
            for te, sline in tests.items():
                k = len(o & te)
                if k and transformer:
                    add("transformer_saw_test_rows", line, f"{name} was fitted on {len(o)} rows, {k} of which are among the {len(te)} test rows.",
                        dict(fitted_rows=len(o), test_rows_seen=k, test_rows=len(te), split_line=sline))
        elif kind == "score" and oid in fits:
            n = len(o & fits[oid][2])
            is_test = any(o <= te for te in tests)
            if not tests and n > 0.5 * len(o):
                add("scored_on_training_rows", line, f"{name} was scored on {n} rows it had been fitted on, and the script held nothing out.",
                    dict(shared_rows=n))
            elif is_test and n:
                add("model_saw_test_rows", fits[oid][1], f"{name} was trained on {n} of the rows it was tested on.", dict(test_rows_seen=n))
    for te, sline in tests.items():
        conf = {c for kind, _, _, c, _, o, _ in events if kind == "score" and o <= te}
        fam = {}
        for c in conf:
            fam.setdefault(c.split("[")[0], set()).add(c)
        for name, cs in fam.items():
            if len(cs) >= 3:
                add("test_set_scored_repeatedly", sline, f"{len(cs)} differently configured {name} models were scored on the same test rows.",
                    dict(configurations=len(cs)))
    return found


if __name__ == "__main__":
    SCRIPT = sys.argv[1]
    install()
    sys.argv = sys.argv[1:]
    try:
        runpy.run_path(SCRIPT, run_name="__main__")
    finally:
        print("RIL-TRACE " + json.dumps(report()))
