"""Experiment 3: can the runner tell *why* a run failed? 26 small scripts, each really
executed in the sandbox. Expected labels were written with the scripts, before any run.
Baseline: what an exit code alone can say (success or implementation failure)."""
import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from ril import runner  # noqa: E402

C = [  # name, expected, script, claimed accuracy (or None)
 ("prints_claimed_value", "successful_replication", "print('accuracy 0.912')", "0.912"),
 ("rounds_to_claimed", "successful_replication", "print('accuracy', 0.91234)", "0.912"),
 ("different_value", "numerical_discrepancy", "print('accuracy 0.871')", "0.912"),
 ("sign_flipped", "numerical_discrepancy", "print('accuracy -0.912')", "0.912"),
 ("missing_package", "missing_dependency", "import lightgbm_nonexistent", None),
 ("missing_subpackage", "missing_dependency", "from sktime_missing.transforms import Rocket", None),
 ("missing_binary", "missing_dependency", "import subprocess,sys\nr=subprocess.run('Rscript_x a.R',shell=True)\nsys.exit(r.returncode)", None),
 ("missing_csv", "missing_dataset", "import pandas as pd\npd.read_csv('data/train.csv')", None),
 ("missing_weights", "missing_dataset", "open('weights/model_best.pth','rb')", None),
 ("download_blocked", "missing_dataset", "import urllib.request\nurllib.request.urlopen('https://example.org/d.zip')", None),
 ("openml_blocked", "missing_dataset", "from sklearn.datasets import fetch_openml\nfetch_openml('mnist_784')", None),
 ("removed_time_clock", "environment_failure", "import time\ntime.clock()", None),
 ("removed_np_float", "environment_failure", "import numpy as np\nnp.float(3)", None),
 ("removed_sklearn_module", "environment_failure", "from sklearn.cross_validation import train_test_split", None),
 ("removed_keyword", "environment_failure", "from sklearn.linear_model import SGDClassifier\nSGDClassifier(n_iter=5)", None),
 ("python2_print", "environment_failure", "print 'accuracy', 0.9", None),
 ("removed_stdlib", "environment_failure", "import imp", None),
 ("needs_gpu", "environment_failure", "raise RuntimeError('Found no NVIDIA driver on your system. CUDA is required')", None),
 ("shape_bug", "implementation_failure", "import numpy as np\nnp.zeros((3,4))@np.zeros((3,4))", None),
 ("name_error", "implementation_failure", "acc = undefined_variable", None),
 ("assertion", "implementation_failure", "x=[1,2]\nassert len(x)==3, 'bad batch'", None),
 ("needs_arguments", "insufficient_information", "import argparse\np=argparse.ArgumentParser();p.add_argument('--config',required=True);p.parse_args()", None),
 ("needs_env_var", "insufficient_information", "import os\nos.environ['EXPERIMENT_ROOT']", None),
 ("swallowed_error", "silent_failure", "import logging\ntry:\n    1/0\nexcept Exception as e:\n    logging.error('job failed! reason: %s', e)", None),
 ("endless", "resource_limit", "while True: pass", None),
 ("too_much_memory", "resource_limit", "import numpy as np\nnp.ones((200000,200000))", None),
]


def run():
    rows = []
    for name, want, src, claimed in C:
        with tempfile.TemporaryDirectory() as t:
            (Path(t) / "main.py").write_text(src + "\n")
            r = runner.run(["python", "main.py"], t, timeout=20, mem_gb=2, label=name)
        got = r["diagnosis"]
        if got == "completed" and claimed:
            import re
            got = runner.compare(claimed, float(re.findall(r"-?[\d.]+", r["stdout"])[-1]))["outcome"]
        base = "successful_replication" if r["exit_code"] == 0 else "implementation_failure"
        rows.append(dict(case=name, expected=want, got=got, exit_code_only=base, ok=got == want, reason=r["diagnosis_reason"][:160]))
    conf = [r for r in rows if r["expected"] in ("implementation_failure", "missing_dependency")]
    return dict(rows=rows, correct=sum(r["ok"] for r in rows), of=len(rows), exit_code_correct=sum(r["exit_code_only"] == r["expected"] for r in rows),
                implementation_vs_dependency=dict(correct=sum(r["ok"] for r in conf), of=len(conf)), wrong=[(r["case"], r["expected"], r["got"]) for r in rows if not r["ok"]])


if __name__ == "__main__":
    print(json.dumps(run(), indent=1))
