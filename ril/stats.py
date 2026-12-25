"""Statistical review engine.

Each check says what it is: `basis="mechanical"` means a calculation on numbers in
the artifact decides it; `basis="heuristic"` means a pattern suggests a question.
"""
from __future__ import annotations

import math
import re

import numpy as np
from scipy import stats as st

from .model import Finding
from .runner import rounding_tolerance

Z95 = 1.959963984540054


# -- calculations --------------------------------------------------------------
def wilson(k: float, n: int, z=Z95):
    p = k / n
    d = 1 + z * z / n
    mid, half = (p + z * z / (2 * n)) / d, z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return max(0.0, mid - half), min(1.0, mid + half)


def two_proportion_p(p1, n1, p2, n2):
    """Two-sided p for a difference in accuracy, treating the test sets as independent.

    When both models used the same test set this is conservative if their errors are
    positively correlated, which they usually are; a paired (McNemar) test needs
    per-example predictions, which reports rarely publish.
    """
    pool = (p1 * n1 + p2 * n2) / (n1 + n2)
    se = math.sqrt(pool * (1 - pool) * (1 / n1 + 1 / n2))
    return 1.0 if se == 0 else 2 * st.norm.sf(abs(p1 - p2) / se)


def mcnemar_p(only_a: int, only_b: int):
    n = only_a + only_b
    return 1.0 if n == 0 else st.binomtest(only_a, n, 0.5).pvalue


def holm(ps):
    """Holm step-down adjusted p-values."""
    order, m, out, run = np.argsort(ps), len(ps), [0.0] * len(ps), 0.0
    for rank, i in enumerate(order):
        run = max(run, min(1.0, (m - rank) * ps[i]))
        out[i] = run
    return out


def expected_max_noise(p, n, k):
    """How far the best of k equally good models lands above their true accuracy, on
    average, from test-set sampling alone (independent errors: an upper bound)."""
    x = np.linspace(-8, 8, 4001)
    pdf = k * st.norm.pdf(x) * st.norm.cdf(x) ** (k - 1)
    return float(np.trapezoid(x * pdf, x) * math.sqrt(p * (1 - p) / n))


def seeds_needed(sd, diff, power=0.8, alpha=0.05):
    """Runs per arm for a two-sample t-test to see `diff` given seed noise `sd`."""
    for n in range(2, 2000):
        ncp, df = abs(diff) / (sd * math.sqrt(2 / n)), 2 * n - 2
        c = st.t.ppf(1 - alpha / 2, df)
        if st.nct.sf(c, df, ncp) + st.nct.cdf(-c, df, ncp) >= power:
            return n
    return None


def count_matches_percent(percent: str, count: int, n: int):
    """Can `count` out of `n` round to the printed percentage?"""
    actual = 100 * count / n
    return abs(actual - float(percent.rstrip("% "))) <= rounding_tolerance(percent) + 1e-9, actual


def possible_percent(percent: str, n: int):
    """GRIM-style: does any whole number of cases out of n give this percentage?"""
    p, tol = float(percent.rstrip("% ")), rounding_tolerance(percent)
    return any(abs(100 * k / n - p) <= tol + 1e-9 for k in {math.floor(p * n / 100), math.ceil(p * n / 100)})


