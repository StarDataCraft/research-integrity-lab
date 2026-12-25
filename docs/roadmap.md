# Roadmap

In order of expected value:

1. **Follow rows through NumPy and pandas.** Most real misses are transformations outside scikit-learn. A small `ndarray` subclass or index-carrying wrapper is the first thing to try.
2. **Ask for time and group columns.** The two misses in the fresh batch need knowledge the code does not contain. `audit.json` should let an auditor name them, and `check_data` already tests them.
3. **A larger, independent error set.** The injected cases share an author with the checks. The next set should be written by someone else, or drawn from published corrections.
4. **PyTorch tracing.** Dataset indices give row ids almost for free.
5. **Semantic claim extraction as an option.** An adapter for a local or hosted model, scored on the same labelled sentences, and never allowed to decide a status.
6. **Re-test prioritisation on new audits.** The present result (p = 0.064, 35 claims, rules written after some outcomes were known) settles nothing.
