"""LAB FILE. Reads the released arrays."""
import gzip

import numpy as np


def read(kind, d="data/fashion"):
    x = np.frombuffer(gzip.open(f"{d}/{kind}-images-idx3-ubyte.gz").read(), np.uint8, offset=16).reshape(-1, 784)
    return x, np.frombuffer(gzip.open(f"{d}/{kind}-labels-idx1-ubyte.gz").read(), np.uint8, offset=8)
