"""Incremental, idempotent ingestion for the four TorqueWorks source systems."""
from __future__ import annotations
import json, sqlite3, time
from pathlib import Path
import pandas as pd
import requests
from src.common import API_URL, ROOT, SOURCES, connect, utcnow


def ensure_schema(con):
    con.execute("CREATE SCHEMA IF NOT EXISTS raw")
    con.execute("CREATE TABLE IF NOT EXISTS raw._ingest_state(source VARCHAR PRIMARY KEY, watermark VARCHAR, updated_at VARCHAR)")
    con.execute("CREATE TABLE IF NOT EXISTS raw._ingested_files(source_file VARCHAR PRIMARY KEY, file_size BIGINT, modified_ns BIGINT, ingested_at VARCHAR)")

def get_watermark(con, source):
    r=con.execute("SELECT watermark FROM raw._ingest_state WHERE source=?",[source]).fetchone(); return r[0] if r else None

def set_watermark(con, source, value):
    con.execute("INSERT OR REPLACE INTO raw._ingest_state VALUES (?,?,?)",[source,value,utcnow()])

def _table_exists(con, table):
    return con.execute("SELECT count(*) FROM information_schema.tables WHERE table_schema='raw' AND table_name=?",[table]).fetchone()[0]>0

def ingest_machines(con):
    con.execute("""CREATE TABLE IF NOT EXISTS raw.machines(machine_id VARCHAR PRIMARY KEY,line VARCHAR,machine_type VARCHAR,model VARCHAR,install_date VARCHAR,criticality VARCHAR,temp_sensor_model VARCHAR,created_at VARCHAR,updated_at VARCHAR,_ingested_at VARCHAR)""")
    since=get_watermark(con,'machines') or '1900-01-01T00:00:00Z'
    with sqlite3.connect(SOURCES/'plant.sqlite') as src:
        df=pd.read_sql_query('SELECT * FROM machines WHERE updated_at > ? ORDER BY updated_at',src,params=[since])
    if len(df):
        df['_ingested_at']=utcnow(); con.register('incoming_machines',df)
        con.execute('INSERT OR REPLACE INTO raw.machines SELECT * FROM incoming_machines'); con.unregister('incoming_machines')
        set_watermark(con,'machines',str(df.updated_at.max()))
    print(f'machines: {len(df)} new or changed rows')

def _request_page(params):
    last=None
    for attempt in range(6):
        try:
            r=requests.get(API_URL+'/tickets',params=params,timeout=15)
            if r.status_code==503: raise requests.HTTPError('503 temporary API failure')
            r.raise_for_status(); return r.json()
        except (requests.RequestException, ValueError) as e:
            last=e
            if attempt==5: raise
            time.sleep(min(2**attempt,8))
    raise RuntimeError(str(last))

def ingest_tickets(con):
    con.execute("""CREATE TABLE IF NOT EXISTS raw.maintenance_tickets(ticket_id VARCHAR PRIMARY KEY,machine_id VARCHAR,ticket_type VARCHAR,reported_at VARCHAR,failure_at VARCHAR,status VARCHAR,closed_at VARCHAR,technician VARCHAR,notes VARCHAR,updated_at VARCHAR,_ingested_at VARCHAR)""")
    since=get_watermark(con,'tickets') or '1900-01-01T00:00:00Z'; page=1; rows=[]; max_updated=since
    # One-second overlap prevents records sharing the last watermark timestamp from being skipped.
    query_since=since if since.startswith('1900-') else (pd.Timestamp(since)-pd.Timedelta(seconds=1)).strftime('%Y-%m-%dT%H:%M:%SZ')
    while True:
        doc=_request_page({'updated_since':query_since,'page':page,'page_size':200})
        rows.extend(doc.get('data',[]))
        if doc.get('next_page') is None: break
        page=doc['next_page']
    if rows:
        df=pd.DataFrame(rows)
        # API v2 renamed two fields. Normalize them at the ingestion boundary so raw history
        # has one stable canonical schema across vendor versions.
        if 'machine_id' not in df and 'asset_id' in df: df['machine_id']=df['asset_id']
        if 'reported_at' not in df and 'reported_ts' in df: df['reported_at']=df['reported_ts']
        # Keep the canonical columns irrespective of optional vendor fields.
        cols=['ticket_id','machine_id','ticket_type','reported_at','failure_at','status','closed_at','technician','notes','updated_at']
        for c in cols:
            if c not in df: df[c]=None
        df=df[cols]; max_updated=str(df.updated_at.max()); df['_ingested_at']=utcnow()
        con.register('incoming_tickets',df); con.execute('INSERT OR REPLACE INTO raw.maintenance_tickets SELECT * FROM incoming_tickets'); con.unregister('incoming_tickets')
        set_watermark(con,'tickets',max_updated)
    print(f'tickets: {len(rows)} new or changed rows')

