"""LAB FILE. Independent re-implementation in pandas/statsmodels, written from the
notebook's prose and formulas. Prints aggregates only; names are never read."""
import json
import warnings

import numpy as np
import pandas as pd
import statsmodels.api as sm
from statsmodels.duration.hazard_regression import PHReg   # kept only to document why it is not used

warnings.filterwarnings("ignore")
out = lambda **k: print("RIL " + json.dumps({a: (float(b) if isinstance(b, (int, float, np.number)) else b) for a, b in k.items()}))
PII = {"name", "first", "last", "dob", "c_case_number", "r_case_number", "vr_case_number"}
load = lambda f: pd.read_csv(f, usecols=lambda c: c not in PII, keep_default_na=False, na_values=[""])
B, W = "African-American", "Caucasian"


def filtered(d, score):
    return d[d.days_b_screening_arrest.between(-30, 30) & (d.is_recid != -1) & (d.c_charge_degree != "O") & (d[score] != "N/A")]


def ratio(d, score):
    """The notebook's formula: odds ratio -> risk ratio at the reference group's baseline."""
    y = (d[score] != "Low").astype(int)
    X = pd.DataFrame({"const": 1.0, "female": d.sex == "Female", "old": d.age_cat == "Greater than 45", "young": d.age_cat == "Less than 25",
                      **{r: d.race == r for r in sorted(d.race.unique()) if r != W},
                      "priors": d.priors_count, "misd": d.c_charge_degree == "M", "recid": d.two_year_recid}).astype(float)
    b = sm.GLM(y, X, family=sm.families.Binomial()).fit().params
    c = np.exp(b.const) / (1 + np.exp(b.const))
    return {k: np.exp(b[k]) / (1 - c + c * np.exp(b[k])) for k in (B, "female", "young")}


def rates(d, score="score_text"):
    hi, y = d[score] != "Low", d.two_year_recid == 1
    return dict(n=len(d), prevalence=100 * y.mean(), fpr=100 * hi[~y].mean(), fnr=100 * (~hi)[y].mean(),
                ppv=100 * y[hi].mean(), npv=100 * (~y)[~hi].mean(), accuracy=100 * (hi == y).mean())


two = load("compas-scores-two-years.csv")
df, r = filtered(two, "score_text"), None
r = ratio(df, "score_text")
out(rows=len(two), rows_filtered=len(df), rr_black=r[B], rr_female=r["female"], rr_young=r["young"])
v = filtered(load("compas-scores-two-years-violent.csv"), "v_score_text")
r = ratio(v, "v_score_text")
out(vrows_filtered=len(v), rrv_black=r[B], rrv_young=r["young"])

for tag, d in (("all", two), ("black", two[two.race == B]), ("white", two[two.race == W])):
    out(**{f"{k}_{tag}": x for k, x in rates(d).items()})

# Validity check: two-year window. Data were collected through 2016-04-01, so nobody
# screened after 2014-04-01 can have been observed for two years.
date = pd.to_datetime(two.compas_screening_date)
late = date > "2014-04-01"
out(late_total=int(late.sum()), late_recid=int(two.two_year_recid[late].sum()), last_nonrecid=str(date[two.two_year_recid == 0].max().date()),
    last_recid=str(date[two.two_year_recid == 1].max().date()))
for tag, d in (("all", two[~late]), ("black", two[~late & (two.race == B)]), ("white", two[~late & (two.race == W)])):
    out(**{f"cut_{k}_{tag}": x for k, x in rates(d).items()})

# Uncertainty the notebook does not give: bootstrap intervals for the two headline ratios.
rng = np.random.default_rng(0)
for tag, d in (("", two), ("cut_", two[~late])):
    y, hi, race = (d.two_year_recid == 1).values, (d.score_text != "Low").values, d.race.values
    pre = lambda r, m: rates(d[d.race == r])[m]
    out(**{tag + "fpr_ratio": pre(B, "fpr") / pre(W, "fpr"), tag + "fnr_ratio": pre(W, "fnr") / pre(B, "fnr")})
    fp, fn = [], []
    for _ in range(4000):
        i = rng.integers(0, len(d), len(d))
        yy, hh, b, w = y[i], hi[i], race[i] == B, race[i] == W
        fp.append(hh[b & ~yy].mean() / hh[w & ~yy].mean())
        fn.append((~hh[w & yy]).mean() / (~hh[b & yy]).mean())
    q = lambda a: [float(x) for x in np.percentile(a, [2.5, 97.5])]
    print("RIL " + json.dumps({tag + "fpr_ratio_ci": q(fp), tag + "fnr_ratio_ci": q(fn)}))

