"""LAB FILE. Runs the author's prepro.py and repro.py unmodified except for the seed.

usage: seeded.py ORDER SEED
ORDER  'train,test' or 'test,train': the order prepro.py visits its splits in. The
       author iterates over a *set* of strings, so this order depends on Python's
       per-process hash randomisation, and it decides which MNIST digits are drawn.
SEED   replaces 1337 in both scripts (1337 leaves the author's code unchanged).
"""
import runpy
import sys

order, seed = sys.argv[1], int(sys.argv[2])
src = open("prepro.py").read()
assert "for split in {'train', 'test'}:" in src
src = src.replace("for split in {'train', 'test'}:", f"for split in {order.split(',')!r}:")
open("prepro_lab.py", "w").write(src.replace("1337", str(seed)))
open("repro_lab.py", "w").write(open("repro.py").read().replace("1337", str(seed)))
print(f"LAB order={order} seed={seed}")
runpy.run_path("prepro_lab.py", run_name="__main__")
sys.argv = ["repro.py"]
runpy.run_path("repro_lab.py", run_name="__main__")
