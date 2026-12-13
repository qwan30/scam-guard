# Benchmark contract

For each [experiment](../research/experiments/README.md), complete [the study plan](../contracts/benchmark/study-plan.yaml) before inspecting outcomes. Register sample size, precision or power, randomization, counterbalancing, adjudication, endpoint, paired CI, multiplicity, non-inferiority margin and stopping rules. Report unknowns and disagreements. Tag proxy-only studies PROXY_ONLY.

Freeze a [manifest](../contracts/benchmark/manifest.schema.json) with the data, split, case pack, budget, fault profile, exact hardware, runtime, seeds, deadlines and operating point. Require a different reviewer. Compare the workload digest from alpha.lab.compare_key across treatments. Keep treatments separate from the common workload. A differing paired workload invalidates the comparison.

Submit [results](../contracts/benchmark/results.schema.json) separately with the SHA-256 of the frozen manifest serialized by alpha.encoded. The completed, failed, partial and timed-out counts must be disjoint and sum to the eligible population. Include every attempt in cost. Report total cost × 1,000 / eligible, total cost / reviewed, and total cost / correctly adjudicated cases. Report undefined ratios when denominators are zero. Use [the price sheet](../contracts/benchmark/cost.csv) to vary workload, human effort, price and institution loss share.

These contracts define the protocol. No actual hardware freeze, measured result, winner or ROI is claimed.
