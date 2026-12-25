"""Ways to express a result. None of them is a dashboard.

* claims.lock.json   the claims, their measurements and statuses; `ril replay` re-derives
                     them and fails when one changes
* AUDIT.md           reads on GitHub, with the claim-evidence graph as Mermaid
* SARIF / ::warning  findings on the exact line, in a pull request
* marked-copy.html   print layout: the author's sentence, and beside it what was measured
"""
from __future__ import annotations

import html
import json

from .model import Direction as D, Kind, Status, Strength

LABEL = {Status.VERIFIED: "Reproduced", Status.SUPPORTED: "Supported, not re-run", Status.PARTIAL: "Partly",
         Status.INCONCLUSIVE: "Undecided", Status.CONTRADICTED: "Contradicted", Status.NOT_EVALUATED: "Not evaluated"}
ORDER = [Status.CONTRADICTED, Status.PARTIAL, Status.INCONCLUSIVE, Status.VERIFIED, Status.SUPPORTED, Status.NOT_EVALUATED]


def open_license(meta):
    return not meta.get("license", "").startswith("none")


def quote(text, meta, words=12):
    """Full sentence for openly licensed sources; a short extract otherwise."""
    w = text.split()
    return text if open_license(meta) or len(w) <= words else " ".join(w[:words]) + " …"


def num(x):
    if isinstance(x, list):
        return f"{min(x):.4g} to {max(x):.4g} (n={len(x)})" if x else ""
    if isinstance(x, float):
        return str(int(x)) if x == int(x) and abs(x) < 1e15 else f"{x:.5g}"
    return str(x)


def rows(ledger, project):
    meta = ledger.projects()[project]
    for c in ledger.nodes(project, Kind.CLAIM):
        st, why, at = ledger.status(c.id)
        yield c, st, why, at, ledger.evidence(c.id), meta


def lock(ledger, project) -> dict:
    out = dict(schema="ril-claims/1", project=project, source=ledger.projects()[project], claims=[])
    out["source"].pop("skipped", None)
    for c, st, why, at, ev, meta in rows(ledger, project):
        if st == Status.NOT_EVALUATED:
            continue
        out["claims"].append(dict(
            id=c.id, at=str(c.source), quote=quote(c.text, meta), status=st.value, because=why,
            evidence=[dict(direction=e.direction.value, strength=e.strength.value, claimed=e.data.get("claimed"), measured=e.data.get("measured"),
                           verdict=e.data.get("verdict"), note=e.summary, command=e.provenance.get("command")) for e in ev]))
    out["not_evaluated"] = sum(1 for _, st, *_ in rows(ledger, project) if st == Status.NOT_EVALUATED)
    return out


def diff_lock(old, new) -> list[str]:
    a, b = ({c["id"]: c for c in x["claims"]} for x in (old, new))
    out = [f"{a[i]['at']}  {a[i]['status']} -> {b[i]['status']}  \"{a[i]['quote'][:70]}\"" for i in a if i in b and a[i]["status"] != b[i]["status"]]
    out += [f"{a[i]['at']}  no longer evaluated  \"{a[i]['quote'][:70]}\"" for i in a if i not in b]
    return out + [f"{b[i]['at']}  newly evaluated: {b[i]['status']}" for i in b if i not in a]


def mermaid(ledger, project, limit=9):
    """The part of the graph that carries verdicts; the full graph is in the ledger."""
    L = ["```mermaid", "flowchart LR"]
    esc = lambda s: s.replace('"', "'").replace("[", "(").replace("]", ")").replace("#", "no.")[:70]
    shown = [r for r in rows(ledger, project) if any(e.strength == Strength.EXECUTED for e in r[4])]
    shown.sort(key=lambda r: ORDER.index(r[1]))
    runs = {r["run_id"]: r for r in ledger.runs(project)}
    used, seen = set(), set()
    for c, st, _, _, ev, meta in shown[:limit]:
        i = c.id.replace("-", "")
        L.append(f'  {i}["{esc(quote(c.text, meta))}<br/><b>{LABEL[st]}</b>"]:::{st.value}')
        for e in ev:
            r = e.provenance.get("run")
            if r in runs:
                used.add(r)
                arrow = {D.SUPPORTS: "-->|reproduces|", D.PARTIAL: "-->|partly reproduces|", D.CONTRADICTS: "==>|contradicts|",
                         D.THREATENS: "-.->|threatens|", D.NEUTRAL: "-.->|could not decide|"}[e.direction]
                if e.direction == D.NEUTRAL and e.summary.startswith("Checked and not confirmed"):
                    arrow = "-.->|threat ruled out|"
                line = f"  {r.replace('-', '')} {arrow} {i}"
                if line not in seen:
                    seen.add(line); L.append(line)
    for r in used:
        L.append(f'  {r.replace("-", "")}(["{esc(runs[r]["label"])}"])')
    L += ["  classDef independently_verified stroke:#1f7a4d,stroke-width:2px", "  classDef contradicted stroke:#b3261e,stroke-width:3px",
          "  classDef partially_verified stroke:#a15c00,stroke-width:2px", "  classDef inconclusive stroke-dasharray:4 3", "```"]
    return "\n".join(L)