# -- checks on extracted claims --------------------------------------------------
def review_claims(ing, test_sizes: dict | None = None) -> list[Finding]:
    """`test_sizes` maps a table column (or '*') to its number of test cases, when the
    ingestion or the auditor established it. Checks needing it are skipped without it."""
    out, sizes = [], test_sizes or {}
    F = lambda c, **k: out.append(Finding(source=c.source, claim_id=c.id, reviewer="statistical", **k))
    for c in ing.claims:
        a, t = c.attrs, c.text
        if "printed_output" in a["types"]:
            m = re.search(r"error\s+([\d.]+)%.*?miss\w*:?\s*(\d+)", t, re.I)
            n = next((v for k, v in sizes.items() if k != "*" and re.search(rf"\b{k}\b", t)), None)
            if m and n:
                ok, actual = count_matches_percent(m.group(1), int(m.group(2)), n)
                if not ok:
                    F(c, check="percent_count_mismatch", certainty="confirmed", basis="mechanical", severity="low",
                      message=f"{m.group(2)} of {n} is {actual:.2f}%, not the printed {m.group(1)}%.",
                      action="State which of the two numbers is authoritative.",
                      evidence=dict(count=int(m.group(2)), n=n, percent=round(actual, 4)))
        if a["relative"] == "unstated" and re.search(
                r"\b(?:improv|increas|decreas|reduc|gain|boost|rais|lower|outperform|beat|better|predict)\w*\b[^.]{0,60}?\bby\s+(?:about |over |up to )?[\d.]+\s*%", t, re.I):
            F(c, check="absolute_or_relative", severity="low", message="A percentage difference is stated without saying "
              "whether it is relative or in percentage points.", action="Say which, and give both raw numbers.")
        if re.search(r"\b\w+\s+[\d.]+ (?:more|less) likely\b", t):
            F(c, check="ratio_wording", severity="low", basis="heuristic",
              message="'N more likely' can be read as a ratio of N or of N+1.", action="Write 'N times as likely'.")
        if re.search(r"\btimes as likely|\bmore likely|\btwice as likely", t) and _is_regression_ratio(ing, c):
            F(c, check="hazard_or_odds_as_risk", severity="medium",
              message="A ratio from a regression model is worded as a direct ratio of probabilities.",
              action="Name the quantity (hazard ratio, adjusted risk ratio) and what it is conditional on.")
        if a["causal"] and "causal" in a["types"] and not a["hedged"]:
            F(c, check="unsupported_causal_wording", severity="medium",
              message="Causal wording. No intervention or ablation is linked to this sentence.",
              action="Run the ablation, or describe the relation as an association.")
        if re.search(r"overpredict|underpredict|bias", t, re.I) and "metric" in a["types"]:
            F(c, check="metric_meaning", severity="medium",
              message="The sentence interprets a number as over- or under-prediction. Check that the statistic measures "
                      "calibration, not score level or error rate.", action="Compare predicted with observed rates per score band.")
    out += _missing_uncertainty(ing)
    out += _leaderboards(ing, sizes)
    out += _near_miss_numbers(ing)
    return out


def _is_regression_ratio(ing, c):
    cells = ing.scripts.get(c.source.file, {}).get("cells", [])
    near = " ".join(src for k, src, _ in cells if abs(k - c.source.line) <= 2)
    return bool(re.search(r"exp\(|coxph|glm\(|Logit|logit", near))


def _missing_uncertainty(ing):
    """One finding per document: repeating it per claim would bury the others."""
    out = []
    for doc in ing.documents:
        cs = [c for c in ing.claims if c.source.file == doc and "metric" in c.attrs["types"]]
        bare = [c for c in cs if not c.attrs["uncertainty"]]
        if len(bare) >= 2:
            out.append(Finding("missing_uncertainty", f"{len(bare)} of {len(cs)} metric claims in this document carry no interval, "
                               "standard deviation or run count.", basis="mechanical", certainty="confirmed",
                               severity="medium", source=bare[0].source, reviewer="statistical",
                               action="Report the spread over repeated runs, or an interval from the test-set size.",
                               evidence=dict(bare=len(bare), total=len(cs))))
    return out