def _file_seen(con, path):
    st=path.stat(); key=str(path.relative_to(ROOT)).replace('\\','/')
    row=con.execute('SELECT file_size,modified_ns FROM raw._ingested_files WHERE source_file=?',[key]).fetchone()
    return row==(st.st_size,st.st_mtime_ns)

def _mark_file(con,path):
    st=path.stat(); key=str(path.relative_to(ROOT)).replace('\\','/')
    con.execute('INSERT OR REPLACE INTO raw._ingested_files VALUES (?,?,?,?)',[key,st.st_size,st.st_mtime_ns,utcnow()])

def ingest_shift_logs(con):
    con.execute("""CREATE TABLE IF NOT EXISTS raw.shift_logs(shift_date VARCHAR,shift VARCHAR,machine_id VARCHAR,operator_id VARCHAR,planned_minutes VARCHAR,run_minutes VARCHAR,downtime_minutes VARCHAR,downtime_reason VARCHAR,parts_produced VARCHAR,parts_rejected VARCHAR,repair_order_ref VARCHAR,repair_order_raised_at VARCHAR,_source_file VARCHAR,_ingested_at VARCHAR,PRIMARY KEY(shift_date,shift,machine_id))""")
    count=0
    for path in sorted(list((SOURCES/'shift_logs').glob('*.csv'))+list((SOURCES/'shift_logs').glob('*.json'))):
        if _file_seen(con,path): continue
        df=pd.read_csv(path,dtype=str) if path.suffix=='.csv' else pd.read_json(path,dtype=False).astype('string')
        df=df.drop(columns=['_end'],errors='ignore')
        for c in ['shift_date','shift','machine_id','operator_id','planned_minutes','run_minutes','downtime_minutes','downtime_reason','parts_produced','parts_rejected','repair_order_ref','repair_order_raised_at']:
            if c not in df: df[c]=None
        df=df[['shift_date','shift','machine_id','operator_id','planned_minutes','run_minutes','downtime_minutes','downtime_reason','parts_produced','parts_rejected','repair_order_ref','repair_order_raised_at']]
        df['_source_file']=str(path.relative_to(ROOT)).replace('\\','/'); df['_ingested_at']=utcnow()
        con.register('incoming_shifts',df); con.execute('INSERT OR REPLACE INTO raw.shift_logs SELECT * FROM incoming_shifts'); con.unregister('incoming_shifts')
        _mark_file(con,path); count+=len(df)
    print(f'shift_logs: {count} new or changed rows')

def ingest_sensor_readings(con):
    con.execute("""CREATE TABLE IF NOT EXISTS raw.sensor_readings(event_id VARCHAR,machine_id VARCHAR,sensor_ts VARCHAR,received_ts VARCHAR,vibration_rms VARCHAR,temperature VARCHAR,spindle_load_pct VARCHAR,rpm VARCHAR,_source_file VARCHAR,_ingested_at VARCHAR)""")
    count=0
    for path in sorted((SOURCES/'sensor_events').glob('*.jsonl')):
        if _file_seen(con,path): continue
        if path.stat().st_size==0: _mark_file(con,path); continue
        df=pd.read_json(path,lines=True,dtype=False)
        for c in ['event_id','machine_id','sensor_ts','received_ts','vibration_rms','temperature','spindle_load_pct','rpm']:
            if c not in df: df[c]=None
        df=df[['event_id','machine_id','sensor_ts','received_ts','vibration_rms','temperature','spindle_load_pct','rpm']].astype('string')
        df['_source_file']=str(path.relative_to(ROOT)).replace('\\','/'); df['_ingested_at']=utcnow()
        con.register('incoming_sensors',df); con.execute('INSERT INTO raw.sensor_readings SELECT * FROM incoming_sensors'); con.unregister('incoming_sensors')
        _mark_file(con,path); count+=len(df)
    print(f'sensor_readings: {count} new delivered rows')

def main():
    if not (SOURCES/'plant.sqlite').exists(): raise SystemExit('Sources not found. Run python pipeline.py generate first.')
    from generator.mockapi import make_server
    con=connect(); ensure_schema(con)
    server=None
    try:
        try:
            server=make_server(ROOT,flaky=True); import threading; threading.Thread(target=server.serve_forever,daemon=True).start()
        except OSError:
            # A separately launched `python pipeline.py api` is also supported.
            pass
        ingest_machines(con); ingest_tickets(con); ingest_shift_logs(con); ingest_sensor_readings(con)
        for t in ['raw.machines','raw.maintenance_tickets','raw.shift_logs','raw.sensor_readings']:
            print(f'  {t:28s} {con.execute(f"SELECT count(*) FROM {t}").fetchone()[0]:>9,} rows')
    finally:
        if server: server.shutdown(); server.server_close()
        con.close()
if __name__=='__main__': main()
