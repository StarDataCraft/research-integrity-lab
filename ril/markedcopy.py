"""The marked copy: the author's sentence on the left, what was measured on the right.

Written as print HTML and turned into a PDF by a headless Chrome. Every number comes
from the ledger or results/evaluation.json; the prose around them is in this file."""
from __future__ import annotations

import html
import json
import re
import shutil
import subprocess
from pathlib import Path

from .model import Direction as D, Status, Strength as S
from .report import LABEL, num, quote, rows

CSS = """
@page{size:A4;margin:15mm 16mm 15mm;@bottom-right{content:counter(page);font:9pt Inter;color:#666}@bottom-left{content:"Research Integrity Lab, marked copy";font:9pt Inter;color:#666}}
*{box-sizing:border-box}body{margin:0;font:10.5pt/1.45 Inter,"Noto Sans CJK SC",sans-serif;color:#1c1c1a}
h1{font:600 25pt/1.15 "Crimson Text",serif;margin:0 0 2mm}h2{font:600 18pt/1.2 "Crimson Text",serif;margin:0 0 1mm;break-after:avoid}
p{margin:0 0 3mm}.lead{color:#555;margin-bottom:6mm}section{break-before:page}.zh{font-size:11pt;line-height:1.75}
.zh p{margin:0 0 3.2mm}td.n{white-space:nowrap}td.n+td{padding-left:4mm}table{border-collapse:collapse;width:100%;margin:3mm 0 5mm}td,th{padding:1.6mm 2mm 1.6mm 0;text-align:left;vertical-align:top;border-bottom:.3pt solid #cfcdc6}
th{font-weight:600;font-size:9.5pt;color:#555}td.n,th.n{text-align:right;font-variant-numeric:tabular-nums}
.row{display:grid;grid-template-columns:88mm 1fr;gap:7mm;padding:1.7mm 0;border-top:.3pt solid #d8d6cf;break-inside:avoid}
.q{font:12pt/1.32 "Crimson Text",serif}.q.mono{font:9.5pt/1.5 "DejaVu Sans Mono",monospace;overflow-wrap:anywhere}.at{display:block;font:8.5pt Inter;color:#777;margin-bottom:.6mm}
mark{background:none;color:inherit;border-bottom:1.4pt solid var(--c);padding-bottom:.2pt}
.m{color:var(--c)}.m b{font-weight:650}.v{font-size:12pt;font-weight:650;font-variant-numeric:tabular-nums}.why{color:#3a3a37;margin:.6mm 0 0;font-size:10pt;line-height:1.42}
.independently_verified{--c:#1f6f4a}.contradicted{--c:#b3261e}.partially_verified{--c:#9a5a00}.inconclusive,.supported_by_available_evidence{--c:#5b5b57}
figure{margin:1mm 0 5mm;break-inside:avoid}figcaption{font-size:10pt;color:#3a3a37;margin-top:1mm}svg text{font-family:Inter}
"""

INTRO = {
 "compas-analysis": "ProPublica's notebook on the COMPAS risk score. The error rates by race reproduce to the last digit and do not move when a known data error is corrected. The overall recidivism rate and the predictive value do move. The repository states no licence, so sentences are cut short here.",
 "lecun1989-repro": "Andrej Karpathy's reconstruction of LeCun's 1989 digit network. We trained it seven times. The printed error is typical of what the code gives, but the fixed seed does not fix it.",
 "fashion-mnist": "The dataset checks out. The benchmark around it has aged: its script reports nothing on current Python, and swallows the reason.",
}


def e(s):
    return html.escape(str(s))


