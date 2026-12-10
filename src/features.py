"""Build point-in-time machine/day snapshots and seven-day failure labels."""
from src.common import TRAINING_SET,connect
SQL=f"""
CREATE SCHEMA IF NOT EXISTS features;
CREATE OR REPLACE TABLE {TRAINING_SET} AS
WITH calendar AS (
  SELECT d::DATE snapshot_date, m.machine_id
  FROM staging.stg_machines m
  CROSS JOIN generate_series(DATE '2026-01-01', DATE '2026-06-23', INTERVAL '1 day') g(d)
), base AS (
  SELECT c.machine_id,c.snapshot_date,(c.snapshot_date + INTERVAL '1 day')::TIMESTAMP snapshot_ts,
         m.line,m.machine_type,m.criticality,
         coalesce(sh.downtime_7d,0)::DOUBLE downtime_7d,
         coalesce(sh.run_7d,0)::DOUBLE run_7d,
         coalesce(sh.parts_7d,0)::DOUBLE parts_7d,
         coalesce(sh.rejects_7d,0)::DOUBLE rejects_7d,
         coalesce(sh.reject_rate_7d,0)::DOUBLE reject_rate_7d,
         se.reading_count_7d,se.avg_vibration_7d,se.max_vibration_7d,
         se.avg_temperature_7d,se.max_temperature_7d,se.avg_load_7d,se.avg_rpm_7d,
         greatest(coalesce(se.max_sensor_ts,TIMESTAMP '1900-01-01'),
                  coalesce(sh.max_shift_ts,TIMESTAMP '1900-01-01')) features_asof_ts
  FROM calendar c JOIN staging.stg_machines m USING(machine_id)
  LEFT JOIN LATERAL (
    SELECT sum(coalesce(downtime_minutes,0)) downtime_7d,
           sum(coalesce(run_minutes,0)) run_7d,
           sum(coalesce(parts_produced,0)) parts_7d,
           sum(coalesce(parts_rejected,0)) rejects_7d,
           sum(coalesce(parts_rejected,0))*1.0/nullif(sum(coalesce(parts_produced,0)),0) reject_rate_7d,
           max((shift_date + INTERVAL '1 day 6 hours')::TIMESTAMP) max_shift_ts
    FROM staging.stg_shift_logs s
    WHERE s.machine_id=c.machine_id AND s.shift_date >= c.snapshot_date-INTERVAL '7 day'
      AND s.shift_date < c.snapshot_date
  ) sh ON true
  LEFT JOIN LATERAL (
    SELECT count(*) reading_count_7d,avg(vibration_rms) avg_vibration_7d,
           max(vibration_rms) max_vibration_7d,avg(temperature_c) avg_temperature_7d,
           max(temperature_c) max_temperature_7d,avg(spindle_load_pct) avg_load_7d,
           avg(rpm) avg_rpm_7d,max(received_ts) max_sensor_ts
    FROM staging.stg_sensor_readings r
    WHERE r.machine_id=c.machine_id
      AND r.sensor_ts < (c.snapshot_date + INTERVAL '1 day')
      AND r.received_ts < (c.snapshot_date + INTERVAL '1 day')
      AND r.sensor_ts >= (c.snapshot_date + INTERVAL '1 day')-INTERVAL '7 day'
  ) se ON true
  WHERE c.snapshot_date >= m.install_date
)
SELECT b.*,
  CASE WHEN EXISTS (
    SELECT 1 FROM staging.stg_maintenance_tickets t
    WHERE t.machine_id=b.machine_id AND t.ticket_type='breakdown'
      AND t.failure_at >= b.snapshot_ts AND t.failure_at < b.snapshot_ts+INTERVAL '7 day'
  ) THEN 1 ELSE 0 END::INTEGER label_fail_7d
FROM base b
WHERE b.features_asof_ts < b.snapshot_ts
"""
def main():
    con=connect()
    try:
        con.execute(SQL)
        n,pos=con.execute(f'SELECT count(*),sum(label_fail_7d) FROM {TRAINING_SET}').fetchone()
        bad=con.execute(f"SELECT count(*) FROM {TRAINING_SET} WHERE features_asof_ts >= snapshot_ts").fetchone()[0]
        print(f'{TRAINING_SET}: {n:,} rows, {pos or 0:,} positive labels; future-feature violations={bad}')
        if not n or bad: raise SystemExit('Training set is empty or contains future information.')
    finally: con.close()
if __name__=='__main__': main()
