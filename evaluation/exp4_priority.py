"""Experiment 4: does the queue surface consequential problems sooner?

Units: claims of the three real audits that received a verdict from an executed or
arithmetic check. A claim is a problem if it was contradicted or an executed check
threatens its meaning. The queue sees claim text and static findings only, never verdicts.
Caveat: the scoring rules were written after some COMPAS results were known."""
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from ril import prioritize  # noqa: E402
from ril.model import Direction as D, Status  # noqa: E402


def run(audits):
    items, bad = [], {}
    for a in audits:
        for s, c in prioritize.queue(a.ing.claims, a.findings):
            if a.ledger.status(c.id)[0] in (Status.NOT_EVALUATED, Status.SUPPORTED):
                continue
            items.append((s["score"], c))
            bad[c.id] = any(e.direction in (D.THREATENS, D.CONTRADICTS) for e in a.ledger.evidence(c.id))
    doc = [c.id for a in audits for c in a.ing.claims if c.id in bad]
    # ties are broken at random and averaged, so document order cannot help the queue
    rng, n, k = np.random.default_rng(0), len(doc), sum(bad.values())
    def curve(order):
        f = np.array([bad[i] for i in order]); return f.cumsum() / k
    risk = np.mean([curve([c.id for _, _, c in sorted(((-s, rng.random(), c) for s, c in items), key=lambda t: t[:2])]) for _ in range(2000)], axis=0)
    rand = np.array([curve(list(rng.permutation(doc))) for _ in range(20000)])
    area = lambda c: float(np.mean(c))
    half = lambda c: int(np.argmax(np.asarray(c) >= 0.5) + 1)
    return dict(claims=n, problems=k, area_risk=round(area(risk), 3), area_document=round(area(curve(doc)), 3), area_random=round(float(rand.mean()), 3),
                p_random_at_least_as_good=round(float((rand.mean(1) >= area(risk)).mean()), 4),
                checks_to_find_half=dict(risk=half(risk), document=half(curve(doc)), random=float(np.median([half(r) for r in rand]))),
                curve_risk=[round(float(x), 3) for x in risk])
