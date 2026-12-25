"""Artifact ingestion: walk a repository, extract claims, metrics, configuration,
data dependencies, evaluation code, limitations -- each traced to file and line."""
from __future__ import annotations

import ast
import hashlib
import json
import re
from dataclasses import dataclass, field
from pathlib import Path

from .model import Edge, Kind, Node, Rel, Source

TEXT_EXT = {".md", ".markdown", ".rst", ".txt", ".tex"}
CONF_EXT = {".yaml", ".yml", ".toml", ".cfg", ".ini"}
SKIP_DIRS = {".git", "node_modules", "__pycache__", ".venv", "venv", "site-packages"}
MAX_BYTES = 5_000_000

NUM = r"(?<![\w.])[-+]?\d[\d,]*(?:\.\d+)?(?:[eE][-+]?\d+)?"
METRIC = (r"accurac(?:y|ies)|error(?:s| rates?)?|loss|f1|auc|auroc|precision|recall|sensitivity|specificity|"
          r"bleu|rouge|perplexity|rmse|mae|mse|r2|r\^2|concordance|correlation|rate|miss(?:es|classif\w*)|"
          r"speed-?up|latency|throughput|score|prevalence|hazard|odds|p-?value|performance|mistakes")
COMPARE = (r"outperform\w*|better|worse|improv\w*|higher|lower|faster|slower|superior|exceed\w*|surpass\w*|"
           r"reduc\w*|increas\w*|decreas\w*|more likely|less likely|more often|less often|twice|times as|more than|less than|"
           r"beats?|gain|overpredict\w*|underpredict\w*|more accurate|significant(?:ly)?|similar")
CAUSAL = r"\bcaus\w*|\bbecause of\b|\bdue to\b|\bleads? to\b|\bresults? in\b|\bdrives?\b|\bresponsible for\b|\bcomes from\b"
NOVEL = r"\bthe first (?:to|real|work|study|application|method|system|model|demonstration|open)\b|\bnovel\b|\bearliest\b|state[- ]of[- ]the[- ]art|\bSOTA\b|\bunprecedented\b|\bnew (?:method|approach|dataset|algorithm)\b"
RESULTY = r"\bwe (?:find|found|show|showed|observe|achieve|obtain|demonstrate)\w*|\bachiev\w+|\bcan be reproduced\b|\bis able to\b|\bconfirm\w*|\bdemonstrat\w*"
HEDGE = r"\bmay\b|\bmight\b|\bcould\b|\bexpect\b|\bbelieve\b|\bapproximat\w*|\babout\b|\broughly\b|\bpotentially\b|\bprobably\b|\bto my knowledge\b"
LIMIT = (r"\blimitation|\bassum\w+|\bguess\w*|\bnot (?:specified|described|mentioned|clear|exactly|tested)\b|haven't|\bcaveat|"
         r"\bmay differ\b|\bdon't have\b|\bunclear\b|\bdoes not (?:say|describe)\b|\bonly simulated\b|\bmissing data\b")
CONFIGY = r"\b(?:learning rate|batch size|epochs?|hidden|layers?|kernel|stride|dropout|seed|passes)\b"
DATASIZE = r"\b(?:examples?|samples?|images?|digits|rows|participants|defendants|subjects|classes|patients|classifiers|parameters)\b"
IMPERATIVE = r"^(?:please|run|install|use|see|check|visit|download|make sure|click|clone|note that you|feel free|you are welcome|thanks)\b"
METRIC_COL = re.compile(METRIC, re.I)


@dataclass
class Ingested:
    project: str
    root: Path
    claims: list[Node] = field(default_factory=list)
    nodes: list[Node] = field(default_factory=list)
    edges: list[Edge] = field(default_factory=list)
    scripts: dict[str, dict] = field(default_factory=dict)
    documents: list[str] = field(default_factory=list)
    skipped: list[str] = field(default_factory=list)


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()[:16]


