# Architecture

| Module | Job |
|---|---|
| `model.py` | Nodes, edges, evidence, and `decide_status`, the only place a verdict is made |
| `ledger.py` | SQLite store; the status history is append-only |
| `ingest.py` | Claims, metrics, limitations, code facts from Markdown, notebooks, Python, CSV, config |
| `stats.py` | Intervals, Holm, count and percentage consistency, leaderboard resolution, result tables |
| `leakage.py` | Static scan (suspected) and data comparison (confirmed) |
| `tracer.py` | Runs a script with scikit-learn instrumented and follows individual rows (confirmed) |
| `runner.py` | Sandbox, run records, failure diagnosis, number comparison |
| `stress.py` | Counterexample tests under a time budget |
| `prioritize.py` | Verification queue with stated reasons |
| `review.py` | Six reviewers; each finding needs a location or a run |
| `audit.py` | Pins sources, builds environments, binds claims to measurements |
| `report.py`, `markedcopy.py`, `cli.py` | Lock file, AUDIT.md with graph, SARIF, PR annotations, PDF, commands |

## How a verdict is made

| Evidence on the claim | Status |
|---|---|
| Nothing | not evaluated |
| Attempts that could not decide (missing data, dead API) | inconclusive |
| Matches the authors' saved output or arithmetic, not re-run | supported by available evidence |
| Executed and equal at the printed precision | independently verified |
| Executed and inside the spread of 5 or more repeats, off in the last digit, or only part tested | partially verified |
| Executed and equal, but another executed check undermines its meaning | partially verified |
| Executed check disagrees, or the document's own numbers disagree | contradicted |

Pattern matches never change a status. Missing evidence never yields "contradicted".

"Independently verified" says this lab ran it. The run record says whether the code was the author's (`mode: author code`) or ours (`recomputed`).

## Sandbox

Code runs on a throwaway copy as user `nobody`, with no network, its own process namespace, no new privileges, and limits on memory, file size and time. Each record names the isolation that was really in force. Without `unshare` the runner refuses to start unless `RIL_ALLOW_UNSANDBOXED=1`. This is a container-grade boundary, not a virtual machine: do not feed it code you believe to be hostile. Environments are built from pins written in the audit, never from a repository's own install scripts.

## Tracing rows

Every data row gets an id when first seen. Transformers and `train_test_split` pass ids on. Fitting a transformer on a row that is also in the test set is then a fact about rows, whatever the code looks like. Rows changed by plain NumPy lose their id, so the tracer can miss leaks. We know of no way for it to invent one except genuinely identical rows.

## Optional adapters

`RIL_LITERATURE=module:function` gives the novelty reviewer a search function. Nothing in the core calls a language model or a paid service.
