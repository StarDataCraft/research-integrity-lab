"""Data leakage checks, in three layers of increasing strength.

1. `scan_code`   reads source. Findings are *suspected*.
2. `check_data`  compares released train/test tables. Overlap it counts is *confirmed*.
3. `tracer.py`   runs the script with scikit-learn instrumented and follows individual
                 rows, so "a transformer was fitted on test rows" is *confirmed* by the
                 rows themselves, whatever the code looks like.
"""
from __future__ import annotations

import ast
import hashlib
import re

import numpy as np

from .model import Finding, Source

SPLITS = {"train_test_split"}
PREP = re.compile(r"Scaler|Imputer|PCA|SelectKBest|SelectPercentile|SelectFromModel|RFE|Vectorizer|Encoder|Normalizer|"
                  r"PowerTransformer|QuantileTransformer|TruncatedSVD|VarianceThreshold|KBins|NMF|Discretizer|DataFrameMapper|"
                  r"PolynomialFeatures|TfidfTransformer|FeatureHasher|LatentDirichlet")
STATELESS = re.compile(r"^(Normalizer|FeatureHasher|HashingVectorizer|PolynomialFeatures|LabelEncoder|LabelBinarizer|OneHotEncoder|OrdinalEncoder)$")
OVERSAMPLE = re.compile(r"SMOTE|ADASYN|OverSampler")
TESTY = re.compile(r"(^|_)(test|te|holdout|heldout)(_|$|\d)|[xy]_?te(st)?$|(^|[a-z_])test$", re.I)
AGG = r"\.(?:mean|median|mode|std|var|min|max|quantile)\("
TIMEY = re.compile(r"\b(date|timestamp|datetime|year|month|day)\b", re.I)


def names_in(node):
    return {n.id for n in ast.walk(node) if isinstance(n, ast.Name)} if node is not None else set()