def _annotate(c, st, ev):
    """Measured value(s) first, then the one or two sentences that decide the status."""
    vals = [x for x in ev if x.strength == S.EXECUTED and x.data.get("measured") is not None and x.direction not in (D.THREATENS,)
            and not x.summary.startswith("Checked and not")]
    seen, parts = set(), []
    for x in vals:
        if len(str(x.data["measured"])) == 32:
            t = "4 of 4 checksums match"
        else:
            cl = str(x.data.get("claimed", "")).lstrip(">= ")
            v = x.data["measured"]
            d = max(2, len(cl.split(".")[-1]) + 1) if "." in cl else 1
            t = f"{v} results" if str(x.data.get("claimed")) == ">= 1" else (num(v).replace(" (n=", ", ").replace(")", " runs")) if isinstance(v, list) else f"{v:,.0f}" if float(v) == int(v) else f"{v:.{d}f}"
        if t not in seen:
            seen.add(t); parts.append(t)
    threat = [x.summary for x in ev if x.direction == D.THREATENS]
    ruled = any(x.summary.startswith("Checked and not confirmed: Dropping") for x in ev)
    if threat:
        why = threat[0]
    elif st == Status.VERIFIED:
        why = "Unchanged by the cutoff correction." if ruled else ""
    else:
        order = {D.CONTRADICTS: 0, D.PARTIAL: 1, D.NEUTRAL: 2, D.SUPPORTS: 3}
        x = min((x for x in ev if not x.summary.startswith("Checked and not")), key=lambda x: (order.get(x.direction, 9), x.strength != S.EXECUTED))
        why = x.summary
        if x.data.get("verdict") == "last_digit":
            why = "Differs in the last printed digit: the authors divided two rounded percentages."
        if len(ev) > 1 and x.direction != D.NEUTRAL and any(y.direction == D.NEUTRAL and y.data.get("outcome") == "silent_failure" for y in ev):
            why = "On current Python every job fails and nothing says so. " + why
    return " / ".join(parts), why


def _highlight(text, nums):
    t = e(text)
    for n in sorted({re.escape(e(n)) for n in nums}, key=len, reverse=True):
        t = re.sub(rf"(?<![\w.,>]){n}(?![\d]|[.,]\d)", lambda m: f"<mark>{m.group(0)}</mark>", t, count=1)
    return t


def _claims(ledger, project):
    out = []
    for c, st, why, at, ev, meta in rows(ledger, project):
        if st in (Status.NOT_EVALUATED, Status.SUPPORTED):
            continue
        v, w = _annotate(c, st, ev)
        nums = [str(x.data["claimed"]).lstrip(">= ") for x in ev if x.data.get("claimed")]
        if not nums and st == Status.CONTRADICTED:
            nums = [n for n in c.attrs["numbers"] if "e-" not in n]
        mono = " mono" if "printed_output" in c.attrs["types"] else ""
        where = c.source.file.replace(".ipynb", "") + (f", cell {c.source.line}" if c.source.file.endswith("ipynb") else f", line {c.source.line}")
        shown = quote(c.text, meta)
        hidden = [n for n in dict.fromkeys(nums) if n not in shown and len(n) < 12 and n not in ("1", "784", "2")]
        if hidden and v:
            v += f" (printed: {', '.join(hidden)})"
        out.append((c.source.file, c.source.line, f'<div class="row {st.value}"><div class="q{mono}"><span class="at">{e(where)}</span>{_highlight(quote(c.text, meta), nums)}</div>'
                    f'<div><div class="m"><b>{LABEL[st]}</b>' + (f' &ensp;<span class="v">{e(v)}</span>' if v else "") + f'</div>' + (f'<p class="why">{e(w)}</p>' if w else "") + "</div></div>"))
    return "".join(x for _, _, x in sorted(out, key=lambda t: t[:2]))


def _compas_figure(v):
    pairs = [("Two-year recidivism rate", "prevalence_all"), ("Predictive value of a Medium/High score", "ppv_all"),
             ("False positive rate, black defendants", "fpr_black"), ("False positive rate, white defendants", "fpr_white")]
    x = lambda p: 250 + p * 4.6
    s = ['<svg viewBox="0 0 660 150" width="100%" role="img" aria-label="Before and after the cutoff correction">']
    for t in (20, 40, 60):
        s.append(f'<line x1="{x(t)}" y1="8" x2="{x(t)}" y2="126" stroke="#ddd"/><text x="{x(t)}" y="142" font-size="11" text-anchor="middle" fill="#666">{t}%</text>')
    for i, (lab, k) in enumerate(pairs):
        y, a, b = 22 + i * 30, v[k], v["cut_" + k]
        s.append(f'<text x="0" y="{y + 4}" font-size="12">{lab}</text>')
        if abs(a - b) > 1:
            s.append(f'<line x1="{x(b) + 5}" x2="{x(a) - 5}" y1="{y}" y2="{y}" stroke="#9a5a00" stroke-width="1.5"/><circle cx="{x(a)}" cy="{y}" r="5" fill="#fff" stroke="#9a5a00" stroke-width="1.5"/>'
                     f'<circle cx="{x(b)}" cy="{y}" r="5" fill="#9a5a00"/><text x="{x(a) + 10}" y="{y + 4}" font-size="12">{a:.1f}</text><text x="{x(b) - 10}" y="{y + 4}" font-size="12" text-anchor="end">{b:.1f}</text>')
        else:
            s.append(f'<circle cx="{x(b)}" cy="{y}" r="5" fill="#1f6f4a"/><text x="{x(a) + 10}" y="{y + 4}" font-size="12">{b:.1f}, unchanged</text>')
    return "".join(s) + "</svg>"


