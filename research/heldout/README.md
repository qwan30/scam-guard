# Independent synthetic challenge

The holdout agent wrote this generator without inspecting the development generator. Both agents use the same model family. This provides implementation independence only. The labels are simulated, with no external adjudication or population validity.

An evaluation custodian runs the following in an isolated job with a fresh 32-byte random binary seed stored outside the repository and any published directory.

    python research/heldout/pack.py OUTPUT PRIVATE_SEED_FILE
    python -m unittest discover research/heldout

Keep the private seed in the evaluation store. Record the manifest hash before prediction. Mount only cases.jsonl for inference. After prediction freeze, the evaluator calls pack.answers(directory, key_bytes) once in a restricted process. It verifies the complete manifest and input against regeneration before returning a mapping keyed by case_id in memory. Never log the mapping. WP13 must enforce access separation and single opening, pin the code revision, verify disjointness from development data including templates and date ranges, and invalidate contaminated splits. Delete the seed and derived artifacts on retirement.

Each JSON line represents a separate household. Amounts are integer VND, dates UTC, history and evidence are visible at the decision cutoff. The four independent motifs have matched cold and returning recipients, three amounts and five evidence conditions including absent, abbreviated, cropped text and conflicting observations. Session ages shift in the last 30 days. All text is inert and original. This pack contains no screenshots or real payments.

The design balances synthetic APP, benign and unknown outcomes for challenge coverage. Never infer prevalence from this split. Unknown remains unresolved. Maturity is a simulated 30-day delay. Two correlated observation indicators simulate selection under allow and review for E18. Apply the relevant indicator only after maturity, separately from oracle analysis. These simulation choices are not empirically fitted or policy recommendations. This challenge complements the larger transaction benchmark and does not establish precision or generalization on its own.
