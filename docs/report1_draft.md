# Report 1 — TorqueWorks data layer (working draft)

**Team ID:** MFG-58  
**Members and roles:** Praveen S — Data engineer; Priyadarsini M — Data quality engineer; Rahul Ashok Udgirkar — Analytics engineer; Praveen Bharti — DataOps engineer; Praveen Bharti — ML engineer  
**Commit hash:** [run `git rev-parse --short HEAD`]  
**Scorecard date:** [date]

> This draft describes the implementation in this repository. Replace bracketed items with measurements and evidence from your own team's run. Do not submit the placeholders.

## 1. Project charter

TorqueWorks needs a daily, machine-level risk list so the maintenance planner can prioritize inspections and preventive work before an unplanned breakdown interrupts production. The pipeline joins machine master data, maintenance tickets, shift production logs and IoT readings. The model is a ranking aid; the planner remains responsible for the maintenance decision. The primary technical success criteria are point-in-time-correct labels/features, reproducible ingestion, quality gates and an out-of-time evaluation. Automated work-order execution and causal claims about maintenance effectiveness are out of scope.

## 2. Architecture and storage choices

The implementation uses four source-specific ingestion paths into DuckDB `raw.*`, dbt staging models for type casting/deduplication, dbt marts for daily aggregates, and `features.training_set` for machine/day snapshots. MLflow tracks model runs and the registered champion. Raw values are preserved so source defects remain auditable; cleaning is explicit in staging.

**Format comparison — complete with measured evidence:**

| Format | Same input rows | File size (bytes) | Read time (seconds) | Notes |
|---|---:|---:|---:|---|
| CSV | [measure] | [measure] | [measure] | Shift-log style tabular data |
| JSONL | [measure] | [measure] | [measure] | Sensor-event structure |
| Parquet | [measure] | [measure] | [measure] | Columnar compressed analytical format |

Use the same sample rows, hardware, cold/warm-cache procedure and reader for all three formats. Attach the script and raw measurements. Do not copy measurements from another machine.

## 3. Data contracts

Four YAML contracts are provided in `contracts/`: `machines.yml`, `maintenance_tickets.yml`, `shift_logs.yml` and `sensor_readings.yml`. They document ownership, delivery, freshness, schemas and quality rules. The most important controls are primary-key presence/uniqueness, machine referential integrity, allowed shift/line values, numeric/range checks, and preservation of event time separately from received time. The shift contract explicitly allows missing downtime minutes; analytics treats them as zero only where a documented aggregate requires it.

## 4. Ingestion

- **Machines:** SQLite query uses `updated_at` as a watermark and upserts by `machine_id`.
- **Tickets:** REST client pages with `page_size=200`, retries transient failures with exponential backoff, overlaps the last watermark by one second to avoid same-timestamp omissions, and upserts by `ticket_id`.
- **Shift logs:** supports CSV and inbox-1 JSON files; tracks file path, size and modification time; upserts by `(shift_date, shift, machine_id)`.
- **Sensor events:** reads JSONL delivery files; tracks file fingerprints to make a rerun idempotent; retains repeated deliveries in raw and deduplicates by `event_id` in staging.

**Evidence to paste:** first `python pipeline.py ingest` output; second consecutive run output; before/after row counts for each raw table; explain why the second run did not add rows. Include the generated `_manifest.json` for your team.

## 5. Data quality

`src/validate.py` checks shift identity, shift codes, numeric production fields, minute consistency, reject counts, sensor machine identity, timestamp parsing, numeric sensor values, plausible ranges, spindle-load bounds, clock differences and duplicate event IDs. Hard errors stop the pipeline; expected source imperfections such as missing optional downtime, duplicate event deliveries and clock drift are warnings to be handled in staging.

**Insert actual profiling:** source row counts; missing-value rates; sensor ranges by line/date; duplicate event count; late-arrival count; clock-drift range; validation JSON. After the course releases `data/bad_batch/`, run `python pipeline.py validate --batch data/bad_batch` and report exactly which rule IDs fired and which issues were not detected.

## 6. Client inbox responses

**Inbox 1:** shift files from 1 May 2026 are JSON rather than CSV. Ingestion and validation now select the parser from the file extension; the dbt staging model presents one common schema. Attach file listings and validation output.

**Inbox 2:** regenerate with inbox level 2 and compare the API version/payload shape. The ingestion client uses the stable ticket fields and ticket ID upsert so a vendor response change does not create duplicate logical tickets. Document the exact changed payload field(s) observed in your generated source.

## 7. Decisions

1. **DuckDB for the analytical warehouse:** local, reproducible SQL warehouse; trade-off is single-writer file locking, so close other clients during pipeline writes.
2. **Raw append/preserve versus cleaning in staging:** keeps audit evidence and allows revised transformations; trade-off is larger raw storage and a need for explicit deduplication.
3. **Event time plus received time:** both are retained to prevent late events being used before they arrived; trade-off is more complex point-in-time filters.

## Appendix A — Scorecard

[Paste `scorecard.json` from your own run. C6 may be skipped until the hidden batch is released.]

## Appendix B — AI-use log

[Complete `docs/ai_use_log.md`; include accepted and rejected suggestions and how each was checked.]
