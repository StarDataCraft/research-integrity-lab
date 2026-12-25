"""Audit engine: fetch pinned sources, build environments, run checks, attach evidence.

An audit is a JSON file. It binds claims to measurements; it never contains a verdict.
Verdicts come from comparing the claim with what the run printed (`runner.compare`) and
from `model.decide_status`.
"""
from __future__ import annotations

import gzip
import hashlib
import json
import os
import re
import shutil
import subprocess
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from . import leakage, runner, stats
from .ingest import ingest
from .ledger import Ledger
from .model import Direction as D, Edge, Evidence, Kind, Node, Rel, Source, Strength as S

HOME = Path(os.environ.get("RIL_HOME", Path.home() / ".cache/ril"))


def fetch(repo: str, commit: str) -> Path:
    """Clone a public repository at an exact commit. Repository code is not executed here."""
    d = HOME / "sources" / f"{repo.replace('/', '__')}@{commit[:10]}"
    if not d.exists():
        d.parent.mkdir(parents=True, exist_ok=True)
        tmp = d.with_suffix(".partial")
        shutil.rmtree(tmp, ignore_errors=True)
        git = lambda *a: subprocess.run(["git", "-c", "core.hooksPath=/dev/null", "-C", str(tmp), *a], check=True, capture_output=True)
        tmp.mkdir()
        git("init", "-q"); git("remote", "add", "origin", f"https://github.com/{repo}")
        git("fetch", "-q", "--depth", "1", "origin", commit); git("checkout", "-q", "FETCH_HEAD")
        tmp.rename(d)
    return d


def environment(spec: dict | None) -> tuple[Path | None, dict]:
    """Build a venv from exact pins. Only packages the audit names are installed --
    never a repository's own requirements file, setup.py or install script."""
    if not spec:
        return None, {}
    key = hashlib.sha256(json.dumps(spec, sort_keys=True).encode()).hexdigest()[:10]
    d = HOME / "envs" / f"{spec['name']}-{key}"
    py = d / "bin/python"
    if not (d / "ready").exists():
        base = spec.get("python")
        if base:
            uv = shutil.which("uv")
            if not uv:
                raise RuntimeError(f"environment '{spec['name']}' needs Python {base}; install uv or set RIL_PY_{base.replace('.', '')}")
            exe = os.environ.get(f"RIL_PY_{base.replace('.', '')}") or subprocess.run(
                [uv, "python", "find", base], capture_output=True, text=True).stdout.strip()
        else:
            exe = shutil.which("python3")
        subprocess.run([exe, "-m", "venv", "--copies", str(d)], check=True, capture_output=True)
        subprocess.run([str(py), "-m", "pip", "install", "-q", "--only-binary=:all:", *spec["pip"]], check=True, capture_output=True)
        (d / "ready").write_text(json.dumps(spec))
    return py, spec


def _run_one(rid, r, root, base, sources, envs, cache: Path, fresh):
    overlay = {}
    for dest, src in r.get("files", {}).items():
        if src.startswith("@"):                       # @source/path, unpacked when dest has no .gz
            name, rel = src[1:].split("/", 1)
            p = sources[name] / rel
            if p.suffix == ".gz" and not dest.endswith(".gz"):
                q = HOME / "unpacked" / hashlib.sha256(str(p).encode()).hexdigest()[:12] / p.stem
                if not q.exists():
                    q.parent.mkdir(parents=True, exist_ok=True)
                    q.write_bytes(gzip.decompress(p.read_bytes()))
                p = q
        else:
            p = (base / src).resolve()
        overlay[dest] = p
    hashes = {d: hashlib.sha256(Path(p).read_bytes()).hexdigest()[:16] for d, p in overlay.items()}
    key = hashlib.sha256(json.dumps([r["cmd"], r.get("vars"), r.get("env"), hashes, root.name], sort_keys=True).encode()).hexdigest()[:16]
    f = cache / f"{rid}-{key}.json"
    if f.exists() and not fresh:
        rec = json.loads(f.read_text())
        rec["reused"] = True
        rec["diagnosis"], rec["diagnosis_reason"] = runner.diagnose(rec)
        return rid, rec
    py = environment(envs[r["env"]])[0] if r.get("env") else None      # built only when something must run
    rec = runner.run(r["cmd"], root, python=py, timeout=r.get("timeout", 600), env=r.get("vars"), overlay=overlay, label=rid)
    rec["lab_file_hashes"] = hashes
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps(rec, indent=1))
    rec["reused"] = False
    return rid, rec