def _leaderboards(ing, sizes):
    out, tables = [], {}
    for c in ing.claims:
        if "table_cell" in c.attrs["types"]:
            tables.setdefault((c.source.file, c.attrs["column"]), []).append(c)
    for (doc, col), cs in tables.items():
        n = sizes.get(col, sizes.get("*"))
        cs = [c for c in cs if f"row:{c.attrs['row']}" not in sizes]   # rows scored on other cases
        vals = [float(c.attrs["numbers"][0].rstrip("% ")) for c in cs]
        vals = [v / 100 if v > 1 else v for v in vals]
        if len(cs) < 3 or not n:
            continue
        ps, pairs = [], []
        for i in range(len(cs)):
            for j in range(i + 1, len(cs)):
                pairs.append((i, j)); ps.append(two_proportion_p(vals[i], n, vals[j], n))
        adj = holm(ps)
        tied = int(sum(p >= 0.05 for p in adj))
        best = int(np.argmax(vals))
        rival = sum(1 for (i, j), p in zip(pairs, adj) if best in (i, j) and p >= 0.05)
        out.append(Finding("leaderboard_resolution", f"{tied} of {len(ps)} pairs in '{col}' cannot be told apart on {n} test cases "
                           f"(two-proportion test, Holm-adjusted). {rival} entries are statistically tied with the top one, "
                           f"{cs[best].attrs['row']}.", basis="mechanical", certainty="confirmed", severity="medium",
                           source=cs[0].source, reviewer="statistical",
                           action="Do not rank tied entries. Publish per-example predictions so a paired test is possible.",
                           evidence=dict(n=n, entries=len(cs), pairs=len(ps), tied=tied, tied_with_best=rival)))
        out.append(Finding("test_set_reuse", f"{len(cs)} submissions were scored on the same {n} test cases. If they were equally "
                           f"good, the best would still land up to {100 * expected_max_noise(max(vals), n, len(cs)):.2f} points above its true accuracy.",
                           basis="mechanical", certainty="suspected", severity="low", source=cs[0].source, reviewer="statistical",
                           action="Confirm the leading entries on a fresh test set.",
                           evidence=dict(entries=len(cs), noise=expected_max_noise(max(vals), n, len(cs)))))
    return out


def _near_miss_numbers(ing):
    """A large number in prose that is absent from every saved output, while one output
    number differs from it by a single digit: probably a typing slip, or a stale value."""
    out = []
    for doc in ing.documents:
        cells = ing.scripts.get(doc, {}).get("cells")
        if not cells:
            continue
        seen = {x.replace(",", "") for _, _, o in cells for x in re.findall(r"(?<![\d.])\d[\d,]{3,}(?![\d.])", o)}
        for c in ing.claims:
            if c.source.file != doc:
                continue
            for x in re.findall(r"(?<![\d.])\d{1,3}(?:,\d{3})+|(?<![\d.])\d{4,}(?![\d.])", c.text):
                v = x.replace(",", "")
                close = [s for s in seen if len(s) == len(v) and sum(a != b for a, b in zip(s, v)) == 1]
                if v not in seen and close:
                    out.append(Finding("number_not_in_outputs", f"The text says {x}; no saved output contains it, but one "
                                       f"contains {close[0]}, which differs by one digit.", basis="mechanical", certainty="confirmed",
                                       severity="low", source=c.source, claim_id=c.id, reviewer="statistical",
                                       action="Correct the text or explain the difference.",
                                       evidence=dict(text=int(v), output=int(close[0]))))
    return out


