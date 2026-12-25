"""Reproducibility runner: isolated execution, full logging, failure diagnosis."""
from __future__ import annotations

import ast
import hashlib
import json
import os
import re
import resource
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from pathlib import Path

NOBODY = 65534

# Outcomes the brief names, plus three it does not that real runs forced on us.
OUTCOMES = ("successful_replication", "partial_replication", "numerical_discrepancy",
            "environment_failure", "missing_dependency", "missing_dataset",
            "insufficient_information", "implementation_failure", "resource_limit", "silent_failure")

RISKY = {"os.system", "os.popen", "subprocess.run", "subprocess.call", "subprocess.Popen",
         "subprocess.check_output", "shutil.rmtree", "os.remove", "eval", "exec",
         "socket.socket", "urllib.request.urlopen", "urllib.request.urlretrieve", "requests.get",
         "requests.post", "pickle.load"}


def scan_risky(path: Path):
    """List calls a human may want to see before running untrusted code. Informational:
    the sandbox, not this scan, is what contains the code."""
    hits = []
    for f in sorted(Path(path).rglob("*.py")):
        try:
            tree = ast.parse(f.read_text(errors="replace"))
        except SyntaxError:
            continue
        for n in ast.walk(tree):
            if isinstance(n, ast.Call):
                name = ast.unparse(n.func)
                if name in RISKY:
                    hits.append(f"{f.relative_to(path)}:{n.lineno} {name}")
    return hits


def isolation():
    """Pick the strongest isolation available and say honestly which one it is."""
    if os.geteuid() == 0 and shutil.which("unshare") and shutil.which("setpriv"):
        pre = ["unshare", "--net", "--pid", "--fork", "--mount-proc", "--kill-child",
               "setpriv", f"--reuid={NOBODY}", f"--regid={NOBODY}", "--clear-groups", "--no-new-privs"]
        if subprocess.run(pre + ["true"], capture_output=True).returncode == 0:
            return pre, "no network, own pid namespace, user nobody, no new privileges", True
    if shutil.which("unshare"):
        pre = ["unshare", "--map-root-user", "--net", "--pid", "--fork", "--mount-proc", "--kill-child"]
        if subprocess.run(pre + ["true"], capture_output=True).returncode == 0:
            return pre, "no network, own pid namespace, user namespace", False
    return [], "NONE beyond resource limits (unshare unavailable)", False


def run(cmd: list[str], workdir, *, python=None, timeout=600, mem_gb=5, env=None, copy=True,
        overlay=None, label="") -> dict:
    """Execute `cmd` on a throwaway copy of `workdir`.

    `python` replaces a leading "python". `overlay` maps extra files into the copy
    ({dest: source}); they are recorded, so lab additions are never confused with
    the author's files. Returns a complete run record.
    """
    prefix, iso, drop = isolation()
    if not prefix and not os.environ.get("RIL_ALLOW_UNSANDBOXED"):
        raise RuntimeError("no isolation available; set RIL_ALLOW_UNSANDBOXED=1 to run anyway")
    workdir = Path(workdir).resolve()
    tmp = Path(tempfile.mkdtemp(prefix="ril-", dir=os.environ.get("RIL_TMP")))
    box = tmp / "work"
    shutil.copytree(workdir, box, ignore=shutil.ignore_patterns(".git"))
    for dest, src in (overlay or {}).items():
        d = box / dest
        d.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(src, d)
    if drop:
        os.chmod(tmp, 0o755)
        for p in [box, *box.rglob("*")]:
            os.chown(p, NOBODY, NOBODY, follow_symlinks=False)
    exe = [str(python or sys.executable) if cmd[0] == "python" else cmd[0], *cmd[1:]]
    clean = {"PATH": "/usr/local/bin:/usr/bin:/bin", "HOME": str(box), "LANG": "C.UTF-8",
             "PYTHONDONTWRITEBYTECODE": "1", "MPLBACKEND": "Agg", "TMPDIR": str(box),
             "PYTHONUNBUFFERED": "1", **(env or {})}

    def limits():
        g = int(mem_gb * 2**30)
        resource.setrlimit(resource.RLIMIT_DATA, (g, g))
        resource.setrlimit(resource.RLIMIT_FSIZE, (2 * 2**30, 2 * 2**30))
        resource.setrlimit(resource.RLIMIT_CORE, (0, 0))

    t0 = time.time()
    p = subprocess.Popen(prefix + exe, cwd=box, env=clean, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                         text=True, errors="replace", preexec_fn=limits, start_new_session=True)
    timed_out = False
    try:
        out, err = p.communicate(timeout=timeout)
    except subprocess.TimeoutExpired:
        timed_out = True
        os.killpg(p.pid, signal.SIGKILL)
        out, err = p.communicate()
    secs = round(time.time() - t0, 2)
    artifacts = {str(f.relative_to(box)): hashlib.sha256(f.read_bytes()).hexdigest()[:16]
                 for f in box.rglob("*") if f.is_file() and f.stat().st_mtime >= t0 and f.stat().st_size < 5e7}
    shutil.rmtree(tmp, ignore_errors=True)
    rec = dict(label=label, command=" ".join(cmd), python=python_version(python), exit_code=p.returncode,
               timed_out=timed_out, timeout_s=timeout, seconds=secs, isolation=iso,
               env={k: v for k, v in (env or {}).items()},
               lab_files=sorted((overlay or {})), new_files=artifacts,
               stdout=out, stderr=err, stdout_sha256=hashlib.sha256(out.encode()).hexdigest()[:16])
    rec["run_id"] = "run-" + hashlib.sha256(json.dumps([label, cmd, env, rec["stdout_sha256"], p.returncode],
                                                       sort_keys=True).encode()).hexdigest()[:10]
    rec["diagnosis"], rec["diagnosis_reason"] = diagnose(rec)
    return rec


