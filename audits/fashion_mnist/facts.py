"""LAB FILE. Counts and checksums the README states, measured on the released files."""
import gzip
import hashlib
import itertools
import json
import sys

import numpy as np

sys.path.insert(0, ".")
out = lambda **k: print("RIL " + json.dumps(k))


def read(kind, d="data/fashion"):
    x = np.frombuffer(gzip.open(f"{d}/{kind}-images-idx3-ubyte.gz").read(), np.uint8, offset=16).reshape(-1, 784)
    return x, np.frombuffer(gzip.open(f"{d}/{kind}-labels-idx1-ubyte.gz").read(), np.uint8, offset=8)


X, y = read("train")
T, t = read("t10k")
out(train_rows=len(X), test_rows=len(T), pixels=X.shape[1], classes=len(np.unique(y)), test_class_counts=np.bincount(t).tolist())
for f in ("train-images-idx3-ubyte", "train-labels-idx1-ubyte", "t10k-images-idx3-ubyte", "t10k-labels-idx1-ubyte"):
    out(**{"md5_" + f.split("-idx")[0]: hashlib.md5(open(f"data/fashion/{f}.gz", "rb").read()).hexdigest()})

grid = json.load(open("benchmark/baselines.json"))["classifiers"]
n = {c: len(list(itertools.product(*[v for g in gs for v in g.values()]))) for c, gs in grid.items()}
out(classifier_configurations=sum(n.values()), classifier_types=len(n), per_type=n)

h = lambda a: [r.tobytes() for r in a]
tr = {}
for i, k in enumerate(h(X)):
    tr.setdefault(k, []).append(i)
dup = [(j, tr[k]) for j, k in enumerate(h(T)) if k in tr]
out(exact_test_duplicates=len(dup), exact_train_repeats=len(X) - len(tr))

# Near duplicates: nearest training image for every test image (mean absolute pixel gap under 2 of 255).
A, B = X.astype(np.float32), T.astype(np.float32)
a2, close, conflict, acc = (A**2).sum(1), 0, 0, 0
for s in range(0, len(B), 500):
    b = B[s:s + 500]
    d = a2[None] - 2 * b @ A.T
    nn = d.argmin(1)
    acc += (y[nn] == t[s:s + 500]).sum()
    gap = np.abs(A[nn] - b).mean(1)
    close += (gap < 2).sum()
    conflict += ((gap < 2) & (y[nn] != t[s:s + 500])).sum()
out(near_test_duplicates=int(close), near_duplicates_with_other_label=int(conflict), nearest_neighbour_accuracy=float(acc / len(B)))
