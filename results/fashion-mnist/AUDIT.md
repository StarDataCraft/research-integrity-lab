# Audit: fashion-mnist

Source: [zalandoresearch/fashion-mnist](https://github.com/zalandoresearch/fashion-mnist) at `b2617bb6d3`. Licence: MIT. Role: real project whose benchmark table has incomplete experimental documentation.

60 claims recorded. 2 partly, 2 undecided, 4 reproduced, 52 not evaluated.

"Not evaluated" means nobody checked. It is not a mark against the claim.

## Claims with a verdict

| Where | Claim | Claimed | Measured | Verdict |
|---|---|---|---|---|
| README.md:146 | We built an automatic benchmarking system based on scikit-learn that covers 129 classifiers (but no deep learning) with different parameters. | 129 | 129 | **Partly**: execution reproduced the claim only approximately or in part |
| README.md:150 | You can reproduce the results by running benchmark/runner.py. | >= 1 | 17 | **Partly**: execution reproduced the claim only approximately or in part |
| README.md:159 | 2 Conv+pooling: Fashion test accuracy = 0.916 |  |  | **Undecided**: verification was attempted and could not decide |
| README.md:184 | MLP 256-128-100: Fashion test accuracy = 0.8833 | 0.8833 | 0.8885 to 0.8927 (n=5) | **Undecided**: verification was attempted and could not decide |
| README.md:24 | Fashion-MNIST is a dataset of Zalando's article images—consisting of a training set of 60,000 examples and a test set of 10,000 examples. | 60,000; 10,000 | 60000; 10000 | **Reproduced**: reproduced by execution in this lab |
| README.md:24 | Each example is a 28x28 grayscale image, associated with a label from 10 classes. | 784; 10 | 784; 10 | **Reproduced**: reproduced by execution in this lab |
| README.md:40 | Classic machine learning algorithms can also achieve 97% easily. | >= 97 | 97.06 | **Reproduced**: reproduced by execution in this lab |
| README.md:59 | The four released data files have the MD5 checksums listed in the README. | 8d4fb7e6c68d591d4c3dfef9ec88bf0d; 25c81989df183df01b3e8a0aad5dffbe; bef4ecab320f06d8554ea6380940ec79; bb300cfdad3c16e7a12a480ee83cd310 | 8d4fb7e6c68d591d4c3dfef9ec88bf0d; 25c81989df183df01b3e8a0aad5dffbe; bef4ecab320f06d8554ea6380940ec79; bb300cfdad3c16e7a12a480ee83cd310 | **Reproduced**: reproduced by execution in this lab |

## What the evidence says

**README.md:146, partly.** We built an automatic benchmarking system based on scikit-learn that covers 129 classifiers (but no deep learning) with different parameters.

- *partially supports* (executed): The grid lists 143 settings; the 2017 stack accepts 131. Two of those are Gaussian processes, which need a 60,000 x 60,000 kernel (about 27 GB). Without them the count is 129. That the authors excluded them is our inference.

**README.md:150, partly.** You can reproduce the results by running benchmark/runner.py.

- *neutral* (executed): silent failure: module 'time' has no attribute 'clock' Every job failed inside a broad except, and the process still reported no error.
- *partially supports* (executed): With Python 3.7 and scikit-learn 0.19.2 the benchmark produces results. The published scores are on an external site this lab could not reach, so they were not compared.

**README.md:159, undecided.** 2 Conv+pooling: Fashion test accuracy = 0.916

- *neutral* (executed): missing dependency: ModuleNotFoundError: No module named 'tensorflow'

**README.md:184, undecided.** MLP 256-128-100: Fashion test accuracy = 0.8833

- *neutral* (executed): Same architecture, our own optimiser, scaling and epochs, because the README gives none; five seeds.

## Claim-evidence graph

```mermaid
flowchart LR
  cla17e8b22c60["We built an automatic benchmarking system based on scikit-learn that c<br/><b>Partly</b>"]:::partially_verified
  run5e976f042f -->|partly reproduces| cla17e8b22c60
  claa36191d399["You can reproduce the results by running benchmark/runner.py.<br/><b>Partly</b>"]:::partially_verified
  runfd4d505abd -.->|could not decide| claa36191d399
  runfaf45c6945 -->|partly reproduces| claa36191d399
  cla90a9885ae8["2 Conv+pooling: Fashion test accuracy = 0.916<br/><b>Undecided</b>"]:::inconclusive
  rune372d442bc -.->|could not decide| cla90a9885ae8
  claf13b68795e["MLP 256-128-100: Fashion test accuracy = 0.8833<br/><b>Undecided</b>"]:::inconclusive
  runb3fe64bf88 -.->|could not decide| claf13b68795e
  cla7fce927d77["Fashion-MNIST is a dataset of Zalando's article images—consisting of a<br/><b>Reproduced</b>"]:::independently_verified
  runbf01e11294 -->|reproduces| cla7fce927d77
  runbf01e11294 -.->|threat ruled out| cla7fce927d77
  cla2a68bbd5d7["Each example is a 28x28 grayscale image, associated with a label from <br/><b>Reproduced</b>"]:::independently_verified
  runbf01e11294 -->|reproduces| cla2a68bbd5d7
  cla7b34aaf82b["Classic machine learning algorithms can also achieve 97% easily.<br/><b>Reproduced</b>"]:::independently_verified
  runbb2fe6b08f -->|reproduces| cla7b34aaf82b
  cla57f4d6181b["The four released data files have the MD5 checksums listed in the READ<br/><b>Reproduced</b>"]:::independently_verified
  runbf01e11294 -->|reproduces| cla57f4d6181b
  runfd4d505abd(["benchmark_today"])
  runfaf45c6945(["benchmark_2017"])
  runbf01e11294(["facts"])
  rune372d442bc(["convnet_as_linked"])
  run5e976f042f(["count_2017"])
  runbb2fe6b08f(["mnist_classic"])
  runb3fe64bf88(["mlp"])
  classDef independently_verified stroke:#1f7a4d,stroke-width:2px
  classDef contradicted stroke:#b3261e,stroke-width:3px
  classDef partially_verified stroke:#a15c00,stroke-width:2px
  classDef inconclusive stroke-dasharray:4 3
```

## Reviewer findings

Agreement between reviewers is not extra evidence: they read the same material.

| Certainty | Severity | Reviewer | Where | Finding | Action |
|---|---|---|---|---|---|
| confirmed | high | software | benchmark/runner.py:93 | time.clock() was removed in Python 3.8. | Use time.perf_counter() or pin Python below 3.8. |
| confirmed | high | software | benchmark/runner.py:97 | time.clock() was removed in Python 3.8. | Use time.perf_counter() or pin Python below 3.8. |
| confirmed | medium | methodology | README.md:158 | The authors say these 50 table values were not checked by them. | Treat each row as a claim by its submitter. |
| confirmed | medium | statistical | README.md:158 | 52 of 52 metric claims in this document carry no interval, standard deviation or run count. | Report the spread over repeated runs, or an interval from the test-set size. |
| confirmed | medium | statistical | README.md:158 | 186 of 666 pairs in 'Fashion test accuracy' cannot be told apart on 10000 test cases (two-proportion test, Holm-adjusted). 2 entries are statistically tied with the top one, WRN40-4 8.9M params. | Do not rank tied entries. Publish per-example predictions so a paired test is possible. |
| confirmed | medium | statistical | README.md:161 | 19 of 66 pairs in 'MNIST test accuracy' cannot be told apart on 10000 test cases (two-proportion test, Holm-adjusted). 0 entries are statistically tied with the top one, DENSER. | Do not rank tied entries. Publish per-example predictions so a paired test is possible. |
| confirmed | medium | software | requirements.txt:1 | requirements.txt gives lower bounds only, so a fresh install gets versions the authors never ran. | Pin exact versions. |
| confirmed | medium | reproducibility | run | `python benchmark/convnet.py` (convnet_as_linked, Python 3.13.18): ModuleNotFoundError: No module named 'tensorflow' | Pin TensorFlow 1.x. |
| suspected | medium | software | benchmark/runner.py:87 | A broad except hides why a run produced nothing. | Re-raise, or exit non-zero when jobs fail. |
| suspected | medium | software | benchmark/runner.py:180 | A broad except hides why a run produced nothing. | Re-raise, or exit non-zero when jobs fail. |
| suspected | low | statistical | README.md:158 | 37 submissions were scored on the same 10000 test cases. If they were equally good, the best would still land up to 0.38 points above its true accuracy. | Confirm the leading entries on a fresh test set. |
| suspected | low | statistical | README.md:161 | 12 submissions were scored on the same 10000 test cases. If they were equally good, the best would still land up to 0.09 points above its true accuracy. | Confirm the leading entries on a fresh test set. |
| suspected | low | novelty | README.md:258 | A priority claim. No comparison with earlier work was found beside it. No literature search was run. | Cite the closest earlier work. |

## Runs

| Run | Command | Python | Exit | Seconds | Outcome |
|---|---|---|---|---|---|
| facts | `python facts.py` | 3.13.18 | 0 | 9.41 | completed |
| mnist_classic | `python mnist_classic.py` | 3.13.18 | 0 | 46.48 | completed |
| count_2017 | `python count_valid.py` | 3.7.9 | 0 | 3.13 | silent failure |
| count_today | `python count_valid.py` | 3.13.18 | 0 | 6.29 | silent failure |
| benchmark_today | `python run_benchmark.py 60` | 3.13.18 | 0 | 66.66 | silent failure |
| benchmark_2017 | `python run_benchmark.py 240` | 3.7.9 | 0 | 245.46 | silent failure |
| convnet_as_linked | `python benchmark/convnet.py` | 3.13.18 | 1 | 0.22 | missing dependency |
| mlp | `python mlp.py` | 3.13.18 | 0 | 299.43 | completed |

Isolation: no network, own pid namespace, user nobody, no new privileges.

## Next to verify

| Priority | Where | Claim |
|---|---|---|
| 12.0 | README.md:40 | Convolutional nets can achieve 99.7% on MNIST. |
| 4.5 | README.md:258 | Fashion-MNIST: a Novel Image Dataset for Benchmarking Machine Learning Algorithms. |
| 3.0 | CONTRIBUTING.md:29 | Example: #42 citation: I used it in my paper, here is my bibtex |
| 2.67 | README.md:158 | 2 Conv+pooling: Fashion test accuracy = 0.876 |
| 2.67 | README.md:159 | 2 Conv+pooling: Fashion test accuracy = 0.916 |
| 2.67 | README.md:160 | 2 Conv+pooling+ELU activation (PyTorch): Fashion test accuracy = 0.903 |
| 2.67 | README.md:161 | 2 Conv: Fashion test accuracy = 0.919 |
| 2.67 | README.md:161 | 2 Conv: MNIST test accuracy = 0.971 |