# -- checks on a table of per-run results -------------------------------------------
def review_results(rows: list[dict], *, method="method", metric="accuracy", seed="seed", dataset=None,
                   baseline=None, source=None) -> list[Finding]:
    """`rows`: one dict per run. Checks the comparison the table is used to support."""
    out = []
    F = lambda **k: out.append(Finding(source=source, reviewer="statistical", basis="mechanical", certainty="confirmed", **k))
    groups = {}
    for r in rows:
        groups.setdefault(r[method], []).append(r)
    counts = {m: len(g) for m, g in groups.items()}
    if min(counts.values()) < 3:
        F(check="too_few_runs", severity="high", message=f"Fewer than 3 runs for some methods: {counts}. Seed noise cannot be estimated.",
          action="Run at least 5 seeds per method.", evidence=dict(counts=counts))
    if len(set(counts.values())) > 1:
        F(check="unequal_runs", severity="medium", message=f"Methods have different numbers of runs: {counts}.",
          action="Give every method the same runs, or explain the missing ones.", evidence=dict(counts=counts))
    if dataset:
        cover = {m: frozenset(r[dataset] for r in g) for m, g in groups.items()}
        if len(set(cover.values())) > 1:
            F(check="unequal_datasets", severity="high", message="Methods are averaged over different datasets, so their means are not comparable.",
              action="Average over the shared datasets only.", evidence={m: sorted(v) for m, v in cover.items()})
        elif baseline in groups:
            for m in groups:
                if m == baseline:
                    continue
                d = {ds: _mean(groups[m], metric, dataset, ds) - _mean(groups[baseline], metric, dataset, ds) for ds in cover[m]}
                if len(d) >= 3 and np.mean(list(d.values())) > 0 and sum(v > 0 for v in d.values()) <= len(d) / 2:
                    F(check="misleading_aggregate", severity="high", message=f"{m} beats {baseline} on average but on only "
                      f"{sum(v > 0 for v in d.values())} of {len(d)} datasets; the mean is carried by the rest.",
                      action="Report per-dataset results and a rank-based test.", evidence={k: round(v, 5) for k, v in d.items()})
    if baseline in groups:
        ps, names = [], []
        for m, g in groups.items():
            if m == baseline or min(len(g), counts[baseline]) < 2:
                continue
            a, b = [float(r[metric]) for r in g], [float(r[metric]) for r in groups[baseline]]
            if np.ptp(a) == 0 and np.ptp(b) == 0:
                continue
            strata = sorted({r[dataset] for r in g} & {r[dataset] for r in groups[baseline]}) if dataset else [None]
            pick = lambda rs, ds: [float(r[metric]) for r in rs if ds is None or r[dataset] == ds]
            if len(strata) > 1 and all(len(pick(x, ds)) > 1 for x in (g, groups[baseline]) for ds in strata):
                # compare within each dataset, then average: spread between datasets is not seed noise
                d = np.mean([np.mean(pick(g, ds)) - np.mean(pick(groups[baseline], ds)) for ds in strata])
                se = math.sqrt(sum(np.var(pick(x, ds), ddof=1) / len(pick(x, ds)) for x in (g, groups[baseline]) for ds in strata)) / len(strata)
                p = float(2 * st.t.sf(abs(d) / se, len(a) + len(b) - 2 * len(strata))) if se else 0.0
            else:
                d, p = np.mean(a) - np.mean(b), st.ttest_ind(a, b, equal_var=False).pvalue
            ps.append(float(p)); names.append((m, float(d)))
        for (m, d), p, q in zip(names, ps, holm(ps) if ps else []):
            if d > 0 and q >= 0.05:
                F(check="difference_within_noise", severity="high" if p >= 0.05 else "medium",
                  message=f"{m} is {d:+.4f} against {baseline}, but p={p:.3g}" + (f" (Holm over {len(ps)} comparisons: {q:.3g})" if len(ps) > 1 else "") + ".",
                  action="Do not claim an improvement; add runs or report it as unresolved.", evidence=dict(diff=d, p=p, holm=q, comparisons=len(ps)))
    return out


def _mean(rows, metric, dataset, ds):
    return float(np.mean([float(r[metric]) for r in rows if r[dataset] == ds]))


def majority_check(accuracy: float, class_counts: list[int], source=None) -> list[Finding]:
    base = max(class_counts) / sum(class_counts)
    if accuracy <= base + 0.01:
        return [Finding("accuracy_vs_majority", f"Accuracy {accuracy:.3f} is no better than always answering the commonest class ({base:.3f}).",
                        certainty="confirmed", basis="mechanical", severity="high", source=source, reviewer="statistical",
                        action="Report balanced accuracy, or precision and recall per class.", evidence=dict(accuracy=accuracy, majority=base))]
    return []