_versions = {}


def python_version(python=None):
    exe = str(python or sys.executable)
    if exe not in _versions:
        _versions[exe] = subprocess.run([exe, "-c", "import platform;print(platform.python_version())"],
                                        capture_output=True, text=True).stdout.strip()
    return _versions[exe]


DATA_EXT = r"\.(csv|tsv|json|jsonl|npz|npy|pt|pth|pkl|h5|hdf5|parquet|gz|zip|db|txt|dat|mat|xlsx|arff|idx\w*-ubyte)\b"

# Order matters: the first match on the LAST exception wins.
REMOVED_API = re.compile(r"module '?[\w.]+'? has no attribute|has no attribute '(clock|float|int|bool|object|append|ix|as_matrix)'|"
                         r"cannot import name|unexpected keyword argument|was removed in|no longer (?:supported|available)|"
                         r"Numba needs NumPy|compiled using NumPy|GLIBC|cannot open shared object|requires Python")


def diagnose(rec) -> tuple[str, str]:
    """Explain a run without looking at any claimed value.

    Returns 'completed' when the run finished cleanly; comparing its numbers with the
    claim is a separate step (`compare`).
    """
    err, out = rec["stderr"], rec["stdout"]
    if rec["timed_out"]:
        swallowed = _logged_failure(out + err)
        if swallowed:
            return "silent_failure", f"never exited, and logged a failure it swallowed: {swallowed}"
        return "resource_limit", f"killed after {rec['timeout_s']} s"
    if rec["exit_code"] == 0:
        swallowed = _logged_failure(out + "\n" + err)
        if swallowed:
            return "silent_failure", f"exit code 0, but the log contains a swallowed failure: {swallowed}"
        if not out.strip() and not err.strip() and not rec["new_files"]:
            return "insufficient_information", "exit code 0, but the run printed nothing and wrote no files"
        return "completed", "exit code 0"
    last = [l for l in err.strip().splitlines() if re.match(r"^[\w.]*(Error|Exception|Exit|Interrupt)\b", l)]
    msg = last[-1] if last else (err.strip().splitlines() or [""])[-1]
    if re.match(r"ModuleNotFoundError", msg):
        name = re.search(r"No module named '([\w.]+)'", msg)
        name = name.group(1) if name else "?"
        if name.split(".")[0] in sys.stdlib_module_names or name in {"imp", "distutils", "asyncore"}:
            return "environment_failure", f"standard-library module removed from this Python: {msg}"
        if name.split(".")[0] in rec.get("local_modules", ()):
            return "implementation_failure", f"the project's own module is missing: {msg}"
        return "missing_dependency", msg
    if "command not found" in err or (rec["exit_code"] == 127):
        return "missing_dependency", msg
    if re.search(r"URLError|ConnectionError|gaierror|Temporary failure in name resolution|Name or service not known|"
                 r"Max retries exceeded|Network is unreachable|Could not resolve host|LocalEntryNotFound", err):
        return "missing_dataset", f"needs a download, and the sandbox has no network: {msg}"
    if re.match(r"FileNotFoundError|IsADirectoryError|NotADirectoryError", msg) or "No such file or directory" in msg:
        if re.search(DATA_EXT, msg) or re.search(r"data|dataset", msg, re.I):
            return "missing_dataset", msg
        return "insufficient_information", f"a file the instructions never mention is missing: {msg}"
    if re.search(r"dataset not found|download=True|please download", err, re.I):
        return "missing_dataset", msg
    if re.search(r"MemoryError|Unable to allocate|std::bad_alloc|DefaultCPUAllocator|Cannot allocate memory", err) \
            or rec["exit_code"] in (-9, 137):
        return "resource_limit", msg or "killed"
    if re.search(r"CUDA|No GPUs? |nvidia|MPS backend", err, re.I):
        return "environment_failure", f"needs hardware this lab does not have: {msg}"
    if re.search(r"the following arguments are required|usage: ", err):
        return "insufficient_information", f"required arguments are not documented: {msg}"
    if re.match(r"KeyError", msg) and re.search(r"os\.environ|environ\[", err):
        return "insufficient_information", f"undocumented environment variable: {msg}"
    if re.match(r"SyntaxError", msg) and re.search(r"Missing parentheses in call to 'print'|print ", err):
        return "environment_failure", f"Python 2 source: {msg}"
    if REMOVED_API.search(msg):
        return "environment_failure", f"API absent from the installed versions: {msg}"
    return "implementation_failure", msg or f"exit code {rec['exit_code']}"


