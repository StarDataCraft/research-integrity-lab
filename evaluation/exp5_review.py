"""Experiment 5: evidence-based review against a generic checklist, on the controlled cases.

The checklist is the critique that fits any paper: ten standard remarks, issued every
time. A remark is right if the case really has that problem. No language model was
available offline, so this says nothing about LLM-written critiques."""
GENERIC = {"possible data leakage in preprocessing": {"preprocessing_before_split", "selection_before_split"}, "test set may have been used for tuning": {"tuned_on_test"},
           "train and test may overlap": {"duplicates_across_split", "trained_on_test", "scored_on_training_data", "group_overlap"}, "features may encode the target": {"target_leakage"},
           "temporal order may be ignored": {"temporal_leakage"}, "too few random seeds": {"too_few_runs"}, "differences may not be significant": {"difference_within_noise", "best_of_many", "leaderboard_overread"},
           "averages may hide per-dataset losses": {"misleading_aggregate", "unequal_datasets"}, "causal claims need ablations": {"causal_wording"},
           "numbers should be checked for consistency": {"percent_count_mismatch", "ambiguous_percentage"}}


def run(rows):
    remarks = right = located = 0
    for r in rows:
        n = sum(len(r[k]) for k in ("static", "numbers", "trace"))
        remarks += n
        if r["injected"]:
            from exp2_errors import ANSWERS
            right += len(ANSWERS[r["injected"]] & set(r["static"] + r["numbers"] + r["trace"]))
    g = len(GENERIC) * len(rows)
    gr = sum(r["injected"] in topics for r in rows for topics in GENERIC.values())
    bad = [r for r in rows if r["injected"]]
    return dict(cases=len(rows), committee=dict(remarks=remarks, right=right, share_right=round(right / remarks, 3), problems_found=sum(bool(r["found_by"]) for r in bad), problems=len(bad)),
                generic=dict(remarks=g, right=gr, share_right=round(gr / g, 3), problems_found=sum(any(r["injected"] in t for t in GENERIC.values()) for r in bad), problems=len(bad)))
