"""Compare CSV, JSONL and Parquet size/read time for one identical tabular sample.

Usage: python scripts/format_benchmark.py data/sources/shift_logs/shift_2026-01-01.csv
Requires pyarrow (included in requirements.txt). Results are written to reports/format_benchmark.csv.
"""
from __future__ import annotations
import argparse,time
from pathlib import Path
import pandas as pd

def timed(fn):
    t=time.perf_counter(); value=fn(); return value,time.perf_counter()-t

def main():
    ap=argparse.ArgumentParser(); ap.add_argument('input',help='CSV or JSON file used as the common benchmark dataset'); ap.add_argument('--output',default='reports/format_benchmark.csv'); a=ap.parse_args()
    src=Path(a.input)
    if src.suffix.lower()=='.csv': df=pd.read_csv(src)
    elif src.suffix.lower()=='.json': df=pd.read_json(src)
    else: raise SystemExit('Choose one CSV or JSON input file.')
    out=Path('reports/format_benchmark_files'); out.mkdir(parents=True,exist_ok=True)
    writers={'CSV':lambda p:df.to_csv(p,index=False),'JSONL':lambda p:df.to_json(p,orient='records',lines=True),'Parquet':lambda p:df.to_parquet(p,index=False)}
    readers={'CSV':pd.read_csv,'JSONL':lambda p:pd.read_json(p,lines=True),'Parquet':pd.read_parquet}
    rows=[]
    for fmt,writer in writers.items():
        p=out/('sample.'+{'CSV':'csv','JSONL':'jsonl','Parquet':'parquet'}[fmt]); _,wt=timed(lambda:writer(p)); loaded,rt=timed(lambda:readers[fmt](p))
        rows.append({'format':fmt,'rows':len(loaded),'columns':len(loaded.columns),'size_bytes':p.stat().st_size,'write_seconds':round(wt,6),'read_seconds':round(rt,6)})
    result=pd.DataFrame(rows); Path(a.output).parent.mkdir(parents=True,exist_ok=True); result.to_csv(a.output,index=False); print(result.to_string(index=False)); print('Saved',a.output)
if __name__=='__main__': main()
