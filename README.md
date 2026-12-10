# TorqueWorks predictive-maintenance pipeline

Implementation starter for the BITS WILP DM4ML manufacturing mini-project. The code builds a DuckDB raw → staging → marts → features pipeline, tracks three out-of-time ML experiments in MLflow, and includes validation, orchestration and report guidance.

> **Before running:** edit `team.toml` and replace `MFG-XX` with the exact team ID issued by your TA. Fill in the five member names/roles. Do not submit another team's sample data. The course generator uses this ID to seed your own dataset.

## 1. Environment setup

Use Python 3.11, 3.12 or 3.13. Create a virtual environment and install the pinned dependencies from the starter repository.

**Windows (PowerShell):**

```powershell
py -3.12 -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

**macOS/Linux:**

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

## 2. Generate and run

```bash
python pipeline.py generate
python pipeline.py all
python pipeline.py check
```

`generate` creates the four course sources under `data/sources/`. `all` runs ingestion, validation, dbt build/tests, feature creation and MLflow experiments. `check` runs the provided self-check and writes `scorecard.json`. Do not edit `selfcheck/` or `src/common.py`.

To apply a released client inbox, update `inbox` in `team.toml` (or pass `--inbox N`) and regenerate using the same team ID:

```bash
python pipeline.py generate --inbox 1
python pipeline.py all
```

Use `--until YYYY-MM-DD` to generate a partial release. Inbox 1 changes shift files to JSON from 1 May 2026; inbox 2 upgrades the API and renames `machine_id` to `asset_id` and `reported_at` to `reported_ts` (normalized to canonical raw names); inbox 3 adds a late sensor re-delivery. Regenerating replaces `data/sources/`, so retain any evidence you need before regenerating.

## 3. Individual steps and evidence

| Command | Purpose |
|---|---|
| `python pipeline.py generate` | Generate the team's source data |
| `python pipeline.py ingest` | Incrementally load SQLite, API, shift files and JSONL into `raw.*` |
| `python pipeline.py validate` | Run source quality rules and write `reports/validation_sources.json` |
| `python pipeline.py validate --batch data/bad_batch` | Validate the hidden bad batch after it is released |
| `python pipeline.py transform` | Run dbt models and tests |
| `python pipeline.py features` | Build point-in-time machine/day snapshots and seven-day labels |
| `python pipeline.py train` | Run three tracked models and set the registry `champion` alias |
| `python pipeline.py check` | Run C1–C13 and write `scorecard.json` |

Run ingestion twice and save both console outputs to demonstrate idempotence. Raw sensor duplicates are retained by design and deduplicated in staging by `event_id`. Ticket pagination uses an overlapping watermark and upserts by `ticket_id`; shift files are tracked by path/size/mtime and upserted by date/shift/machine.

## 4. Architecture

```text
plant.sqlite ──────────────┐
maintenance REST API ──────┤
shift CSV / JSON files ────┼─> Python ingestion ─> DuckDB raw.*
sensor JSONL events ───────┘                         │
                                                   v
                                      dbt staging.* (typed, deduped,
                                      UTC timestamps, temperature °C)
                                                   │
                                                   v
                                      dbt marts.* (daily production /
                                      sensor aggregates)
                                                   │
                                                   v
                                      features.training_set
                                      (point-in-time, 7-day label)
                                                   │
                                                   v
                                      MLflow experiment + registry
                                      `champion` alias
```

The raw layer preserves source values and ingestion metadata. Staging casts types, removes duplicate event/ticket/shift versions, and normalizes the line-C TX-200 Fahrenheit readings to Celsius from the documented sensor-swap time. Marts provide daily machine and sensor summaries. The feature query uses only sensor readings received before the snapshot cutoff and completed prior-day shifts; the post-breakdown `repair_order_ref`/`repair_order_raised_at` fields are intentionally excluded from predictors.

## 5. Features and label

Each row is a machine/day snapshot. `snapshot_ts` is midnight UTC immediately after `snapshot_date`. Sensor features summarize the preceding seven days and require both `sensor_ts < snapshot_ts` and `received_ts < snapshot_ts`, preventing late arrivals from appearing before they were known. Shift features use completed prior-day shifts. `features_asof_ts` records the latest received sensor timestamp or shift completion timestamp used. The label is one when a breakdown `failure_at` falls in `[snapshot_ts, snapshot_ts + 7 days)`. The feature table ends on 23 June 2026 so the full seven-day label horizon is observable within the generated period.

## 6. Model experiments

Training uses snapshots before 1 May 2026 and evaluates on snapshots from 1 May onward (out-of-time split). Three hypotheses are tracked: balanced logistic regression, random forest interactions, and histogram gradient boosting. Every run logs `git_commit`, `data_version`, hypothesis and seed. The best test PR-AUC (ROC-AUC as tie-breaker) is assigned the registered model alias `champion`. Record the resulting metrics and risk discussion in Report 2; do not invent results before running it.

## 7. Orchestration

Install optional dependencies with `python -m pip install -r requirements-orchestration.txt`.

```bash
python orchestration/flow.py                  # run once
python orchestration/flow.py --serve           # deploy daily 02:00 UTC schedule
python orchestration/flow.py --backfill 2026-03-10 2026-03-12
```

Tasks retry up to three times. Backfill rebuilds all downstream outputs from the available raw history, rather than attempting a partial table update. Keep console logs as evidence of the retry and the requested date range.

## 8. MLflow and dbt UI

```bash
mlflow ui --backend-store-uri sqlite:///mlflow.db
```

Open `http://127.0.0.1:5000` to inspect the experiment and registered model. To generate dbt docs:

```bash
dbt docs generate --project-dir transform --profiles-dir transform
dbt docs serve --project-dir transform --profiles-dir transform
```

## 9. Known limits / work still required by the team

- `team.toml` intentionally retains the placeholder team ID and blank names. Fill these before running the generator/CI.
- The hidden bad batch is course-released; C6 remains skipped until `data/bad_batch/` is supplied.
- Capture actual format size/read-time measurements (CSV, JSONL and Parquet on the same sample), validation profile counts, two-run ingestion logs, dbt test results, MLflow metrics, CI links and video link. These are environment/team-specific and are not fabricated in this repository.
- Review the generated reports against the exact client-inbox releases and add your own decisions, AI-use entries, member contributions and viva evidence.
