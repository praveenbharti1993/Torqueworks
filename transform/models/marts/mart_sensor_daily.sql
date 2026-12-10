select date_trunc('day',sensor_ts)::date as sensor_date,machine_id,
 count(*) reading_count,avg(vibration_rms) avg_vibration,max(vibration_rms) max_vibration,
 avg(temperature_c) avg_temperature,max(temperature_c) max_temperature,
 avg(spindle_load_pct) avg_spindle_load,avg(rpm) avg_rpm,
 max(sensor_ts) max_sensor_ts,max(received_ts) max_received_ts
from {{ ref('stg_sensor_readings') }}
group by 1,2
