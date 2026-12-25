"""Experiment 1: claim extraction against human labels, with a trivial baseline.

A  Expert labels: test split of the biomedical claim corpus of Achakulvisut et al.
   (github.com/titipata/detecting-scientific-claim). Not our domain and a broader notion
   of 'claim' (any new finding), so this measures how far the rules carry.
B  80 prose sentences of four research READMEs the rules had never seen. Labelled by the
   lab before the extractor was run on them: 1 = a check could support or refute it."""
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from ril.audit import fetch  # noqa: E402
from ril.ingest import classify_sentence, clean_md, sentences  # noqa: E402

BLIND = {5, 28, 40, 42, 44, 45, 48}


READMES = [("locuslab/TCN", "2f8c2b817050206397458dfd1f5a25ce8a32fe65"), ("facebookresearch/mixup-cifar10", "eaff31ab397a90fbc0a4aac71fb5311144b3608b"),
           ("angus924/rocket", "36bd908b4f38e9ea8ca1a3ee6caaf71d405faf86"), ("tkipf/gcn", "39a4089fe72ad9f055ed6fdb9746abdcfebc4d81")]


def readme_units():
    """Prose sentences of the four READMEs, split without using the extractor. BLIND indexes this list."""
    units = []
    for repo, commit in READMES:
        t = re.sub(r"(?s)```.*?```", "\n\n", (fetch(repo, commit) / "README.md").read_text())
        for para in re.split(r"\n\s*\n|\n(?=\s*[-*+] )|\n(?=\s*\d+\. )", t):
            if re.match(r"\s*(#|\|)", para) or "|--" in para or "| --" in para:
                para = "\n".join(l for l in para.splitlines() if not re.match(r"\s*(#|\|)", l) and "|" not in l)
            units += [(repo, s) for s in sentences(re.sub(r"\s+", " ", para)) if len(clean_md(s)) > 15]
    return units


def prf(truth, pred):
    tp = sum(t and p for t, p in zip(truth, pred)); fp = sum(p and not t for t, p in zip(truth, pred)); fn = sum(t and not p for t, p in zip(truth, pred))
    p, r = tp / max(1, tp + fp), tp / max(1, tp + fn)
    return dict(sentences=len(truth), claims=sum(truth), tp=tp, fp=fp, fn=fn, precision=round(p, 3), recall=round(r, 3), f1=round(2 * p * r / max(1e-9, p + r), 3))


def corpus(root):
    S, T = [], []
    for l in open(Path(root) / "dataset/test_labels.json"):
        d = json.loads(l)
        ss = d.get("sentences") or []
        if len(ss) == len(d["labels"]):
            S += ss; T += [str(x) == "1" for x in d["labels"]]
    return S, T


def run(corpus_root, readme_units):
    out = {}
    sets = {"biomedical_abstracts": corpus(corpus_root),
            "unseen_readmes": ([s for _, s in readme_units], [i in BLIND for i in range(len(readme_units))])}
    for name, (S, T) in sets.items():
        out[name] = dict(extractor=prf(T, [bool(classify_sentence(s)) for s in S]),
                         baseline_any_number=prf(T, [bool(re.search(r"\d", s)) for s in S]),
                         baseline_every_sentence=prf(T, [True] * len(S)))
    S, T = sets["unseen_readmes"]
    out["readme_errors"] = [dict(index=i, truth=t, sentence=s[:90]) for i, (s, t) in enumerate(zip(S, T)) if bool(classify_sentence(s)) != t]
    return out


if __name__ == "__main__":
    print(json.dumps(run(sys.argv[1], readme_units()), indent=1))
