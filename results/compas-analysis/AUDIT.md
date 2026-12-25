# Audit: compas-analysis

Source: [propublica/compas-analysis](https://github.com/propublica/compas-analysis) at `bafff5da3f`. Licence: none stated (linked, not redistributed). Role: real project with a published, independently documented data error.

26 claims recorded. 2 contradicted, 4 partly, 14 reproduced, 6 not evaluated.

"Not evaluated" means nobody checked. It is not a mark against the claim.

## Claims with a verdict

| Where | Claim | Claimed | Measured | Verdict |
|---|---|---|---|---|
| Compas Analysis.ipynb:42 | Due to errors in the underlying jail data, we need to filter … | 32 | 63 | **Contradicted**: an executed check disagrees with the claim |
| Compas Analysis.ipynb:42 | Considering that there are 13,334 total rows in the data, such a … | 13,334 | 13344 | **Contradicted**: an executed check disagrees with the claim |
| Compas Analysis.ipynb:38 | The violent score overpredicts recidivism for black defendants by 77.3% compared to … | 77.3 | 77.393 | **Partly**: the number reproduces, but an executed check undermines what it is taken to mean |
| Compas Analysis.ipynb:81 | COMPAS scores misclassify white reoffenders as low risk at 70.4% more often … | 70.4 | 70.527 | **Partly**: execution reproduced the claim only approximately or in part |
| Compas Analysis.ipynb:71 | Among 7,214 scored defendants the two-year recidivism rate is 45%. | 45 | 45.065 | **Partly**: the number reproduces, but an executed check undermines what it is taken to mean |
| Compas Analysis.ipynb:71 | The positive predictive value of a Medium or High score is 0.61. | 0.61 | 0.61 | **Partly**: the number reproduces, but an executed check undermines what it is taken to mean |
| Compas Analysis.ipynb:22 | Black defendants are 45% more likely than white defendants to receive a … | 45 | 45.284 | **Reproduced**: reproduced by execution in this lab |
| Compas Analysis.ipynb:24 | Women are 19.4% more likely than men to get a higher score. | 19.4 | 19.479 | **Reproduced**: reproduced by execution in this lab |
| Compas Analysis.ipynb:26 | Most surprisingly, people under 25 are 2.5 times as likely to get … | 2.5 | 2.4961 | **Reproduced**: reproduced by execution in this lab |
| Compas Analysis.ipynb:40 | Defendands under 25 are 7.4 times as likely to get a higher … | 7.4 | 7.4142 | **Reproduced**: reproduced by execution in this lab |
| Compas Analysis.ipynb:47 | People placed in the High category are 3.5 times as likely to … | 3.5; 63.6 | 3.4893; 63.578 | **Reproduced**: reproduced by execution in this lab |
| Compas Analysis.ipynb:49 | COMPAS's decile scores are a bit more accurate at 66%. | 66 | 66.403 | **Reproduced**: reproduced by execution in this lab |
| Compas Analysis.ipynb:51 | High risk white defendants are 3.61 more likely than low risk white … | 3.61; 2.99 | 3.6093; 2.9854 | **Reproduced**: reproduced by execution in this lab |
| Compas Analysis.ipynb:62 | Compas's violent recidivism score has a slightly higher overall concordance score of … | 65.1 | 65.06 | **Reproduced**: reproduced by execution in this lab |
| Compas Analysis.ipynb:74 | Overall, the false positive rate is 32.35%. | 32.35 | 32.349 | **Reproduced**: reproduced by execution in this lab |
| Compas Analysis.ipynb:76 | That number is higher for African Americans at 44.85%. | 44.85 | 44.847 | **Reproduced**: reproduced by execution in this lab |
| Compas Analysis.ipynb:78 | And lower for whites at 23.45%. | 23.45 | 23.454 | **Reproduced**: reproduced by execution in this lab |
| Compas Analysis.ipynb:80 | Which means under COMPAS black defendants are 91% more likely to get … | 91 | 91.209 | **Reproduced**: reproduced by execution in this lab |
| Compas Analysis.ipynb:91 | Black defendants are twice as likely to be false positives for a … | 2 | 2.0661 | **Reproduced**: reproduced by execution in this lab |
| Compas Analysis.ipynb:93 | White defendants are 63% more likely to get a lower score and … | 63 | 63.2 | **Reproduced**: reproduced by execution in this lab |

## What the evidence says

**Compas Analysis.ipynb:42, contradicted.** Due to errors in the underlying jail data, we need to filter …

- *contradicts* (executed): Rows whose interval does not end after it starts, counted directly.

**Compas Analysis.ipynb:42, contradicted.** Considering that there are 13,334 total rows in the data, such a …

- *contradicts* (internal): The text says 13,334; no saved output contains it, but one contains 13344, which differs by one digit.
- *contradicts* (executed): Rows left after that filter; the notebook's own model output also says 13,344.

**Compas Analysis.ipynb:38, partly.** The violent score overpredicts recidivism for black defendants by 77.3% compared to …

- *supports* (executed): Violent-score model refitted; the ratio itself reproduces.
- *threatens* (executed): The 77.3% compares how often people receive a Medium or High score, not predicted with observed violence. Within the Medium band the observed rate is higher for black defendants, the opposite of over-prediction in the calibration sense.

**Compas Analysis.ipynb:81, partly.** COMPAS scores misclassify white reoffenders as low risk at 70.4% more often …

- *partially supports* (executed): Ratio of the two false negative rates.
- *neutral* (executed): Checked and not confirmed: Dropping the 998 people screened after 1 April 2014 changes this figure.

**Compas Analysis.ipynb:71, partly.** Among 7,214 scored defendants the two-year recidivism rate is 45%.

- *supports* (executed): Rate recounted from the released table.
- *threatens* (executed): All 998 people screened after 1 April 2014 are recidivists: non-recidivists had to be followed for two years, recidivists did not. Applying the same cutoff to both lowers the rate from 45.1% to 36.2%.

**Compas Analysis.ipynb:71, partly.** The positive predictive value of a Medium or High score is 0.61.

- *supports* (saved output): Every decimal in the sentence appears in a saved output within two cells of it.
- *supports* (executed): The authors' code prints the same value.
- *threatens* (executed): With the same two-year cutoff for everyone, the predictive value falls from 61% to 52%.

## Claim-evidence graph

```mermaid
flowchart LR
  cla574a76f171["Due to errors in the underlying jail data, we need to filter …<br/><b>Contradicted</b>"]:::contradicted
  run5c4efa5b1b ==>|contradicts| cla574a76f171
  clab0690c770c["Considering that there are 13,334 total rows in the data, such a …<br/><b>Contradicted</b>"]:::contradicted
  run5c4efa5b1b ==>|contradicts| clab0690c770c
  clac5f400c050["The violent score overpredicts recidivism for black defendants by 77.3<br/><b>Partly</b>"]:::partially_verified
  run5c4efa5b1b -->|reproduces| clac5f400c050
  run5c4efa5b1b -.->|threatens| clac5f400c050
  clae0236c5471["COMPAS scores misclassify white reoffenders as low risk at 70.4% more <br/><b>Partly</b>"]:::partially_verified
  run5c4efa5b1b -->|partly reproduces| clae0236c5471
  run5c4efa5b1b -.->|threat ruled out| clae0236c5471
  cla5e8a9d9180["Among 7,214 scored defendants the two-year recidivism rate is 45%.<br/><b>Partly</b>"]:::partially_verified
  run5c4efa5b1b -->|reproduces| cla5e8a9d9180
  run5c4efa5b1b -.->|threatens| cla5e8a9d9180
  cla085e8967d1["The positive predictive value of a Medium or High score is 0.61.<br/><b>Partly</b>"]:::partially_verified
  run7078409946 -->|reproduces| cla085e8967d1
  run5c4efa5b1b -.->|threatens| cla085e8967d1
  claa0c849014a["Black defendants are 45% more likely than white defendants to receive <br/><b>Reproduced</b>"]:::independently_verified
  runc6c4231e19 -.->|could not decide| claa0c849014a
  run5c4efa5b1b -->|reproduces| claa0c849014a
  cla379a05589e["Women are 19.4% more likely than men to get a higher score.<br/><b>Reproduced</b>"]:::independently_verified
  run5c4efa5b1b -->|reproduces| cla379a05589e
  cla26a2cf57ed["Most surprisingly, people under 25 are 2.5 times as likely to get …<br/><b>Reproduced</b>"]:::independently_verified
  run5c4efa5b1b -->|reproduces| cla26a2cf57ed
  run7078409946(["author_cells"])
  run5c4efa5b1b(["recompute"])
  runc6c4231e19(["notebook_as_documented"])
  classDef independently_verified stroke:#1f7a4d,stroke-width:2px
  classDef contradicted stroke:#b3261e,stroke-width:3px
  classDef partially_verified stroke:#a15c00,stroke-width:2px
  classDef inconclusive stroke-dasharray:4 3
```

## Reviewer findings

Agreement between reviewers is not extra evidence: they read the same material.

| Certainty | Severity | Reviewer | Where | Finding | Action |
|---|---|---|---|---|---|
| confirmed | high | skeptic | Compas Analysis.ipynb:38 | The 77.3% compares how often people receive a Medium or High score, not predicted with observed violence. Within the Medium band the observed rate is higher for black defendants, the opposite of over-prediction in the calibration sense. | Restate the claim with this result beside it. |
| confirmed | high | skeptic | Compas Analysis.ipynb:71 | All 998 people screened after 1 April 2014 are recidivists: non-recidivists had to be followed for two years, recidivists did not. Applying the same cutoff to both lowers the rate from 45.1% to 36.2%. | Restate the claim with this result beside it. |
| confirmed | medium | statistical | Compas Analysis.ipynb:22 | 15 of 15 metric claims in this document carry no interval, standard deviation or run count. | Report the spread over repeated runs, or an interval from the test-set size. |
| confirmed | medium | software | Compas Analysis.ipynb:1 | No file records dependency versions (the code imports ). | Commit pinned versions. |
| confirmed | medium | reproducibility | run | `Rscript -e library(dplyr)` (notebook_as_documented, Python 3.13.18): setpriv: failed to execute Rscript: No such file or directory | List R and its packages (dplyr, ggplot2, survival, ggfortify) with versions. |
| confirmed | medium | skeptic | Compas Analysis.ipynb:42 | Rows whose interval does not end after it starts, counted directly. | Restate the claim with this result beside it. |
| confirmed | low | statistical | Compas Analysis.ipynb:42 | The text says 13,334; no saved output contains it, but one contains 13344, which differs by one digit. | Correct the text or explain the difference. |
| suspected | medium | statistical | Compas Analysis.ipynb:3 | Causal wording. No intervention or ablation is linked to this sentence. | Run the ablation, or describe the relation as an association. |
| suspected | medium | statistical | Compas Analysis.ipynb:22 | A ratio from a regression model is worded as a direct ratio of probabilities. | Name the quantity (hazard ratio, adjusted risk ratio) and what it is conditional on. |
| suspected | medium | statistical | Compas Analysis.ipynb:24 | A ratio from a regression model is worded as a direct ratio of probabilities. | Name the quantity (hazard ratio, adjusted risk ratio) and what it is conditional on. |
| suspected | medium | statistical | Compas Analysis.ipynb:26 | A ratio from a regression model is worded as a direct ratio of probabilities. | Name the quantity (hazard ratio, adjusted risk ratio) and what it is conditional on. |
| suspected | medium | statistical | Compas Analysis.ipynb:38 | The sentence interprets a number as over- or under-prediction. Check that the statistic measures calibration, not score level or error rate. | Compare predicted with observed rates per score band. |
| suspected | medium | statistical | Compas Analysis.ipynb:40 | A ratio from a regression model is worded as a direct ratio of probabilities. | Name the quantity (hazard ratio, adjusted risk ratio) and what it is conditional on. |
| suspected | medium | statistical | Compas Analysis.ipynb:42 | Causal wording. No intervention or ablation is linked to this sentence. | Run the ablation, or describe the relation as an association. |
| suspected | medium | statistical | Compas Analysis.ipynb:47 | A ratio from a regression model is worded as a direct ratio of probabilities. | Name the quantity (hazard ratio, adjusted risk ratio) and what it is conditional on. |
| suspected | medium | statistical | Compas Analysis.ipynb:51 | A ratio from a regression model is worded as a direct ratio of probabilities. | Name the quantity (hazard ratio, adjusted risk ratio) and what it is conditional on. |
| suspected | low | statistical | Compas Analysis.ipynb:51 | 'N more likely' can be read as a ratio of N or of N+1. | Write 'N times as likely'. |

## Runs

| Run | Command | Python | Exit | Seconds | Outcome |
|---|---|---|---|---|---|
| notebook_as_documented | `Rscript -e library(dplyr)` | 3.13.18 | 127 | 0.02 | missing dependency |
| author_cells | `python author_cells.py` | 3.13.18 | 0 | 0.83 | completed |
| recompute | `python recompute.py` | 3.13.18 | 0 | 108.91 | completed |

Isolation: no network, own pid namespace, user nobody, no new privileges.

## Next to verify

| Priority | Where | Claim |
|---|---|---|
| 36.0 | Compas Analysis.ipynb:47 | This is lower than the accuracy quoted in the Northpoint study of … |
| 27.0 | Compas Analysis.ipynb:3 | If the charge date of a defendants Compas scored crime was not … |
| 27.0 | Compas Analysis.ipynb:28 | Compas also offers a score that aims to measure a persons risk … |
| 27.0 | Compas Analysis.ipynb:59 | Race specific models have similar concordance values. |
| 27.0 | Compas Analysis.ipynb:85 | Compas also offers a score that aims to measure a persons risk … |
| 18.0 | Compas Analysis.ipynb:3 | In a similar vein, ordinary traffic offenses -- those with a c_charge_degree … |