def audit_md(ledger, project, queue_rows=()):
    meta, R = ledger.projects()[project], list(rows(ledger, project))
    n = {s: sum(r[1] == s for r in R) for s in ORDER}
    L = [f"# Audit: {project}", "", f"Source: [{meta['repo']}](https://github.com/{meta['repo']}) at `{meta['commit'][:10]}`. Licence: {meta['license']}. Role: {meta.get('role', '')}.", "",
         f"{len(R)} claims recorded. " + ", ".join(f"{n[s]} {LABEL[s].lower()}" for s in ORDER if n[s]) + ".", "",
         "\"Not evaluated\" means nobody checked. It is not a mark against the claim.", "", "## Claims with a verdict", "",
         "| Where | Claim | Claimed | Measured | Verdict |", "|---|---|---|---|---|"]
    for c, st, why, _, ev, meta in sorted(R, key=lambda r: ORDER.index(r[1])):
        if st == Status.NOT_EVALUATED:
            continue
        val = [e for e in ev if e.data.get("claimed") is not None and e.strength == Strength.EXECUTED]
        L.append(f"| {c.source} | {quote(c.text, meta).replace('|', '/')} | {'; '.join(str(e.data['claimed']) for e in val)} | "
                 f"{'; '.join(num(e.data['measured']) for e in val)} | **{LABEL[st]}**: {why} |")
    L += ["", "## What the evidence says", ""]
    for c, st, _, _, ev, meta in sorted(R, key=lambda r: ORDER.index(r[1])):
        if st in (Status.CONTRADICTED, Status.PARTIAL, Status.INCONCLUSIVE):
            L.append(f"**{c.source}, {LABEL[st].lower()}.** {quote(c.text, meta)}")
            L += [""] + [f"- *{e.direction.value.replace('_', ' ')}* ({e.strength.value.replace('_', ' ')}): {e.summary}" for e in ev] + [""]
    L += ["## Claim-evidence graph", "", mermaid(ledger, project), "", "## Reviewer findings", "",
          "Agreement between reviewers is not extra evidence: they read the same material.", "",
          "| Certainty | Severity | Reviewer | Where | Finding | Action |", "|---|---|---|---|---|---|"]
    for f in ledger.findings(project):
        L.append(f"| {f.certainty} | {f.severity} | {f.reviewer} | {f.source or 'run'} | {f.message.replace('|', '/')} | {f.action} |")
    L += ["", "## Runs", "", "| Run | Command | Python | Exit | Seconds | Outcome |", "|---|---|---|---|---|---|"]
    for r in ledger.runs(project):
        L.append(f"| {r['label']} | `{r['command']}` | {r['python']} | {r['exit_code']} | {r['seconds']} | {r['diagnosis'].replace('_', ' ')} |")
    L += ["", f"Isolation: {ledger.runs(project)[0]['isolation']}." if ledger.runs(project) else ""]
    if queue_rows:
        L += ["", "## Next to verify", "", "| Priority | Where | Claim |", "|---|---|---|"]
        L += [f"| {s['score']} | {c.source} | {quote(c.text, meta).replace('|', '/')} |" for s, c in queue_rows[:8]]
    return "\n".join(L) + "\n"


def sarif(findings):
    lvl = {"high": "error", "medium": "warning", "low": "note"}
    rules = sorted({f.check for f in findings})
    return {"$schema": "https://json.schemastore.org/sarif-2.1.0.json", "version": "2.1.0", "runs": [{
        "tool": {"driver": {"name": "research-integrity-lab", "rules": [{"id": r} for r in rules]}},
        "results": [{"ruleId": f.check, "level": lvl[f.severity] if f.certainty == "confirmed" or f.severity == "high" else "note",
                     "message": {"text": f"[{f.certainty}] {f.message} {f.action}"},
                     "locations": [{"physicalLocation": {"artifactLocation": {"uri": f.source.file}, "region": {"startLine": max(1, f.source.line)}}}]}
                    for f in findings if f.source]}]}


def github_annotations(findings):
    esc = lambda s: s.replace("%", "%25").replace("\n", "%0A").replace("\r", "")
    return [f"::{'warning' if f.severity != 'low' else 'notice'} file={f.source.file},line={max(1, f.source.line)},title={f.check} ({f.certainty})::{esc(f.message + ' ' + f.action)}"
            for f in findings if f.source]


def badge(statuses):
    ok, bad = sum(s == Status.VERIFIED for s in statuses), sum(s == Status.CONTRADICTED for s in statuses)
    t = f"{ok} reproduced, {bad} contradicted"
    w = 7 * len(t) + 12
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{52 + w}" height="20" role="img" aria-label="claims: {t}"><rect width="52" height="20" fill="#444"/>'
            f'<rect x="52" width="{w}" height="20" fill="{"#9a3412" if bad else "#1f7a4d"}"/><g fill="#fff" font-family="Verdana,sans-serif" font-size="11">'
            f'<text x="7" y="14">claims</text><text x="58" y="14">{html.escape(t)}</text></g></svg>\n')


def write_json(path, obj):
    path.write_text(json.dumps(obj, indent=1, ensure_ascii=False) + "\n")