def ingest(root, project=None) -> Ingested:
    root = Path(root).resolve()
    ing = Ingested(project or root.name, root)
    for p in sorted(root.rglob("*")):
        rel = p.relative_to(root)
        if not p.is_file() or p.is_symlink() or SKIP_DIRS & set(rel.parts):
            continue
        ext, name = p.suffix.lower(), str(rel)
        if p.stat().st_size > MAX_BYTES and ext not in {".csv", ".db"}:
            ing.skipped.append(f"{name}: larger than {MAX_BYTES} bytes")
            continue
        try:
            if ext in TEXT_EXT or p.name.upper().startswith("README"):
                if p.name.lower() in {"requirements.txt", "license.txt"}:
                    continue
                if re.search(r"\.(ja|zh|zh-cn|ko|fr|es|de|ru)\.md$", p.name, re.I):
                    ing.skipped.append(f"{name}: translation of another document")
                    continue
                _markdown(ing, name, p.read_text(errors="replace"), sha(p))
            elif ext == ".ipynb":
                _notebook(ing, name, json.loads(p.read_text()), sha(p))
            elif ext == ".py":
                _python(ing, name, p.read_text(errors="replace"), sha(p))
            elif ext in CONF_EXT or ext == ".json":
                ing.nodes.append(Node(Kind.METHOD, ing.project, f"configuration file {name}", Source(name, 1, file_sha256=sha(p))))
            elif ext in {".csv", ".tsv"}:
                with p.open(errors="replace") as f:
                    head = f.readline().strip()
                    rows = sum(1 for _ in f)
                ing.nodes.append(Node(Kind.DATASET, ing.project, f"{name}: {rows} data lines, {head.count(',') + 1} columns",
                                      Source(name, 1, file_sha256=sha(p)), {"path": name}))
        except (json.JSONDecodeError, SyntaxError, UnicodeError) as e:
            ing.skipped.append(f"{name}: {type(e).__name__}: {e}")
    _link(ing)
    return ing


# -- documents ---------------------------------------------------------------
def sentences(text):
    text = re.sub(r"\b(e\.g|i\.e|et al|vs|Fig|Eq|etc|approx|cf|Dr|No)\.", lambda m: m.group(0)[:-1] + "\u2024", text)
    parts = re.split(r"(?<=[.!?])[\"')*_]*\s+(?=[\"'(*_\[]*[A-Z0-9])", text)
    return [s.replace("\u2024", ".").strip() for s in parts if s.strip()]


def clean_md(s):
    s = re.sub(r"!\[[^\]]*\]\([^)]*\)", " ", s)
    s = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", s)
    s = re.sub(r"<[^>]+>|https?://\S+", " ", s)
    s = re.sub(r"\\\*|(?<=[\w)]) \* (?=[\w(])|(?<=\d)\*(?=\d)", "×", s).replace("\\_", "_")
    return re.sub(r"[*`]+|(?<!\w)_+|_+(?!\w)", "", s).strip()


def classify_sentence(s: str) -> dict | None:
    """Decide whether a sentence is a testable claim. Returns attributes, or None.

    Rule-based on purpose: every decision can be explained, and no model is needed.
    """
    t = clean_md(s)
    low = t.lower()
    if len(t) < 12 or t.endswith("?") or re.match(IMPERATIVE, low) or low.startswith(("todo", "copyright")):
        return None
    has = lambda rx: bool(re.search(rx, low, re.I))
    nums = [n for n in re.findall(NUM + r"\s*%?", t) 
            if not re.fullmatch(r"(19|20)\d\d", n.strip()) or re.search(rf"\b{n.strip()}\s+{DATASIZE}", t)]
    metric = re.search(rf"\b(?:{METRIC})\b", low)
    comp, causal, novel, res = has(rf"\b(?:{COMPARE})\b"), has(CAUSAL), has(NOVEL), has(RESULTY)
    types = []
    if nums and metric:
        types.append("metric")
    if comp and (nums or metric or res or causal):
        types.append("comparison")
    if causal and (metric or comp or res):
        types.append("causal")
    if novel:
        types.append("novelty")
    if nums and has(DATASIZE):
        types.append("quantity")
    if res and not types:
        types.append("finding")
    if not types:
        return None
    if types == ["quantity"] and has(CONFIGY) and not has(r"\bexamples|samples|images|digits\b"):
        return None
    return dict(types=types, numbers=[n.strip() for n in nums], metric=metric.group(0) if metric else "",
                hedged=has(HEDGE), causal=causal, uncertainty=has(r"±|\+/-|confidence interval|\bstd\b|standard (?:error|deviation)|\bci\b|p\s*[<=]"),
                relative=("relative" if has(r"%\s+(?:more|less|better|higher|lower)|relative") else
                          "absolute" if has(r"percentage point|absolute") else "unstated") if comp else "")


def verification_questions(text: str, a: dict) -> list[str]:
    q = []
    if "comparison" in a["types"]:
        q.append("Compared against which baseline, and was it implemented and tuned with the same care?")
        if a["relative"] == "unstated" and any("%" in n for n in a["numbers"]):
            q.append("Is the difference absolute (percentage points) or relative?")
    if "metric" in a["types"]:
        q += ["On which dataset and split, and under what evaluation protocol?", "Can the number be reproduced?"]
        if not a["uncertainty"]:
            q.append("Are repeated runs or an uncertainty estimate available?")
    if "causal" in a["types"]:
        q.append("What experiment separates this cause from the alternatives?")
    if "novelty" in a["types"]:
        q.append("Which prior work was searched, and does it support the priority claim?")
    if "quantity" in a["types"]:
        q.append("Does a direct count of the released data give this number?")
    return q


