# Can an automated system find unsupported research claims?

25 December 2026

## Answer

Partly. A system with no language model reproduced or refuted a useful share of claims in three public projects by running them. It also found real defects the documents do not mention. It misses a lot, and two of its components did not beat simple alternatives convincingly. It is a first pass for an expert, not a replacement.

The clearest result is about method. **Following data rows at run time found 8 of 10 injected errors; reading the same code found 1 of 10.**

## Three audits

### COMPAS analysis (ProPublica)

The repository holds a notebook, partly in R, and the data. We ran its Python cells unmodified and re-implemented the R models.

* 14 of the 20 claims we evaluated reproduce, including all three false positive rates.
* The two-year recidivism rate of 45.1% reproduces, but should not be quoted alone. All 998 people screened after 1 April 2014 are recidivists, because recidivists did not need two years of follow-up and others did. With one rule for everyone the rate is 36.2%. Barenstein (2019, [arXiv 1906.04711](https://arxiv.org/abs/1906.04711)) reported this error and the same two figures; we used it as an independent answer key.
* The predictive value falls from 61% to 52% under the same correction. The false positive rates do not change, because the correction only removes recidivists.
* The text says 32 rows were filtered and 13,334 remain. The released file gives 63 and 13,344. Neither changes a conclusion.
* "Overpredicts recidivism by 77.3%" describes how often people receive a higher score. It is not a comparison of predicted with observed violence. In the Medium band the observed rate was 28.9% for black and 20.8% for white defendants. Which fairness measure matters is a question this system cannot settle.

### LeCun 1989 replication (Karpathy)

* Seven full trainings gave test errors of 3.79% to 4.73%. The README's 4.09% is typical, but no run gave exactly that.
* The author's own seed gives 4.24% or 3.89%. `prepro.py` loops over the set `{'train', 'test'}` after seeding, and Python changes the order of such a set between processes. A list would fix it.
* `repro.py` counts misses with `int(err * n)`. In our run it printed 84 misses beside 4.24%, which is 85 of 2,007.
* The README quotes 5.00% and 102 misses from the paper. 102 of 2,007 is 5.08%. This is a rounding-level mismatch.

### Fashion-MNIST (Zalando Research)

* Sizes, classes and all four checksums are right, and no test image is an exact copy of a training image.
* The README's "129 classifiers" puzzled us: the grid lists 143. We rebuilt Python 3.7 with scikit-learn 0.19.2, which accepts 131. Leaving out two Gaussian processes that would need about 27 GB gives 129. That last step is our inference.
* On current Python, all 116 accepted jobs fail because `time.clock()` was removed. A broad `except` hides this. In the 2017 environment the benchmark works; we stopped it after 17 results in four minutes.
* The authors state that they did not test the submitted results table, and most rows lack training details. On 10,000 test images, 186 of 666 pairs of entries cannot be told apart. We trained the one plain network described by its layer sizes and got 0.8885 to 0.8927 against 0.8833. With unknown training settings this decides nothing.

## Testing the system

"Fresh" cases were written after the checks were frozen and run once. "Held out" files were not looked at before scoring. Development scores are listed because hiding them would mislead, not because they should be believed.

| Experiment | Result | Comparison |
|---|---|---|
| 1. Claims in 80 sentences of unseen READMEs | precision 1.00, recall 0.43 (3 of 7) | "contains a number": 0.15 and 0.43 |
| 1. Claims in 2,933 expert-labelled biomedical sentences | F1 0.30 | "every sentence is a claim": 0.33 |
| 2. Injected errors, fresh | 8 of 10; 0 of 6 clean projects flagged | static reading alone: 1 of 10 |
| 2. Injected errors, development | 32 of 34; 0 of 12 clean flagged | very first run: 30 of 34 and 4 of 12 |
| 2. Leakage in others' labelled notebooks, held out | 6 of 17; 0 false alarms on 2 clean files | development half: 13 of 14 |
| 3. Reason a run failed | 25 of 26 | exit code alone: 5 of 26 |
| 4. Checks to reach half the problems (35 claims) | 14 | random: 18; p = 0.064 |
| 5. Share of review remarks that are right | 45 of 46 | ten standard remarks on every case: 44 of 620 |

**Experiment 2** shows overfitting plainly. Tuning the static scan on half of the external notebooks raised recall there from 6 to 13 of 14. On the held-out half it went from 5 to 6 of 17.

**Experiment 4** is not evidence that prioritisation works. The sample is small and the scoring rules were written after some COMPAS outcomes were known.

**Experiment 5** compares with a checklist, which finds every problem by always saying everything. No language model was available, so nothing follows about model-written reviews.

**Counterexample tests have a blind spot.** On pure-noise labels, selecting features before splitting gave 0.933 accuracy. That claim survived four of five challenges, because every new split reused the contaminated features. On 2,000 new rows the model scored 0.485. New splits cannot expose contamination that came before the split.

## When the verifier was wrong

* Our first hazard ratio was 3.482 against the notebook's 3.489. A second implementation gave 3.48927, matching the notebook. The gap came from the `statsmodels` routine we had used. We had been one step from filing a false discrepancy.
* The number comparison first called 70.4 against 70.53 a contradiction. It now treats a difference in the last printed digit as partial agreement.
* Run on its own source, the lab called a mention of `time.clock()` inside a string a confirmed problem. It now looks for real calls.
* A unit test showed that 33 was accepted for a claimed 32. Fixed; no published verdict had depended on it.

## Limits

* The injected errors, the README labels and the failure scripts were written by the author of the checks. Only the notebook leakage labels, the biomedical labels and the COMPAS correction come from others.
* Several software checks (set iteration, `int()` truncation, `time.clock`) were written after seeing those lines in the audited projects. Finding them there is not a test of generality.
* 73 of 108 recorded claims were not evaluated, mostly rows of the Fashion-MNIST table.
* The R cells were re-implemented, not run. Published benchmark scores on an external site could not be reached.
* The novelty reviewer flags priority claims and does no literature search.

## Acceptance criteria

| Criterion | Met |
|---|---|
| Real research artifacts can be analysed | Yes |
| Scientific claims can be extracted | Partly: recall is 43% on unseen READMEs, and it fails outside this domain |
| Claims are linked to inspectable evidence | Yes, for every evaluated claim |
| At least one verification experiment is executed | Yes |
| Reproducibility outcomes are recorded | Yes |
| Known methodological errors can be detected | Partly: strong on injected cases, 6 of 17 on real held-out notebooks |
| Unverified claims are distinguished from contradicted ones | Yes |
| Findings are stored persistently | Yes |
| Reports are actionable | Yes: each finding has a location or run, and an action |
| No paid API is required | Yes |

Not delivered as the brief imagined: a graphical interface (replaced by the marked copy, the command line and pull-request annotations) and a working literature check.
