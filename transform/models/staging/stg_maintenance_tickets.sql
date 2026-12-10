with typed as (
 select ticket_id,machine_id,ticket_type,
 cast(replace(reported_at,'Z','') as timestamp) reported_at,
 try_cast(nullif(replace(failure_at,'Z',''),'') as timestamp) failure_at,
 status,try_cast(nullif(replace(closed_at,'Z',''),'') as timestamp) closed_at,
 technician,notes,cast(replace(updated_at,'Z','') as timestamp) updated_at
 from {{ source('raw','maintenance_tickets') }}
), ranked as (
 select *, row_number() over(partition by ticket_id order by updated_at desc) rn from typed
)
select * exclude(rn) from ranked where rn=1
