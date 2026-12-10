"""Prefect orchestration with retryable tasks, a daily deployment and date-range backfill."""
import argparse,subprocess,sys
from pathlib import Path
from prefect import flow,task
ROOT=Path(__file__).resolve().parents[1]
@task(retries=3,retry_delay_seconds=10,log_prints=True)
def step(name:str):
    subprocess.run([sys.executable,'pipeline.py',name],cwd=ROOT,check=True)
@flow(name='torqueworks-daily',log_prints=True)
def daily():
    for name in ['ingest','validate','transform','features','train']:
        step(name)
@flow(name='torqueworks-backfill',log_prints=True)
def backfill(start_date:str,end_date:str):
    """Re-run downstream materializations after corrected/late source files are ingested.

    The date range is recorded in logs for audit; dbt/features are rebuilt from all available
    source history so corrections propagate consistently rather than leaving stale aggregates.
    """
    print(f'Backfill requested for {start_date} through {end_date}; rebuilding full dependent models.')
    for name in ['ingest','validate','transform','features','train']:
        step(name)
if __name__=='__main__':
    p=argparse.ArgumentParser(); p.add_argument('--serve',action='store_true'); p.add_argument('--backfill',nargs=2,metavar=('START','END')); a=p.parse_args()
    if a.backfill: backfill(a.backfill[0],a.backfill[1])
    elif a.serve: daily.serve(name='torqueworks-daily-2am-utc',cron='0 2 * * *')
    else: daily()
