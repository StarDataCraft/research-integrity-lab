"""LAB FILE. Partial replication of the leaderboard row 'MLP 256-128-100'. The README gives
only the architecture, so optimiser, epochs and scaling here are ours: Adam, 15 epochs, x/255."""
import json
import sys
import warnings

import numpy as np

sys.path.insert(0, ".")
from facts_read import read
from sklearn.neural_network import MLPClassifier

warnings.filterwarnings("ignore")
X, y = read("train"); T, t = read("t10k")
X, T = (X / 255.0).astype(np.float32), (T / 255.0).astype(np.float32)
acc = []
for seed in range(5):
    acc.append(float(MLPClassifier((256, 128, 100), max_iter=15, random_state=seed).fit(X, y).score(T, t)))
    print(seed, acc[-1])
print("RIL " + json.dumps({"mlp_accuracy": acc}))
