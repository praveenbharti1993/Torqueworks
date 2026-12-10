with dates as (
 select d::date as snapshot_date, m.machine_id
 from {{ ref('stg_machines') }} m
 cross join generate_series(date '2026-01-01', date '2026-06-30', interval '1 day') g(d)
), shifts as (
 select shift_date,machine_id,sum(coalesce(downtime_minutes,0)) downtime_minutes,
 sum(coalesce(parts_produced,0)) parts_produced,sum(coalesce(parts_rejected,0)) parts_rejected,
 sum(coalesce(run_minutes,0)) run_minutes
 from {{ ref('stg_shift_logs') }} group by 1,2
)
select d.snapshot_date,d.machine_id,m.line,m.machine_type,m.criticality,
 coalesce(s.downtime_minutes,0) downtime_minutes,coalesce(s.parts_produced,0) parts_produced,
 coalesce(s.parts_rejected,0) parts_rejected,coalesce(s.run_minutes,0) run_minutes
from dates d join {{ ref('stg_machines') }} m using(machine_id)
left join shifts s on s.shift_date=d.snapshot_date and s.machine_id=d.machine_id
