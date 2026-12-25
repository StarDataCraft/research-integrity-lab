"""LAB FILE. 'Classic machine learning algorithms can also achieve 97% easily' (on MNIST):
three scikit-learn models with default or textbook settings, no tuning."""
import json

import numpy as np
from sklearn.ensemble import ExtraTreesClassifier, RandomForestClassifier
from sklearn.neighbors import KNeighborsClassifier

r = lambda f, o: np.fromfile(f"mnist/{f}", np.uint8)[o:]
X, y = r("train-images-idx3-ubyte", 16).reshape(-1, 784) / 255.0, r("train-labels-idx1-ubyte", 8)
T, t = r("t10k-images-idx3-ubyte", 16).reshape(-1, 784) / 255.0, r("t10k-labels-idx1-ubyte", 8)
X, T = X.astype(np.float32), T.astype(np.float32)
acc = {}
for name, m in dict(knn3=KNeighborsClassifier(3), random_forest=RandomForestClassifier(random_state=0, n_jobs=2),
                    extra_trees=ExtraTreesClassifier(random_state=0, n_jobs=2)).items():
    acc[name] = 100 * m.fit(X, y).score(T, t)
print("RIL " + json.dumps({"mnist_" + k: v for k, v in acc.items()}))
print("RIL " + json.dumps({"mnist_classic_best": max(acc.values()), "mnist_classic_over97": sum(v >= 97 for v in acc.values()), "tried": len(acc)}))