def measurements(rec) -> dict:
    out = {}
    for l in rec["stdout"].splitlines():
        if l.startswith("RIL "):
            out.update(json.loads(l[4:]))
    return out


TRANSFORM = {"percent_more": lambda x: 100 * (x - 1), "percent": lambda x: 100 * x, None: lambda x: x}


class Audit:
    def __init__(self, path, ledger: Ledger, results="results", fresh=False, jobs=2):
        self.path = Path(path)
        self.spec = json.loads(self.path.read_text())
        self.name, self.ledger, self.fresh, self.jobs = self.spec["project"], ledger, fresh, jobs
        self.cache = Path(results) / self.name / "runs"

    def ingest(self):
        s = self.spec
        self.root = fetch(s["repo"], s["commit"])
        self.ing = ingest(self.root, self.name)
        for m in s.get("claims_added_by_auditor", []):
            self.ing.claims.append(Node(Kind.CLAIM, self.name, m["text"], Source(m["file"], m["line"], m.get("section", ""), m["text"]),
                                        dict(types=["metric"], numbers=m.get("numbers", []), metric="", hedged=False, causal=False,
                                             uncertainty=False, relative="", questions=[], origin="auditor")))
        self.ledger.add_project(self.name, {k: s[k] for k in ("repo", "commit", "license", "role") if k in s} | dict(skipped=self.ing.skipped))
        self.ledger.add_nodes(self.ing.claims + self.ing.nodes)
        for e in self.ing.edges:
            self.ledger.add_edge(e)
        return self

    def static(self):
        """Checks that execute nothing."""
        self.findings = stats.review_claims(self.ing, self.spec.get("test_sizes"))
        for f, info in self.ing.scripts.items():
            if "source" in info:
                try:
                    self.findings += leakage.scan_code(f, info["source"])
                except SyntaxError:
                    pass
        for f in self.findings:
            if f.claim_id and f.basis == "mechanical" and f.certainty == "confirmed":
                self.ledger.add_evidence(Evidence(f.claim_id, D.CONTRADICTS, S.INTERNAL, f.message, f.evidence, {"check": f.check}))
        self._saved_outputs()
        return self

    def _saved_outputs(self):
        """Notebook prose against the outputs saved in the same notebook, nearest cells first."""
        for c in self.ing.claims:
            cells = self.ing.scripts.get(c.source.file, {}).get("cells")
            nums = [n for n in c.attrs["numbers"] if "." in n]
            if not cells or not nums:
                continue
            near = " ".join(o for k, _, o in cells if abs(k - c.source.line) <= 2)
            pool = [float(x) for x in re.findall(r"(?<![\w.])\d+\.\d+(?![\w.])", near)]
            hit = lambda n: any(abs(v * f + g - float(n.rstrip("% ").replace(",", ""))) <= runner.rounding_tolerance(n) + 1e-9
                                for v in pool for f, g in ((1, 0), (100, 0), (100, -100)))
            if all(hit(n) for n in nums):
                self.ledger.add_evidence(Evidence(c.id, D.SUPPORTS, S.SAVED_OUTPUT, "Every decimal in the sentence appears in a saved output within two cells of it.",
                                                  dict(numbers=nums), {"file": c.source.file}))

    def execute(self):
        s, base = self.spec, self.path.parent
        sources = {k: fetch(v["repo"], v["commit"]) for k, v in s.get("sources", {}).items()}
        envs = {name: {"name": name, **e} for name, e in s.get("environments", {}).items()}
        with ThreadPoolExecutor(self.jobs) as ex:
            self.runs = dict(ex.map(lambda kv: _run_one(kv[0], kv[1], self.root, base, sources, envs, self.cache, self.fresh), s["runs"].items()))
        self.values = {}
        for rid, rec in self.runs.items():
            self.values[rid] = measurements(rec)
            rec["purpose"] = s["runs"][rid].get("purpose", "")
            self.ledger.add_run(self.name, {k: v for k, v in rec.items() if k not in ("stdout", "stderr")} |
                                dict(stdout_tail=rec["stdout"][-1500:], stderr_tail=rec["stderr"][-1500:]))
            self.ledger.add_nodes([Node(Kind.VERIFICATION, self.name, f"{rid}: {s['runs'][rid].get('purpose', '')}", None,
                                        dict(run_id=rec["run_id"], diagnosis=rec["diagnosis"]), id=rec["run_id"])])
        for c in s["checks"]:
            self._check(c)
        return self

    def find_claim(self, sel):
        hits = [c for c in self.ing.claims if (sel.get("file") in (None, c.source.file)) and re.search(sel["match"], c.text)
                and sel.get("line") in (None, c.source.line)]
        if len(hits) != 1:
            raise LookupError(f"{self.name}: selector {sel} matches {len(hits)} claims")
        return hits[0]

    def _get(self, ref):
        """'run.key', 'run:regex' (last match in the program's own output), or a list of either."""
        if isinstance(ref, list):
            return [self._get(r) for r in ref]
        if isinstance(ref, (int, float)):
            return ref
        m = re.match(r"([\w-]+)([.:])(.+)", ref, re.S)
        rid, how, key = m.groups()
        if how == ".":
            return self.values[rid][key]
        return float(re.findall(key, self.runs[rid]["stdout"])[-1].replace(",", ""))

    def _check(self, c):
        claim = self.find_claim(c["claim"])
        ref = c.get("measure") or c.get("run")
        first = ref[0] if isinstance(ref, list) else ref
        rid = re.match(r"[\w-]+", str(first)).group(0)
        rec = self.runs[rid]
        prov = dict(run=rec["run_id"], command=rec["command"], check=rid, exit_code=rec["exit_code"], python=rec["python"], mode=c.get("mode", "recomputed"))
        kind = c["kind"]
        if kind == "attempt" or (rec["diagnosis"] not in ("completed", "silent_failure") and not self.values[rid]):
            # the run could not decide: record why, claim nothing about the claim
            why = self.values[rid].get("first_reason") or rec["diagnosis_reason"]
            ev = Evidence(claim.id, D.NEUTRAL, S.EXECUTED, f"{rec['diagnosis'].replace('_', ' ')}: {why}"[:300] + (f" {c['note']}" if c.get("note") else ""),
                          dict(outcome=rec["diagnosis"]), prov)
        elif kind == "value":
            f = TRANSFORM[c.get("transform")]
            v = self._get(ref)
            v = [f(x) for x in v] if isinstance(v, list) else f(v)
            res = runner.compare(c["claimed"], v, c.get("band"))
            d = {"exact": D.SUPPORTS, "truncated": D.SUPPORTS, "inside_spread": D.PARTIAL, "inside_band": D.PARTIAL, "last_digit": D.PARTIAL, "outside": D.CONTRADICTS}[res["verdict"]]
            if d == D.CONTRADICTS and c.get("same_protocol") is False:
                d = D.NEUTRAL      # a mismatch under a guessed protocol says nothing about the original
            if c.get("covers") == "part" and d == D.SUPPORTS:
                d = D.PARTIAL
            ev = Evidence(claim.id, d, S.EXECUTED, c["what"], res, prov)
        elif kind == "at_least":
            v = self._get(ref)
            ok = v >= float(c["claimed"])
            good = D.PARTIAL if c.get("covers") == "part" else D.SUPPORTS
            ev = Evidence(claim.id, good if ok else D.CONTRADICTS, S.EXECUTED, c["what"], dict(claimed=f">= {c['claimed']}", measured=v), prov)
        elif kind == "equals":
            v = self._get(ref)
            ev = Evidence(claim.id, D.SUPPORTS if str(v) == str(c["claimed"]) else D.CONTRADICTS, S.EXECUTED, c["what"], dict(claimed=c["claimed"], measured=v), prov)
        elif kind == "threat":
            a, b = self._get(ref), self._get(c["against"])
            gap = a - b
            hit = abs(gap) >= c["min_gap"]
            ev = Evidence(claim.id, D.THREATENS if hit else D.NEUTRAL, S.EXECUTED,
                          c["what"] if hit else f"Checked and not confirmed: {c['what']}", dict(measured=a, against=b, gap=round(gap, 4), min_gap=c["min_gap"]), prov)
        else:
            raise ValueError(kind)
        self.ledger.add_evidence(ev)
        self.ledger.add_edge(Edge(rec["run_id"], {D.SUPPORTS: Rel.REPRODUCES, D.PARTIAL: Rel.REPRODUCES, D.CONTRADICTS: Rel.CONTRADICTS,
                                                  D.THREATENS: Rel.THREATENS, D.NEUTRAL: Rel.DEPENDS_ON}[ev.direction], claim.id, ev.summary))

    def review(self):
        from .review import committee
        found = committee(self)
        self.ledger.add_findings(self.name, found)
        return self

    def all(self):
        return self.ingest().static().execute().review()