# Is the violent score over-predicting for black defendants? Compare observed rates inside each score band.
for band in ("Low", "Medium", "High"):
    g = v[v.v_score_text == band]
    out(**{f"vobs_{band}_black": 100 * g[g.race == B].two_year_recid.mean(), f"vobs_{band}_white": 100 * g[g.race == W].two_year_recid.mean(),
           f"vn_{band}_black": int((g.race == B).sum()), f"vn_{band}_white": int((g.race == W).sum())})

# Cox models with counting-process intervals, Efron ties (R coxph's default), written out here.
# The first attempt used statsmodels' PHReg and gave 3.482 against the notebook's 3.489. This
# direct implementation gives 3.48927, matching R to every printed digit, so the discrepancy
# belonged to our tool, not to the notebook. Both numbers are printed.
def efron(d, X):
    s, e, ev, X, b = d.start.values, d.end.values, d.event.values == 1, X.values, np.zeros(X.shape[1])
    for _ in range(12):
        g, H, w = np.zeros(len(b)), np.zeros((len(b), len(b))), np.exp(X @ b)
        for t in np.unique(e[ev]):
            R, D = (s < t) & (e >= t), ev & (e == t)
            s0, s1, s2 = w[R].sum(), w[R] @ X[R], (X[R].T * w[R]) @ X[R]
            d0, d1, d2 = w[D].sum(), w[D] @ X[D], (X[D].T * w[D]) @ X[D]
            g += X[D].sum(0)
            for f in np.arange(D.sum()) / D.sum():
                a0, a1, a2 = s0 - f * d0, s1 - f * d1, s2 - f * d2
                g -= a1 / a0
                H += a2 / a0 - np.outer(a1, a1) / a0**2
        b = b + np.linalg.solve(H, g)
    return b


def cox(f, race=None, cont=False):
    d = load(f)
    raw = d[d.score_text != "N/A"]
    bad = int((raw.end <= raw.start).sum())
    d = raw[raw.end > raw.start]
    n_all = len(d)
    if race:
        d = d[d.race == race]
    X = d[["decile_score"]].astype(float) if cont else pd.DataFrame({"High": d.score_text == "High", "Medium": d.score_text == "Medium"}).astype(float)
    b = efron(d, X)
    return dict(zip(X.columns, np.exp(b))), n_all, bad, len(raw), b, d, X


def concordance(d, lp):
    """Harrell's C for (start, stop] data: at each event, compare with everyone at risk."""
    s, e, ev, lp = d.start.values, d.end.values, d.event.values == 1, np.asarray(lp)
    num = den = 0.0
    for i in np.flatnonzero(ev):
        risk = (s < e[i]) & (e >= e[i]) & ~((e == e[i]) & ev)
        den += risk.sum()
        num += (lp[risk] < lp[i]).sum() + 0.5 * (lp[risk] == lp[i]).sum()
    return 100 * num / den


hr, n, bad, raw, m, d, X = cox("cox-parsed.csv")
out(cox_rows=n, cox_rows_removed=bad, cox_rows_raw=raw, hr_high=hr["High"], hr_medium=hr["Medium"], c_index=concordance(d, X.values @ m))
sm_fit = PHReg(d.end.astype(float), X, status=d.event, entry=d.start.astype(float), ties="efron").fit()
out(hr_high_statsmodels=np.exp(sm_fit.params[0]))
_, _, _, _, m, d, X = cox("cox-parsed.csv", cont=True)
out(c_index_decile=concordance(d, X.values @ m))
out(hr_high_white=cox("cox-parsed.csv", W)[0]["High"], hr_high_black=cox("cox-parsed.csv", B)[0]["High"])

# Race x score interaction, all races in one model, white and Low as reference.
d = load("cox-parsed.csv"); d = d[(d.score_text != "N/A") & (d.end > d.start)]
hi, md = (d.score_text == "High").astype(float), (d.score_text == "Medium").astype(float)
X = pd.DataFrame({"High": hi, "Medium": md})
for r in sorted(d.race.unique()):
    if r != W:
        i = (d.race == r).astype(float)
        X[r], X[r + ":High"], X[r + ":Medium"] = i, i * hi, i * md
X = X.loc[:, [c for c in X if (X[c][d.event == 1] != 0).any()]]     # cells with no event have no finite estimate
b = dict(zip(X.columns, efron(d, X)))
out(int_high_white=np.exp(b["High"]), int_high_black=np.exp(b["High"] + b[B + ":High"]))
_, _, _, _, m, dv, X = cox("cox-violent-parsed.csv")
out(c_index_violent=concordance(dv, X.values @ m))
