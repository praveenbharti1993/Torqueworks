# Report 2 — TorqueWorks full pipeline (working draft)

**Team ID:** MFG-58  
**Members and roles:** Praveen S — Data engineer; Priyadarsini M — Data quality engineer; Rahul Ashok Udgirkar — Analytics engineer; Praveen Bharti — DataOps engineer; Praveen Bharti — ML engineer  
**Final tag:** [git tag]  
**CI link:** [Windows + Linux workflow links]  
**Video link:** [unlisted link]  
**Scorecard date:** [date]

> This is a source-code-based draft. Fill all bracketed fields using your own completed run. Model metrics, CI status, retry evidence, backfill output and TA feedback are intentionally not invented.

## 1. Changes since Milestone 1

[Record TA feedback, the code/document changed, and the evidence that closes each item.]

## 2. Transformations and lineage

The staging layer contains `stg_machines`, `stg_maintenance_tickets`, `stg_shift_logs` and `stg_sensor_readings`. It casts source strings to typed values, keeps the latest ticket/shift version, deduplicates repeated sensor `event_id`s, parses timestamps, and converts TX-200 line-C temperatures from Fahrenheit to Celsius after the documented 15 March 2026 sensor replacement. Marts provide daily machine production/downtime and daily sensor aggregates. dbt YAML tests cover keys, nullability, allowed values and required measures.

**Attach:** successful `dbt build` output; `transform/target/run_results.json`; dbt docs lineage screenshot; count of passing tests. If any model/test fails, explain the fix rather than hiding the failure.

## 3. Orchestration and backfill

`orchestration/flow.py` wraps ingest, validation, dbt, feature generation and training as Prefect tasks with three retries and a ten-second retry delay. It supports a daily 02:00 UTC deployment and a date-range backfill command. Backfill rebuilds all downstream outputs from available raw history to avoid stale derived tables.

**Attach:** one actual retry log and one inbox-3 backfill log. Explain which source files arrived late and which downstream models were rebuilt.

## 4. Features and point-in-time correctness

The training table contains one row per installed machine per snapshot date. `snapshot_ts` is midnight UTC after the snapshot date. Sensor features summarize the prior seven days and require both `sensor_ts` and `received_ts` to precede `snapshot_ts`; this prevents late-arriving events from being used before they were known. Shift features use only completed prior-day shifts. `features_asof_ts` records the latest received sensor or shift-completion timestamp used. The label is one when a breakdown `failure_at` falls in `[snapshot_ts, snapshot_ts + 7 days)`. Snapshots stop at 23 June so the full label horizon is inside the 30 June source period.

The shift-log fields `repair_order_ref` and `repair_order_raised_at` are post-event maintenance annotations and are deliberately excluded from model predictors. Including them could reveal that a failure was already known and create target leakage.

**Attach:** SQL or query evidence for C9/C10; counts of positive labels; result of the C11 univariate leakage screen; one manually traced machine/day row.

## 5. Experiments and model registry

The code runs three hypotheses on an out-of-time split: balanced logistic regression, random forest and histogram gradient boosting. Training uses snapshots before 1 May 2026; testing uses 1 May onward. Each run records the seed, Git commit, data hash, hypothesis, split date and feature list. The model with the highest test PR-AUC (ROC-AUC tie-breaker) receives the MLflow `champion` alias.

| Run | Hypothesis | Test ROC-AUC | Test PR-AUC | Selected? |
|---|---|---:|---:|---|
| Balanced logistic regression | linear baseline | [run] | [run] | [yes/no] |
| Random forest | nonlinear interactions | [run] | [run] | [yes/no] |
| Histogram gradient boosting | boosted nonlinear effects | [run] | [run] | [yes/no] |

**Promotion note:** [state which version was promoted, why PR-AUC is relevant for the rare-failure problem, operational threshold/risk, and why this is a decision-support ranking rather than autonomous maintenance scheduling.]

## 6. Spot the AI bug

[Describe the two bugs from the course challenge, the before/after behavior and test evidence. Do not substitute unrelated bugs.]

## 7. Client inbox 3

[Describe the re-delivered line-B sensor files, how the new file fingerprint caused ingestion, how `event_id` deduplication worked, and which dbt/features outputs were rebuilt. Attach row counts before/after.]

## 8. Reflection

[One concrete failure or wrong assumption, how it was diagnosed, and one design change you would make with more time.]

## Appendix A — Scorecard and CI

[Paste the final `scorecard.json`; add Windows and Linux CI links/results.]

## Appendix B — AI-use log

[Complete `docs/ai_use_log.md`.]
