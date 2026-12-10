"""Source data quality checks. Errors stop the pipeline; warnings are investigated downstream."""
from __future__ import annotations
import argparse,json,sys
from pathlib import Path
import pandas as pd
from src.common import REPORTS,connect,utcnow

def load_batch(folder):
    shift=[]; sensor=[]
    for f in sorted((folder/'shift_logs').glob('*')):
        if f.suffix.lower()=='.csv': shift.append(pd.read_csv(f,dtype=str))
        elif f.suffix.lower()=='.json': shift.append(pd.read_json(f,dtype=False).astype('string'))
    for f in sorted((folder/'sensor_events').glob('*.jsonl')): sensor.append(pd.read_json(f,lines=True,dtype=False).astype('string'))
    return (pd.concat(shift,ignore_index=True) if shift else pd.DataFrame(),pd.concat(sensor,ignore_index=True) if sensor else pd.DataFrame())
def load_raw(con):
    return con.execute('SELECT * FROM raw.shift_logs').df(),con.execute('SELECT * FROM raw.sensor_readings').df()
def run_rules(shift,sensor,known):
    out=[]
    def rule(i,t,d,mask,severity='error'):
        n=int(pd.Series(mask).fillna(False).sum()); out.append(dict(id=i,table=t,description=d,severity=severity,failing_rows=n,status='pass' if n==0 else ('fail' if severity=='error' else 'warn')))
    if len(shift):
        for c in ['shift_date','shift','machine_id','planned_minutes','run_minutes','downtime_minutes','parts_produced','parts_rejected']:
            if c not in shift: shift[c]=pd.NA
        rule('SH1','shift','machine_id is present and belongs to machine master',shift.machine_id.isna()|~shift.machine_id.isin(known))
        rule('SH2','shift','shift code is A, B or C',~shift['shift'].isin(['A','B','C']))
        nums={c:pd.to_numeric(shift[c],errors='coerce') for c in ['planned_minutes','run_minutes','downtime_minutes','parts_produced','parts_rejected']}
        rule('SH3','shift','required production quantities are numeric',pd.concat([nums[c].isna() for c in ['planned_minutes','run_minutes','parts_produced','parts_rejected']],axis=1).any(axis=1))
        rule('SH3A','shift','optional missing downtime is measured and imputed only in analytics',nums['downtime_minutes'].isna(),'warning')
        rule('SH4','shift','run and downtime minutes are non-negative and do not exceed planned time', (nums['run_minutes']<0)|(nums['downtime_minutes']<0)|(nums['planned_minutes']<=0)|(nums['run_minutes']+nums['downtime_minutes']>nums['planned_minutes']+1))
        rule('SH5','shift','rejected parts do not exceed produced parts',(nums['parts_rejected']<0)|(nums['parts_produced']<0)|(nums['parts_rejected']>nums['parts_produced']))
        rule('SH6','shift','one row per shift date, shift and machine',shift.duplicated(['shift_date','shift','machine_id'],keep=False),'warning')
    if len(sensor):
        for c in ['machine_id','sensor_ts','received_ts','vibration_rms','temperature','spindle_load_pct','rpm']:
            if c not in sensor: sensor[c]=pd.NA
        rule('S2','sensor','machine_id is present and in the machine master',sensor.machine_id.isna()|~sensor.machine_id.isin(known))
        rule('S3','sensor','sensor and received timestamps parse as UTC datetimes',pd.to_datetime(sensor.sensor_ts,utc=True,errors='coerce').isna()|pd.to_datetime(sensor.received_ts,utc=True,errors='coerce').isna())
        ncols=['vibration_rms','temperature','spindle_load_pct','rpm']; nums={c:pd.to_numeric(sensor[c],errors='coerce') for c in ncols}
        rule('S4','sensor','sensor measurements are numeric',pd.concat([v.isna() for v in nums.values()],axis=1).any(axis=1))
        rule('S5','sensor','vibration, temperature and RPM are physically plausible', (nums['vibration_rms']<0)|(nums['temperature']<-50)|(nums['temperature']>500)|(nums['rpm']<0)|(nums['rpm']>10000))
        rule('S6','sensor','spindle load is between 0 and 100 percent',(nums['spindle_load_pct']<0)|(nums['spindle_load_pct']>100))
        lag=(pd.to_datetime(sensor.received_ts,utc=True,errors='coerce')-pd.to_datetime(sensor.sensor_ts,utc=True,errors='coerce')).dt.total_seconds()
        rule('S7','sensor','large negative clock differences are flagged for investigation',lag < -7200,'warning')
        rule('S8','sensor','duplicate event identifiers are flagged for staging deduplication',sensor.event_id.duplicated(keep=False),'warning')
    return out
def main():
    ap=argparse.ArgumentParser(); ap.add_argument('--batch'); args=ap.parse_args(); con=connect(read_only=True)
    known={r[0] for r in con.execute('SELECT machine_id FROM raw.machines').fetchall()}
    if args.batch: shift,sensor=load_batch(Path(args.batch)); name=Path(args.batch).name
    else: shift,sensor=load_raw(con); name='sources'
    con.close(); rules=run_rules(shift,sensor,known); passed=not any(x['status']=='fail' for x in rules)
    REPORTS.mkdir(exist_ok=True); p=REPORTS/f'validation_{name}.json'; p.write_text(json.dumps(dict(dataset=name,checked_at=utcnow(),passed=passed,rules=rules),indent=2))
    for r in rules: print(f"{r['status'].upper():5s} {r['id']:8s} {r['failing_rows']:>8,}  {r['description']}")
    print('PASSED' if passed else 'FAILED',f'-> {p}'); sys.exit(0 if passed else 1)
if __name__=='__main__': main()
