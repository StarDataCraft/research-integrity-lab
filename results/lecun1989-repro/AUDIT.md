# Audit: lecun1989-repro

Source: [karpathy/lecun1989-repro](https://github.com/karpathy/lecun1989-repro) at `8553f52c8d`. Licence: MIT. Role: well-documented reproducible project.

22 claims recorded. 1 contradicted, 2 partly, 4 reproduced, 15 not evaluated.

"Not evaluated" means nobody checked. It is not a mark against the claim.

## Claims with a verdict

| Where | Claim | Claimed | Measured | Verdict |
|---|---|---|---|---|
| README.md:33 | eval: split test . loss 1.8e-2. error 5.00%. misses: 102 |  |  | **Contradicted**: the document's own numbers disagree with the claim |
| README.md:25 | eval: split train. loss 4.073383e-03. error 0.62%. misses: 45 | 0.62 | 0.6 to 0.96 (n=7) | **Partly**: execution reproduced the claim only approximately or in part |
| README.md:26 | eval: split test . loss 2.838382e-02. error 4.09%. misses: 82 | 4.09 | 3.79 to 4.73 (n=7) | **Partly**: execution reproduced the claim only approximately or in part |
| README.md:49 | H1 has 768 units (8×8×12), 19,968 connections (768×26), 1,068 parameters (768 biases + 25×12 weights) | 1,068; 19,968 | 1068; 19968 | **Reproduced**: reproduced by execution in this lab |
| README.md:51 | H2 contains 192 units (4×4×12), 38,592 connections (192 units×201 input lines), 2,592 parameters (12×200 weights + 192 biases) | 38,592; 2,592 | 38592; 2592 | **Reproduced**: reproduced by execution in this lab |
| README.md:54 | total: 1256 units, 64,660 connections, 9760 parameters | 1256; 64,660; 9760 | 1256; 64660; 9760 | **Reproduced**: reproduced by execution in this lab |
| README.md:63 | trained for 23 passes over data, measuring train+test error after each pass. total 167,693 presentations (23×7291) | 167,693 | 167693 | **Reproduced**: reproduced by execution in this lab |

## What the evidence says

**README.md:33, contradicted.** eval: split test . loss 1.8e-2. error 5.00%. misses: 102

- *contradicts* (internal): 102 of 2007 is 5.08%, not the printed 5.00%.

**README.md:25, partly.** eval: split train. loss 4.073383e-03. error 0.62%. misses: 45

- *partially supports* (executed): Training error after 23 passes, same seven runs.

**README.md:26, partly.** eval: split test . loss 2.838382e-02. error 4.09%. misses: 82

- *neutral* (executed): missing dataset: needs a download, and the sandbox has no network: RuntimeError: Error downloading train-images-idx3-ubyte.gz:
- *partially supports* (executed): Test error after 23 passes: author's seed under both possible split orders, then five other seeds.
- *threatens* (executed): The author's seed gives two different test errors, depending on the order in which Python happens to visit the set {'train', 'test'} in prepro.py.

## Claim-evidence graph

```mermaid
flowchart LR
  cla05815b175d["eval: split train. loss 4.073383e-03. error 0.62%. misses: 45<br/><b>Partly</b>"]:::partially_verified
  run8be1734329 -->|partly reproduces| cla05815b175d
  cla6138ead61c["eval: split test . loss 2.838382e-02. error 4.09%. misses: 82<br/><b>Partly</b>"]:::partially_verified
  run8635fcbc4a -.->|could not decide| cla6138ead61c
  run8be1734329 -->|partly reproduces| cla6138ead61c
  run8be1734329 -.->|threatens| cla6138ead61c
  clafd1656235b["H1 has 768 units (8×8×12), 19,968 connections (768×26), 1,068 paramete<br/><b>Reproduced</b>"]:::independently_verified
  runb8fbc6bad4 -->|reproduces| clafd1656235b
  cla4f2b2e82c9["H2 contains 192 units (4×4×12), 38,592 connections (192 units×201 inpu<br/><b>Reproduced</b>"]:::independently_verified
  runb8fbc6bad4 -->|reproduces| cla4f2b2e82c9
  cla98ec86076f["total: 1256 units, 64,660 connections, 9760 parameters<br/><b>Reproduced</b>"]:::independently_verified
  runb8fbc6bad4 -->|reproduces| cla98ec86076f
  cla2f2ea0967c["trained for 23 passes over data, measuring train+test error after each<br/><b>Reproduced</b>"]:::independently_verified
  runb8fbc6bad4 -->|reproduces| cla2f2ea0967c
  run8be1734329(["author_seed_test_train"])
  runb8fbc6bad4(["arithmetic"])
  run8635fcbc4a(["prepro_as_documented"])
  classDef independently_verified stroke:#1f7a4d,stroke-width:2px
  classDef contradicted stroke:#b3261e,stroke-width:3px
  classDef partially_verified stroke:#a15c00,stroke-width:2px
  classDef inconclusive stroke-dasharray:4 3
```

## Reviewer findings

Agreement between reviewers is not extra evidence: they read the same material.

| Certainty | Severity | Reviewer | Where | Finding | Action |
|---|---|---|---|---|---|
| confirmed | high | skeptic | README.md:26 | The author's seed gives two different test errors, depending on the order in which Python happens to visit the set {'train', 'test'} in prepro.py. | Restate the claim with this result beside it. |
| confirmed | medium | statistical | README.md:16 | 11 of 11 metric claims in this document carry no interval, standard deviation or run count. | Report the spread over repeated runs, or an interval from the test-set size. |
| confirmed | medium | software | README.md:1 | No file records dependency versions (the code imports numpy, torch). | Commit pinned versions. |
| confirmed | medium | reproducibility | run | `python prepro.py` (prepro_as_documented, Python 3.13.18): needs a download, and the sandbox has no network: RuntimeError: Error downloading train-images-idx3-ubyte.gz: | State the data download as a separate step, with checksums. |
| confirmed | low | statistical | README.md:33 | 102 of 2007 is 5.08%, not the printed 5.00%. | State which of the two numbers is authoritative. |
| suspected | high | software | prepro.py:23 | A loop runs over a set of strings after the random seed is fixed. Python randomises that order per process, so the seed does not fix the result. | Iterate over a list. |
| suspected | medium | methodology | modern.py:207 | The script reports test performance and defines no validation split, so any tuning had only test data to look at. | Say how settings were chosen; hold out a validation split. |
| suspected | medium | methodology | repro.py:164 | The script reports test performance and defines no validation split, so any tuning had only test data to look at. | Say how settings were chosen; hold out a validation split. |
| suspected | low | software | modern.py:176 | A count is rebuilt with int(rate * n). int() truncates, so rounding error can lose one. | Count directly, or use round(). |
| suspected | low | software | repro.py:138 | A count is rebuilt with int(rate * n). int() truncates, so rounding error can lose one. | Count directly, or use round(). |
| suspected | low | novelty | README.md:6 | A priority claim (hedged by its author). No comparison with earlier work was found beside it. No literature search was run. | Cite the closest earlier work. |

## Runs

| Run | Command | Python | Exit | Seconds | Outcome |
|---|---|---|---|---|---|
| prepro_as_documented | `python prepro.py` | 3.13.18 | 1 | 3.23 | missing dataset |
| author_seed_test_train | `python seeded.py test,train 1337` | 3.13.18 | 0 | 310.4 | completed |
| author_seed_train_test | `python seeded.py train,test 1337` | 3.13.18 | 0 | 293.34 | completed |
| seed_1 | `python seeded.py test,train 1` | 3.13.18 | 0 | 283.52 | completed |
| seed_2 | `python seeded.py test,train 2` | 3.13.18 | 0 | 281.07 | completed |
| seed_3 | `python seeded.py test,train 3` | 3.13.18 | 0 | 352.9 | completed |
| seed_4 | `python seeded.py test,train 4` | 3.13.18 | 0 | 369.77 | completed |
| seed_5 | `python seeded.py test,train 5` | 3.13.18 | 0 | 263.53 | completed |
| arithmetic | `python arithmetic.py` | 3.13.18 | 0 | 0.03 | completed |

Isolation: no network, own pid namespace, user nobody, no new privileges.

## Next to verify

| Priority | Where | Claim |
|---|---|---|
| 36.0 | README.md:32 | eval: split train. loss 2.5e-3. error 0.14%. misses: 10 |
| 18.0 | README.md:93 | For tanh neurons the recommended gain is 5/3. |
| 18.0 | README.md:93 | So therefore we would have a = sqrt(3)×5 / 3   sqrt(1 / fan_in) = 2.89×sqrt(1 / fan_in), which is close to what the paper does (gain 2.4). |
| 12.0 | README.md:64 | final error: 2.5e-3 train, 1.8e-2 test |
| 12.0 | README.md:65 | percent misclassification: 0.14% on train (10 mistakes), 5.0% on test (102 mistakes). |
| 12.0 | README.md:70 | peak performance of 12.5M MAC/s on fp32 (ie 25MFLOPS) |
| 12.0 | README.md:72 | throughput of 10-12 digits/s, "limited mainly by the normalization step" |
| 12.0 | README.md:73 | throughput of 30 digits/s on normalized digits |
