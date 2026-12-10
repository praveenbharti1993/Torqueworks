with typed as (
 select event_id,machine_id,
 cast(replace(sensor_ts,'Z','') as timestamp) sensor_ts,
 cast(replace(received_ts,'Z','') as timestamp) received_ts,
 try_cast(vibration_rms as double) vibration_rms,
 try_cast(temperature as double) temperature_raw,
 try_cast(spindle_load_pct as double) spindle_load_pct,
 try_cast(rpm as double) rpm,
 _source_file, cast(replace(_ingested_at,'Z','') as timestamp) ingested_at
 from {{ source('raw','sensor_readings') }}
), normalized as (
 select t.*,
 case when m.temp_sensor_model='TX-200' and t.sensor_ts >= timestamp '2026-03-15 12:00:00'
      then (t.temperature_raw-32.0)*5.0/9.0 else t.temperature_raw end as temperature_c
 from typed t left join {{ ref('stg_machines') }} m using(machine_id)
), ranked as (
 select *, row_number() over(partition by event_id order by received_ts desc, ingested_at desc) rn
 from normalized
)
select * exclude(rn,temperature_raw), temperature_raw from ranked where rn=1