class _Scan(ast.NodeVisitor):
    """Flow-ordered walk of one scope. Tracks which variables hold data derived from the
    full dataset by a *fitted* statistic, and which hold test rows."""

    def __init__(self, file, text):
        self.file, self.lines = file, text.splitlines()
        self.found: list[Finding] = []
        self.kind: dict[str, str] = {}        # variable -> estimator class name
        self.tainted: dict[str, tuple] = {}   # variable -> (check, line, what) awaiting a later split
        self.fitted_on: dict[str, tuple] = {} # estimator variable -> (data names, line)
        self.test: set[str] = set()
        self.derived: dict[str, set] = {}     # variable -> names it was computed from
        self.scores: dict[str, int] = {}      # variable -> line where a test score was assigned
        self.loops = 0
        self.split_seen = False
        self.target = None
        self.dated = False
        self.funcs = {}
        self.train: set[str] = set()          # names that hold training rows only (outputs of a split)
        self.stats: dict[str, int] = {}       # variable -> line where a column statistic of unsplit data was stored
        self.fold_index: set[str] = set()     # loop variables holding fold row numbers

    # helpers
    def add(self, node, check, message, action, severity="high"):
        q = self.lines[node.lineno - 1].strip()[:200] if node.lineno <= len(self.lines) else ""
        f = Finding(check, message, source=Source(self.file, node.lineno, quote=q), severity=severity,
                    reviewer="methodology", action=action)
        if all(f.key() != g.key() for g in self.found):
            self.found.append(f)

    def is_test(self, names):
        return any(n in self.test for n in names) or (any(TESTY.search(n) for n in names) and not any(re.search("train|tr$", n, re.I) for n in names))

    def ancestors(self, names):
        seen, todo = set(), list(names)
        while todo:
            n = todo.pop()
            if n not in seen:
                seen.add(n); todo += self.derived.get(n, ())
        return seen

    # visitors
    def visit_FunctionDef(self, n):
        self.funcs[n.name] = n
        inner = _Scan(self.file, "\n".join(self.lines))
        inner.kind, inner.test = dict(self.kind), {a.arg for a in n.args.args if TESTY.search(a.arg)}
        for s in n.body:
            inner.visit(s)
        for f in inner.found:
            if all(f.key() != g.key() for g in self.found):
                self.found.append(f)

    visit_AsyncFunctionDef = visit_FunctionDef

    def visit_For(self, n):
        self.loops += 1
        self.visit(n.iter)
        if re.search(r"\.split\(|KFold\(", ast.unparse(n.iter)):
            self.fold_index |= {t.id for t in ast.walk(n.target) if isinstance(t, ast.Name)}
        for s in n.body + n.orelse:
            self.visit(s)
        self.loops -= 1

    visit_While = lambda self, n: self._loop(n)

    def _loop(self, n):
        self.loops += 1
        for s in n.body:
            self.visit(s)
        self.loops -= 1

    def visit_If(self, n):
        cmp_names = names_in(n.test)
        hit = [v for v in cmp_names if v in self.scores]
        if hit and self.loops and isinstance(n.test, ast.Compare) and any(re.search("best|max|min", v, re.I) for v in cmp_names):
            self.add(n, "test_set_selection", f"A model or setting is kept because of its score on test data ('{hit[0]}').",
                     "Select on a validation split; touch the test set once.")
        self.visit(n.test)
        before = dict(self.tainted)
        for s in n.body:
            self.visit(s)
        after, self.tainted = self.tainted, dict(before)
        for s in n.orelse:
            self.visit(s)
        self.tainted = {**after, **self.tainted}

    def visit_Assign(self, n):
        t0 = n.targets[0]
        if isinstance(t0, ast.Tuple) and isinstance(n.value, ast.Tuple) and len(t0.elts) == len(n.value.elts):
            for t, v in zip(t0.elts, n.value.elts):      # a, b = f(a), f(b): judge each half alone
                self.visit_Assign(ast.copy_location(ast.Assign([t], v), n))
            return
        self.visit(n.value)
        targets = [t.id for x in n.targets for t in ast.walk(x) if isinstance(t, ast.Name)]
        used = names_in(n.value)
        call = n.value if isinstance(n.value, ast.Call) else None
        fname = ast.unparse(call.func).split(".")[-1] if call else ""
        for t in targets:
            self.derived[t] = used - {t} | self.derived.get(t, set()) if t in used else set(used)
            self.scores.pop(t, None)
            if call and re.match(r"[A-Z]", fname):
                self.kind[t] = fname
        if fname in SPLITS or (call and fname == "split" and "cv" in ast.unparse(call.func).lower()):
            # sklearn order: a_train, a_test, b_train, b_test, ...
            elts = n.targets[0].elts if isinstance(n.targets[0], ast.Tuple) else []
            held = {e.id for e in elts[1::2] if isinstance(e, ast.Name)}
            if self._train_only(used):          # splitting the training part again gives validation data
                self.train |= held
            else:
                self.test |= held
            self.train |= {e.id for e in elts[0::2] if isinstance(e, ast.Name)}
            for t in targets:
                self.tainted.pop(t, None)
                self.derived[t] = set()
            return
        elif used & self.test and not any(isinstance(c, ast.Compare) for c in ast.walk(n.value)):
            if not call or fname in {"transform", "copy", "drop", "values", "to_numpy", "array", "fillna", "predict", "predict_proba", "reshape", "astype"}:
                self.test |= set(targets)
        # subscript target assignment: df['x'] = scaler.fit_transform(df[...])
        for tnt in [self._taint_of(n.value)]:
            if tnt:
                for t in targets:
                    self.tainted[t] = tnt
        txt = ast.unparse(n.value)
        column = any(isinstance(x, ast.Subscript) for x in n.targets)
        rowwise = re.search(r"axis=1|axis='columns'|groupby", txt)
        if not self._train_only(used) and re.search(AGG, txt) and not rowwise:
            if column and not isinstance(n.value, ast.BinOp) and re.search(r"apply|where|map\(|for |fillna|replace", txt):
                for t in targets:       # a column computed from a whole-column statistic
                    self.tainted[t] = ("preprocessing_before_split", n.lineno, "a whole-column statistic")
            elif not column and call and re.match(r"mean|median|mode|std|min|max|quantile$", fname):
                for t in targets:
                    self.stats[t] = n.lineno
        base = {t.value.id for x in n.targets for t in ast.walk(x) if isinstance(t, ast.Subscript) and isinstance(t.value, ast.Name)}
        full = {u for u in used if u not in self.train | self.test and u not in {"np", "pd"} and not self.ancestors({u}) & (self.train | self.test)}
        if (base | set(targets)) & self.train and full and re.search("fillna|/", txt) and \
                re.search(r"(?:np\.(?:mean|median|std)\((?:%s)\b|\b(?:%s)\b[^()]*%s)" % ("|".join(full), "|".join(full), AGG), txt):
            self.add(n, "preprocessing_before_split", "Training rows are filled or scaled with a statistic of the whole dataset, test rows included.",
                     "Compute the statistic on the training part.", "medium")
        if not self._taint_of(n.value) and not any(isinstance(x, ast.Subscript) for x in n.targets):
            carried = [self.tainted[u] for u in used if u in self.tainted]
            for t in targets:
                if carried:
                    self.tainted[t] = carried[0]
                elif t in self.tainted and t not in used:
                    del self.tainted[t]
        if call and self._is_test_score(call):
            for t in targets:
                self.scores[t] = n.lineno
        self._target_leak(n, targets, call, fname)

    def _estimator(self, func):
        """Class name behind `x.fit(...)`, for a variable or an inline constructor."""
        v = func.value
        if isinstance(v, ast.Call):
            inner = ast.unparse(v.func).split(".")[-1]
            return self._estimator(v.func) if inner in {"fit", "set_params"} and isinstance(v.func, ast.Attribute) else inner
        return self.kind.get(v.id, "") if isinstance(v, ast.Name) else ""

    def _taint_of(self, value):
        """If `value` contains a statistic fitted on data that is still unsplit, say which."""
        for c in ast.walk(value):
            if not isinstance(c, ast.Call):
                continue
            tail = ast.unparse(c.func).split(".")[-1]
            args = set().union(*[names_in(a) for a in c.args], set()) - {"np", "pd"}
            if isinstance(c.func, ast.Attribute) and tail in {"fit_transform", "fit_resample", "fit_sample", "fit"}:
                k = self._estimator(c.func)
                if OVERSAMPLE.search(k) and args and not self._train_only(args):
                    return ("oversampling_before_split", c.lineno, k)
                if PREP.search(k) and not STATELESS.match(k) and tail != "fit" and args and not self._train_only(args):
                    return ("preprocessing_before_split", c.lineno, k)
            if isinstance(c.func, ast.Attribute) and tail == "transform":
                v = ast.unparse(c.func.value)
                if v in self.fitted_on and not self._train_only(self.fitted_on[v][0]):
                    return ("preprocessing_before_split", self.fitted_on[v][1], self.kind.get(v, "transformer"))
            if tail == "fillna" and (re.search(AGG, ast.unparse(c)) or names_in(c) & set(self.stats)) and not self._train_only(names_in(c)):
                return ("preprocessing_before_split", c.lineno, "fillna with a column statistic")
            if tail in {"qcut"} and not self._train_only(names_in(c)):
                return ("preprocessing_before_split", c.lineno, "quantile binning")
            if tail in {"scale", "minmax_scale", "robust_scale", "quantile_transform"} and args and not self._train_only(args):
                return ("preprocessing_before_split", c.lineno, tail)
        # (x - x.mean()) / x.std()
        txt = ast.unparse(value)
        if isinstance(value, ast.BinOp) and not re.search(r"axis=1|axis='columns'", txt) and \
                (re.search(AGG, txt) or names_in(value) & set(self.stats)) and not self._train_only(names_in(value)):
            return ("preprocessing_before_split", value.lineno, "manual standardisation")
        return None

    def _train_only(self, names):
        """True when the data can be traced to the training side of an earlier split.
        A name such as `X_train` proves nothing: competition files are called that too."""
        return bool((self.ancestors(names) | set(names)) & self.train)

    def _is_test_score(self, call):
        f = ast.unparse(call.func).split(".")[-1]
        scoring = f == "score" or re.search(r"_score$|accuracy|roc_auc|mean_squared_error|mean_absolute_error|^r2", f)
        used = names_in(call)
        return bool(scoring and (self.is_test(used) or self.is_test(self.ancestors(used & set(self.derived)) & self.test)))

    def _target_leak(self, n, targets, call, fname):
        v = n.value
        if isinstance(v, ast.Subscript) and any(re.fullmatch(r"y|target|labels?", t) for t in targets):
            s = v.slice
            if isinstance(s, ast.Constant) and isinstance(s.value, str):
                self.target = (s.value, ast.unparse(v.value))
                for name, (cols, node, base) in list(getattr(self, "feature_sets", {}).items()):
                    self._report_target(node, name, cols, base)
        if any(re.fullmatch(r"X|features?|data_x|x_all", t, re.I) for t in targets):
            cols, base = None, None
            if isinstance(v, ast.Name):
                cols, base = ("all", v.id)
            elif isinstance(v, ast.Attribute) and v.attr == "values" and isinstance(v.value, ast.Name):
                cols, base = ("all", v.value.id)
            elif isinstance(v, ast.Subscript) and isinstance(v.slice, ast.List):
                cols, base = [e.value for e in v.slice.elts if isinstance(e, ast.Constant)], ast.unparse(v.value)
            elif call and fname == "drop":
                dropped = {c.value for c in ast.walk(call) if isinstance(c, ast.Constant) and isinstance(c.value, str)}
                cols, base = (("drop", dropped), ast.unparse(call.func.value))
            if cols is not None:
                self.__dict__.setdefault("feature_sets", {})[targets[0]] = (cols, n, base)
                if self.target:
                    self._report_target(n, targets[0], cols, base)

    def _report_target(self, node, name, cols, base):
        tgt, tbase = self.target
        if base != tbase:
            return
        inside = cols == "all" or (isinstance(cols, list) and tgt in cols) or (isinstance(cols, tuple) and cols[0] == "drop" and tgt not in cols[1])
        if inside:
            self.add(node, "target_leakage", f"The feature table '{name}' still contains the target column '{tgt}'.",
                     "Drop the target before fitting.")

    def visit_Subscript(self, n):
        self.generic_visit(n)
        if names_in(n.slice) & self.fold_index:
            for a in names_in(n.value):
                if a in self.tainted:
                    self._report_taint(self.tainted[a], n.lineno, "the folds are used")

    def _report_taint(self, hit, line2, where):
        check, line, what = hit
        node = ast.Pass(lineno=line, col_offset=0)
        why = ("copies of the same row can land in both train and test" if check.startswith("over")
               else "its parameters were estimated from rows that later become test data")
        self.add(node, check, f"{what} ran on the full data at line {line}; {where} at line {line2}, so {why}.",
                 "Split first, then fit on the training part (or put the step in a Pipeline).",
                 "high" if check.startswith("over") or re.search("Select|RFE", what) else "medium")

    def visit_Call(self, n):
        self.generic_visit(n)
        f = ast.unparse(n.func)
        tail = f.split(".")[-1]
        args = [names_in(a) for a in n.args]
        if re.search(r"parse_dates|to_datetime|sort_values\([^)]*(date|time)", ast.unparse(n)):
            self.dated = True
        if tail in SPLITS or tail in {"cross_val_score", "cross_validate", "cross_val_predict"} or \
                (tail == "split" and args and re.search("fold|cv|split", f, re.I)):
            self.split_seen = True
            for a in set().union(*args, set()):
                hit = next((self.tainted[x] for x in self.ancestors({a}) if x in self.tainted), None) if a not in self.tainted else self.tainted[a]
                if hit:
                    self._report_taint(hit, n.lineno, "the split comes")
            shuffled = not any(k.arg == "shuffle" and isinstance(k.value, ast.Constant) and k.value.value is False for k in n.keywords)
            if tail in SPLITS and self.dated and shuffled:
                self.add(n, "temporal_leakage", "Dated records are split at random, so the model trains on records later than some test records.",
                         "Split by time (e.g. TimeSeriesSplit or a cutoff date).")
        if isinstance(n.func, ast.Attribute) and tail in {"fit", "fit_transform", "partial_fit"}:
            var, k = ast.unparse(n.func.value), self._estimator(n.func)
            used = set().union(*args, set())
            self.fitted_on[var] = (used, n.lineno)
            if args and self.is_test(args[0]):
                if PREP.search(k) or tail == "fit_transform":
                    self.add(n, "transformer_fitted_on_test", f"{k or var} is fitted on test data, so test rows are scaled by their own statistics.",
                             "Call transform() on the test set with the transformer fitted on training data.", "medium")
                elif re.search("Search", k) or re.search("search|grid", var, re.I):
                    self.add(n, "test_set_selection", "The hyperparameter search is fitted on test data.", "Search on training data with cross-validation.")
                elif not re.search("Encoder|Binarizer", k):
                    self.add(n, "train_on_test", f"{k or var} is trained on test data.", "Train on the training split only.")
        if tail == "score" and isinstance(n.func, ast.Attribute) and args:
            fit = self.fitted_on.get(ast.unparse(n.func.value))
            if fit and args[0] and args[0] <= fit[0] and not self.is_test(args[0]) and not re.search("train|tr", " ".join(args[0]), re.I) and not self.split_seen:
                self.add(n, "evaluated_on_training_data", "The model is scored on the same variable it was fitted on, and nothing was held out before this line.",
                         "Hold out a test set.")
        if tail in {"max", "argmax", "sorted", "min"} and self.loops == 0 and n.args:
            src = names_in(n.args[0])
            if any(s in getattr(self, "score_lists", {}) for s in src):
                self.add(n, "test_set_selection", "The reported setting is the best of several test-set scores.",
                         "Select on a validation split; touch the test set once.")
        if tail == "append" and self.loops and n.args and isinstance(n.func, ast.Attribute):
            inner = [c for c in ast.walk(n.args[0]) if isinstance(c, ast.Call)]
            if any(self._is_test_score(c) for c in inner) or names_in(n.args[0]) & set(self.scores):
                self.__dict__.setdefault("score_lists", {})[ast.unparse(n.func.value)] = n.lineno


