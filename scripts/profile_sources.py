"""Lightweight source profile for Report 1. Run after generation: python scripts/profile_sources.py"""
from pathlib import Path
import json,sqlite3
import pandas as pd
ROOT=Path(__file__).resolve().parents[1]; S=ROOT/'data'/'sources'; out=ROOT/'reports'; out.mkdir(exist_ok=True)
rows=[]
with sqlite3.connect(S/'plant.sqlite') as c: machines=pd.read_sql_query('select * from machines',c)
rows.append({'source':'machines','rows':len(machines),'columns':len(machines.columns),'missing_cells':int(machines.isna().sum().sum())})
api=json.loads((S/'api'/'tickets.json').read_text()); tickets=pd.DataFrame(api['tickets'])
rows.append({'source':'maintenance_tickets','rows':len(tickets),'columns':len(tickets.columns),'missing_cells':int(tickets.isna().sum().sum())})
for kind,folder,pattern,reader in [('shift_logs','shift_logs','*',lambda p:pd.read_csv(p) if p.suffix=='.csv' else pd.read_json(p)),('sensor_readings','sensor_events','*.jsonl',lambda p:pd.read_json(p,lines=True))]:
    frames=[]
    for p in sorted((S/folder).glob(pattern)):
        if p.suffix.lower() in ('.csv','.json','.jsonl'): frames.append(reader(p))
    df=pd.concat(frames,ignore_index=True) if frames else pd.DataFrame()
    rows.append({'source':kind,'rows':len(df),'columns':len(df.columns),'missing_cells':int(df.isna().sum().sum()) if len(df) else 0})
report={'team':json.loads((S/'_manifest.json').read_text())['team'],'manifest':json.loads((S/'_manifest.json').read_text()),'sources':rows}
(ROOT/'reports'/'source_profile.json').write_text(json.dumps(report,indent=2)); print(json.dumps(report,indent=2))
if __name__=='__main__': pass
