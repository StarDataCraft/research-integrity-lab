# Research Integrity Lab

It checks research claims by running things, and keeps what was shown apart from what was said.

**[The marked copy (PDF, 6 pages)](docs/marked-copy.pdf)** is the result to read first: three public projects, each author's sentence with the measured value beside it. Page 1 is a summary in Chinese.

| Project | Reproduced | Partly | Contradicted | Undecided | Not evaluated |
|---|---|---|---|---|---|
| [COMPAS analysis](results/compas-analysis/AUDIT.md) | 14 | 4 | 2 | 0 | 6 |
| [LeCun 1989 replication](results/lecun1989-repro/AUDIT.md) | 4 | 2 | 1 | 0 | 15 |
| [Fashion-MNIST](results/fashion-mnist/AUDIT.md) | 4 | 2 | 0 | 2 | 52 |

## Results are expressed as claims that can fail

There is no dashboard. A page of verdicts goes stale without telling anyone, so each verdict here is a test:

```
ril replay audits/*/audit.json
```

This derives every verdict again and exits with an error if one changed. CI runs it on every push and once a month. `--fresh` executes the experiments again instead of reading the stored run records.

## Use it on your own project

```
pip install -e .
ril check path/to/project --size '*=10000'   # reads code and documents, executes nothing
ril trace train.py                           # runs one script in the sandbox and follows its data rows
```

`ril trace` is the more useful of the two. On ten fresh test cases it found 8 errors; reading the code found 1.

To get findings on the lines of a pull request:

```yaml
- uses: StarDataCraft/research-integrity-lab@main
  with: { path: ".", fail-on: confirmed }
```

## Audit somebody's claims

Write an `audit.json` that pins a commit and binds each claim to a measurement. It has no field for a verdict: that is computed. See [audits/](audits/) for three examples and [docs/architecture.md](docs/architecture.md) for the rules.

## What it cannot do

* It misses leaks: 11 of 17 in held-out notebooks labelled by other researchers.
* It does not notice data that are ordered in time or grouped by subject unless the code or the auditor says so.
* The claim extractor is made for README files and notebooks. On biomedical abstracts it is worse than a trivial baseline.
* The novelty reviewer only flags priority claims. It does not search the literature.

The full numbers are in the [research report](docs/report.md); plans are in the [roadmap](docs/roadmap.md).

Sandboxed runs need Linux with `unshare`. Rebuilding the 2017 environment also needs `uv` and Python 3.7. MIT licence; audited projects keep their own.