def _logged_failure(text):
    for l in text.splitlines():
        if re.search(r"\b(ERROR|CRITICAL|FATAL)\b|\bfailed! reason|^Traceback \(most recent", l):
            return l.strip()[:300]
    return ""


def rounding_tolerance(printed: str) -> float:
    """Half a unit in the last printed place: '4.09' -> 0.005."""
    m = re.fullmatch(r"\s*[-+]?[\d,]*\.?(\d*)(?:[eE]([-+]?\d+))?\s*%?\s*", printed)
    return 0.5 * 10.0 ** (-len(m.group(1)) + int(m.group(2) or 0))


def compare(claimed: str, measured, band: float | None = None) -> dict:
    """Compare a printed value with one measurement, or with a list of repeat runs.

    * exact: agrees at the precision the author printed
    * truncated: agrees if the author cut digits off instead of rounding (19.48 -> 19.4)
    * inside_spread: differs, but lies inside the range of >=5 repeat runs
    * last_digit: a decimal that is off by at most two units in its last printed place,
      which chained rounding can produce
    * inside_band: differs, but inside a tolerance the audit declared beforehand
    * outside: none of these
    """
    c = float(claimed.replace(",", "").rstrip("% "))
    vals = [float(v) for v in (measured if isinstance(measured, (list, tuple)) else [measured])]
    tol = rounding_tolerance(claimed) * (1 + 1e-9) + 1e-12
    res = dict(claimed=claimed, measured=vals[0] if len(vals) == 1 else vals, tolerance=round(tol, 10),
               difference=round(vals[0] - c, 8))
    if abs(vals[0] - c) <= tol:
        v = "exact"
    elif 0 < abs(vals[0]) - abs(c) < 2 * tol * (1 - 1e-6) and vals[0] * c > 0 and len(vals) == 1:
        v = "truncated"
    elif len(vals) >= 5 and min(vals) - tol <= c <= max(vals) + tol:
        v = "inside_spread"
    elif len(vals) == 1 and "." in claimed and abs(vals[0] - c) <= 4 * tol:
        v = "last_digit"
    elif band is not None and abs(vals[0] - c) <= band:
        v, res["band"] = "inside_band", band
    else:
        v = "outside"
    res["verdict"] = v
    res["outcome"] = {"exact": "successful_replication", "truncated": "successful_replication", "inside_spread": "partial_replication",
                      "inside_band": "partial_replication",
                      "last_digit": "partial_replication", "outside": "numerical_discrepancy"}[v]
    return res