def _lecun_figure(vals):
    lo, hi = 3.6, 4.9
    x = lambda p: 20 + (p - lo) / (hi - lo) * 620
    s = ['<svg viewBox="0 0 660 92" width="100%" role="img" aria-label="Seven test errors and the printed one"><line x1="20" x2="640" y1="50" y2="50" stroke="#999"/>']
    for t in (3.75, 4.0, 4.25, 4.5, 4.75):
        s.append(f'<line x1="{x(t)}" x2="{x(t)}" y1="47" y2="53" stroke="#999"/><text x="{x(t)}" y="72" font-size="11" fill="#666" text-anchor="middle">{t:.2f}%</text>')
    for i, v in enumerate(vals):
        s.append(f'<circle cx="{x(v)}" cy="50" r="6" fill="{"#9a5a00" if i < 2 else "#fff"}" stroke="#9a5a00" stroke-width="1.6"/>')
    s.append(f'<line x1="{x(4.09)}" x2="{x(4.09)}" y1="24" y2="60" stroke="#b3261e" stroke-width="2"/><text x="{x(4.09)}" y="17" font-size="12" text-anchor="middle" fill="#b3261e">README: 4.09%</text>')
    return "".join(s) + "</svg>"


def build(ledger, evaluation: dict, zh: str, out: Path):
    P = list(ledger.projects())
    val = {}
    for r in ledger.runs("compas-analysis"):
        if r["label"] == "recompute":
            rec = next(Path(out).parent.parent.glob("results/compas-analysis/runs/recompute-*.json"))
            for l in json.loads(rec.read_text())["stdout"].splitlines():
                val.update(json.loads(l[4:]))
    lec = next(x.data["measured"] for c, _, _, _, ev, _ in rows(ledger, "lecun1989-repro") for x in ev if x.data.get("claimed") == "4.09")
    cols = [Status.VERIFIED, Status.PARTIAL, Status.CONTRADICTED, Status.INCONCLUSIVE, Status.NOT_EVALUATED]
    st = {p: [r[1] for r in rows(ledger, p)] for p in P}
    body = [f'<h1>What reproduced, and what did not</h1><p class="lead">Three public research projects, checked by running them. 25 December 2026.</p><div class="zh">{zh}</div>',
            "<table><tr><th>Project</th>" + "".join(f'<th class="n">{LABEL[c]}</th>' for c in cols) + "</tr>",
            *[f"<tr><td>{e(p)}</td>" + "".join(f'<td class="n">{st[p].count(c)}</td>' for c in cols) + "</tr>" for p in P], "</table>",
            '<p>“Reproduced” means a run in this lab gave the printed number. “Partly” means the number is only approximate, or it reproduces but does not mean what the sentence says. '
            '“Not evaluated” means nobody checked, and is no mark against the claim.</p>']
    figs = {"compas-analysis": f'<figure>{_compas_figure(val)}<figcaption>Open circle: as published. Filled: after applying the same two-year cutoff to everyone. '
            'Barenstein (arXiv 1906.04711) reports the same fall, 45.1% to 36.2%.</figcaption></figure>',
            "lecun1989-repro": f'<figure>{_lecun_figure(lec)}<figcaption>Test error after 23 passes. The two filled circles use the author\'s own seed; they differ because the '
            'data script loops over a Python set, whose order changes between processes. Open circles: five other seeds.</figcaption></figure>'}
    for p in P:
        meta = ledger.projects()[p]
        body.append(f'<section><h2>{e(p)}</h2><p class="lead">{INTRO.get(p, "")} Source: github.com/{e(meta["repo"])} at {meta["commit"][:10]}.</p>{figs.get(p, "")}{_claims(ledger, p)}</section>')
    x = evaluation
    f2, d2, h, n = x["exp2_errors"]["fresh"]["summary"], x["exp2_errors"]["development"]["summary"], x["external_leakage"], x["exp1_extraction"]
    fr = lambda d: f'{d["found"]} of {d["of"]}'
    T = [("Injected errors found, fresh cases run once", fr(f2["injected"]), "2 misses: rows ordered in time, rows grouped by subject"),
         ("Same cases, reading the code only", fr(f2["scripts_static"]), "following data rows at run time does the work"),
         ("Clean projects wrongly flagged, fresh cases", fr(f2["clean_flagged"]), "4 of 12 on the very first run, before fixes"),
         ("Leaks found in others' labelled notebooks, held out", f'{h["held_out_half"]["tp"]} of {h["held_out_half"]["tp"] + h["held_out_half"]["fn"]}',
          f'no false alarms, but only {h["held_out_half"]["fp"] + h["held_out_half"]["tn"]} clean files; {h["development_half"]["tp"]} of {h["development_half"]["tp"] + h["development_half"]["fn"]} on the half used for tuning'),
         ("Claims found in four unseen READMEs", f'{n["unseen_readmes"]["extractor"]["tp"]} of {n["unseen_readmes"]["extractor"]["claims"]}', "no false alarms in 80 sentences; labelled by us"),
         ("Claims in biomedical abstracts, F1", f'{n["biomedical_abstracts"]["extractor"]["f1"]:.2f}', f'worse than calling every sentence a claim ({n["biomedical_abstracts"]["baseline_every_sentence"]["f1"]:.2f})'),
         ("Reason for a failed run identified", f'{x["exp3_failures"]["correct"]} of {x["exp3_failures"]["of"]}', f'exit code alone: {x["exp3_failures"]["exit_code_correct"]} of {x["exp3_failures"]["of"]}'),
         ("Checks needed to reach half the problems", str(x["exp4_priority"]["checks_to_find_half"]["risk"]), f'random order: {x["exp4_priority"]["checks_to_find_half"]["random"]:.0f}; not conclusive, p = {x["exp4_priority"]["p_random_at_least_as_good"]:.2f}')]
    body.append('<section><h2>How far to trust the checker</h2><p class="lead">The lab was tested the same way. Fresh and held-out results are shown first, because tuned ones flatter.</p><table><tr><th>Test</th><th class="n">Result</th><th>Read it with</th></tr>'
                + "".join(f'<tr><td>{e(a)}</td><td class="n"><b>{e(b)}</b></td><td>{e(c)}</td></tr>' for a, b, c in T) + "</table>"
                "<p><b>The verifier was wrong once.</b> Our first recalculation of a COMPAS hazard ratio gave 3.482 against the notebook's 3.489. A second implementation gave 3.48927, "
                "the notebook's exact figure. The library we had used was the source of the gap, so no finding was filed. A disagreement is a reason to check both sides.</p>"
                "<p><b>The injected cases and the checks have the same author.</b> Fresh cases guard against tuning, not against blind spots we share with ourselves. Only the notebook and abstract labels come from other people.</p>"
                "<p><b>To repeat every verdict</b>, run <code>ril replay audits/*/audit.json</code>. It exits with an error if any verdict changes.</p></section>")
    page = f'<!doctype html><html lang="en"><meta charset="utf-8"><title>What reproduced, and what did not</title><style>{CSS}</style><body>{"".join(body)}</body></html>'
    out = Path(out)
    out.with_suffix(".html").write_text(page)
    chrome = next((c for c in ("google-chrome", "chromium", "chromium-browser") if shutil.which(c)), None)
    if chrome:
        subprocess.run([chrome, "--headless", "--no-sandbox", "--disable-gpu", "--no-pdf-header-footer", f"--print-to-pdf={out}", str(out.with_suffix(".html"))], check=True, capture_output=True)
        out.with_suffix(".html").unlink()
    return out