def _claim(ing, file, line, section, text, attrs, h):
    t = clean_md(text)
    n = Node(Kind.CLAIM, ing.project, t, Source(file, line, section, t[:400], h),
             {**attrs, "questions": verification_questions(t, attrs)})
    if all(c.id != n.id for c in ing.claims):
        ing.claims.append(n)
    return n


def _prose(ing, file, line, section, text, h):
    for s in sentences(text):
        a = classify_sentence(s)
        if a:
            _claim(ing, file, line, section, s, a, h)
        if re.search(LIMIT, s, re.I):
            kind = Kind.ASSUMPTION if re.search(r"\bassum|\bguess", s, re.I) else Kind.LIMITATION
            ing.nodes.append(Node(kind, ing.project, clean_md(s), Source(file, line, section, file_sha256=h)))


def _markdown(ing, file, text, h, base=0, section=""):
    if not base:
        ing.documents.append(file)
    lines, i = text.splitlines(), 0
    para, start = [], 0

    def flush():
        nonlocal para
        if para:
            _prose(ing, file, start + base, section, " ".join(para), h)
        para = []

    while i < len(lines):
        ln = lines[i]
        if re.match(r"\s*(```|~~~)", ln):
            flush()
            j = i + 1
            while j < len(lines) and not re.match(r"\s*(```|~~~)", lines[j]):
                _printed_result(ing, file, j + 1 + base, section, lines[j], h)
                j += 1
            i = j + 1
            continue
        if m := re.match(r"\s{0,3}#+\s+(.*)", ln):
            flush()
            section = clean_md(m.group(1))
        elif re.match(r"\s*\|.*\|", ln) and i + 1 < len(lines) and re.match(r"\s*\|?[\s:|-]+\|?\s*$", lines[i + 1]):
            flush()
            i = _table(ing, file, lines, i, base, section, h)
            continue
        elif re.match(r"\s*(?:[-*+]|\d+\.)\s+", ln):
            flush()
            para, start = [re.sub(r"^\s*(?:[-*+]|\d+\.)\s+", "", ln)], i + 1
        elif not ln.strip():
            flush()
        else:
            if not para:
                start = i + 1
            para.append(ln.strip())
        i += 1
    flush()


def _printed_result(ing, file, line, section, ln, h):
    """A line of program output pasted into a document is a reported result."""
    if re.search(rf"\b(?:{METRIC})\b\W{{0,3}}\s*{NUM}", ln, re.I) and not re.match(r"\s*[$>#]|.*[=(]\s*$", ln):
        nums = [n.strip() for n in re.findall(NUM + r"\s*%?", ln)]
        _claim(ing, file, line, section, ln.strip(), dict(types=["metric", "printed_output"], numbers=nums,
               metric=re.search(rf"\b(?:{METRIC})\b", ln, re.I).group(0), hedged=False, causal=False,
               uncertainty=False, relative=""), h)


def _table(ing, file, lines, i, base, section, h):
    split = lambda r: [clean_md(c) for c in re.split(r"(?<!\\)\|", r.strip().strip("|"))]
    head = split(lines[i])
    cols = [k for k, c in enumerate(head) if METRIC_COL.search(c)]
    i += 2
    while i < len(lines) and "|" in lines[i] and lines[i].strip():
        row = split(lines[i])
        for k in cols:
            if k < len(row) and re.fullmatch(NUM + r"\s*%?(?:\s*(?:±|\+/-)\s*[\d.]+)?", row[k]):
                _claim(ing, file, i + 1 + base, section, f"{row[0]}: {head[k]} = {row[k]}",
                       dict(types=["metric", "table_cell"], numbers=[row[k]], metric=head[k], hedged=False, causal=False,
                            uncertainty="±" in row[k] or "+/-" in row[k], relative="", row=row[0], column=head[k]), h)
        i += 1
    return i


