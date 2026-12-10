with typed as (
 select cast(shift_date as date) shift_date, shift, machine_id, operator_id,
 try_cast(planned_minutes as integer) planned_minutes, try_cast(run_minutes as integer) run_minutes,
 try_cast(downtime_minutes as integer) downtime_minutes, downtime_reason,
 try_cast(parts_produced as integer) parts_produced, try_cast(parts_rejected as integer) parts_rejected,
 repair_order_ref, try_cast(nullif(replace(repair_order_raised_at,'Z',''),'') as timestamp) repair_order_raised_at,
 _source_file, cast(replace(_ingested_at,'Z','') as timestamp) ingested_at
 from {{ source('raw','shift_logs') }}
), ranked as (
 select *, row_number() over(partition by shift_date,shift,machine_id order by ingested_at desc) rn from typed
)
select * exclude(rn) from ranked where rn=1