def scan_code(file: str, text: str) -> list[Finding]:
    try:
        tree = ast.parse(text)
    except SyntaxError:     # exported notebooks keep their %magics and !commands
        text = "\n".join("" if re.match(r"\s*[%!]", l) else l for l in text.splitlines())
        tree = ast.parse(text)
    s = _Scan(file, text)
    for n in tree.body:
        s.visit(n)
    return s.found


# -- released data -----------------------------------------------------------------
def row_hashes(a) -> list[bytes]:
    a = np.ascontiguousarray(a)
    return [hashlib.blake2b(r.tobytes(), digest_size=12).digest() for r in a.reshape(len(a), -1)]


def check_data(train, test, y_train=None, y_test=None, *, groups=None, dates=None, source=None) -> list[Finding]:
    out = []
    F = lambda **k: out.append(Finding(source=source, reviewer="methodology", basis="mechanical", certainty="confirmed", **k))
    tr, te = row_hashes(train), row_hashes(test)
    where = {}
    for i, h in enumerate(tr):
        where.setdefault(h, []).append(i)
    dup = [i for i, h in enumerate(te) if h in where]
    if dup:
        ev = dict(test_rows_in_train=len(dup), test_rows=len(te))
        if y_train is not None:
            ev["with_conflicting_label"] = sum(all(y_train[j] != y_test[i] for j in where[te[i]]) for i in dup)
        F(check="duplicate_rows_across_split", severity="high" if len(dup) > 0.01 * len(te) else "low",
          message=f"{len(dup)} of {len(te)} test rows also appear, byte for byte, in the training set.",
          action="Remove them and re-score.", evidence=ev)
    inner = len(tr) - len(where)
    if inner:
        F(check="duplicate_rows_within_train", severity="low", message=f"{inner} training rows repeat an earlier training row.",
          action="Check that the repeats are real observations.", evidence=dict(repeats=inner, rows=len(tr)))
    if groups:
        both = set(groups[0]) & set(groups[1])
        if both:
            F(check="group_overlap", severity="high", message=f"{len(both)} groups (e.g. subjects) have rows in both train and test.",
              action="Split by group.", evidence=dict(shared=len(both)))
    if dates and max(dates[0]) > min(dates[1]):
        late = sum(d > min(dates[1]) for d in dates[0])
        F(check="temporal_overlap", severity="high", message=f"{late} training records are dated after the earliest test record.",
          action="Split by time.", evidence=dict(late_training_rows=late))
    if y_train is not None and np.asarray(train).ndim == 2 and np.issubdtype(np.asarray(train).dtype, np.number):
        X, y = np.asarray(train, float), np.asarray(y_train)
        for j in range(X.shape[1]):
            u = np.unique(X[:, j])
            if 1 < len(u) <= max(2, len(np.unique(y))) and all(len(np.unique(y[X[:, j] == v])) == 1 for v in u):
                F(check="feature_equals_target", severity="high", message=f"Column {j} determines the label exactly.",
                  action="Check whether the column is recorded after the outcome.", evidence=dict(column=j))
    return out