def _notebook(ing, file, nb, h):
    """Cells become virtual lines: `line` is the cell index, so a finding points at a cell."""
    ing.documents.append(file)
    section, code, saved = "", [], []
    for k, c in enumerate(nb.get("cells", [])):
        src = "".join(c.get("source", []))
        if c["cell_type"] == "markdown":
            for ln in src.splitlines():
                if m := re.match(r"\s{0,3}#+\s+(.*)", ln):
                    section = clean_md(m.group(1))
                elif ln.strip():
                    _prose(ing, file, k, section, re.sub(r"^\s*(?:[-*+]|\d+\.)\s+", "", ln), h)
        elif c["cell_type"] == "code":
            outs = "\n".join("".join(o.get("text") or o.get("data", {}).get("text/plain") or "") for o in c.get("outputs", []))
            saved.append((k, src, outs))
            if not src.lstrip().startswith("%%"):
                code.append("".join("\n" if l.lstrip().startswith(("%", "!")) else l for l in src.splitlines(True)))
    try:
        _python(ing, file, "\n".join(code), h)
    except SyntaxError as e:
        ing.skipped.append(f"{file}: code cells do not parse as one Python 3 module ({e.msg})")
    ing.scripts.setdefault(file, {})["cells"] = saved


# -- code --------------------------------------------------------------------
def _python(ing, file, text, h):
    tree = ast.parse(text)
    info = dict(imports=set(), reads=[], metrics=[], splits=[], seeds=[], tests=[], source=text)
    for n in ast.walk(tree):
        if isinstance(n, ast.Import):
            info["imports"] |= {a.name.split(".")[0] for a in n.names}
        elif isinstance(n, ast.ImportFrom) and n.module and not n.level:
            info["imports"].add(n.module.split(".")[0])
        elif isinstance(n, ast.Call):
            f = ast.unparse(n.func)
            tail, where = f.split(".")[-1], (n.lineno, ast.unparse(n)[:160])
            if tail in {"open", "read_csv", "read_json", "read_parquet", "loadtxt", "genfromtxt", "load", "load_dataset", "read_excel"}:
                info["reads"].append(where)
            elif re.search(r"_score$|accuracy|classification_report|mean_squared|auc$|confusion_matrix", tail) or tail == "score":
                info["metrics"].append(where)
            elif tail in {"train_test_split", "KFold", "StratifiedKFold", "GroupKFold", "TimeSeriesSplit", "cross_val_score"}:
                info["splits"].append(where)
            elif "seed" in tail or any(k.arg == "random_state" for k in n.keywords):
                info["seeds"].append(where)
            if tail in {"ttest_ind", "ttest_rel", "wilcoxon", "mannwhitneyu", "f_oneway", "chi2_contingency", "pearsonr", "spearmanr"}:
                info["tests"].append(where)
    ing.scripts[file] = info
    code = Node(Kind.CODE, ing.project, file, Source(file, 1, file_sha256=h), {"imports": sorted(info["imports"])})
    ing.nodes.append(code)
    for kind, key in ((Kind.EXPERIMENT, "splits"), (Kind.METRIC, "metrics"), (Kind.METHOD, "tests")):
        for ln, call in info[key]:
            n = Node(kind, ing.project, call, Source(file, ln, file_sha256=h))
            ing.nodes.append(n)
            ing.edges.append(Edge(n.id, Rel.IMPLEMENTED_BY, code.id))
    for ln, call in info["reads"]:
        ing.edges.append(Edge(code.id, Rel.DERIVED_FROM, make_dataset(ing, file, ln, call, h).id))


def make_dataset(ing, file, ln, call, h):
    lit = re.search(r"['\"]([^'\"]+)['\"]", call)
    n = Node(Kind.DATASET, ing.project, lit.group(1) if lit else call, Source(file, ln, file_sha256=h), {"read_by": file})
    ing.nodes.append(n)
    return n


def _link(ing):
    """Link documents to code they name, and claims to the limitations stated beside them."""
    code = {n.text: n for n in ing.nodes if n.kind == Kind.CODE}
    for c in ing.claims:
        for n in ing.nodes:
            if n.kind in (Kind.LIMITATION, Kind.ASSUMPTION) and n.source.file == c.source.file \
                    and n.source.section == c.source.section and abs(n.source.line - c.source.line) <= 3 and n.text != c.text:
                ing.edges.append(Edge(c.id, Rel.DEPENDS_ON, n.id, "stated beside the claim"))
        if c.source.file in code:
            ing.edges.append(Edge(c.id, Rel.SUPPORTED_BY, code[c.source.file].id, "same notebook"))
    for doc in ing.documents:
        body = (ing.root / doc).read_text(errors="replace")
        for name, node in code.items():
            if name != doc and Path(name).name in body:
                for c in ing.claims:
                    if c.source.file == doc and "printed_output" in c.attrs["types"]:
                        ing.edges.append(Edge(c.id, Rel.SUPPORTED_BY, node.id, "script named in the same document"))
