"""Three reproducible out-of-time MLflow experiments and champion promotion."""
from __future__ import annotations
import hashlib,subprocess,warnings,os
os.environ.setdefault('MLFLOW_DISABLE_AGENT_HINT','1'); warnings.filterwarnings('ignore')
import mlflow,mlflow.sklearn
from mlflow.tracking import MlflowClient
from sklearn.impute import SimpleImputer
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.linear_model import LogisticRegression
from sklearn.ensemble import RandomForestClassifier,HistGradientBoostingClassifier
from sklearn.metrics import roc_auc_score,average_precision_score,precision_recall_fscore_support
from src.common import EXPERIMENT,MLFLOW_URI,MODEL_NAME,TRAINING_SET,connect
SEED=42; SPLIT_DATE='2026-05-01'
def git_commit():
    try:return subprocess.run(['git','rev-parse','--short','HEAD'],capture_output=True,text=True,check=True).stdout.strip()
    except Exception:return 'no-git'
def main():
    con=connect(read_only=True)
    try: df=con.execute(f'SELECT * FROM {TRAINING_SET} ORDER BY snapshot_date,machine_id').df()
    finally: con.close()
    if df.empty: raise SystemExit('Training set is empty. Run pipeline.py features first.')
    data_version=hashlib.sha256(df.to_csv(index=False).encode()).hexdigest()[:16]
    excluded={'machine_id','snapshot_date','snapshot_ts','features_asof_ts','label_fail_7d'}
    features=[c for c in df.columns if c not in excluded and df[c].dtype.kind in 'biuf']
    train=df[df.snapshot_date.astype(str)<SPLIT_DATE].copy(); test=df[df.snapshot_date.astype(str)>=SPLIT_DATE].copy()
    ytr=train.label_fail_7d.astype(int); yte=test.label_fail_7d.astype(int)
    if not features or ytr.nunique()<2 or yte.nunique()<2: raise SystemExit(f'Need numeric features and both classes in train/test. train={ytr.value_counts().to_dict()}, test={yte.value_counts().to_dict()}')
    Xtr=train[features]; Xte=test[features]
    experiments=[
      ('logreg-balanced','linear baseline; class weighting addresses rare breakdowns',make_pipeline(SimpleImputer(strategy='median'),StandardScaler(),LogisticRegression(max_iter=2000,class_weight='balanced',random_state=SEED))),
      ('random-forest','nonlinear thresholds and feature interactions improve ranking',make_pipeline(SimpleImputer(strategy='median'),RandomForestClassifier(n_estimators=250,min_samples_leaf=3,max_features='sqrt',class_weight='balanced_subsample',random_state=SEED,n_jobs=-1))),
      ('hist-gradient-boosting','boosted shallow trees capture nonlinear wear patterns',make_pipeline(SimpleImputer(strategy='median'),HistGradientBoostingClassifier(max_iter=180,learning_rate=.08,max_leaf_nodes=15,l2_regularization=1.0,random_state=SEED)))
    ]
    mlflow.set_tracking_uri(MLFLOW_URI); mlflow.set_experiment(EXPERIMENT); client=MlflowClient(tracking_uri=MLFLOW_URI)
    results=[]
    for name,hypothesis,model in experiments:
      with mlflow.start_run(run_name=name) as run:
        mlflow.set_tags({'git_commit':git_commit(),'data_version':data_version,'hypothesis':hypothesis,'split_type':'out_of_time'})
        mlflow.log_params({'model':name,'seed':SEED,'split_date':SPLIT_DATE,'features':','.join(features),'train_rows':len(train),'test_rows':len(test)})
        model.fit(Xtr,ytr); prob=model.predict_proba(Xte)[:,1]
        metrics={'test_roc_auc':float(roc_auc_score(yte,prob)),'test_pr_auc':float(average_precision_score(yte,prob))}
        top_k=max(1,int(len(prob)*0.10 + 0.999999))
        top_indices=prob.argsort()[::-1][:top_k]
        metrics['test_precision_at_top10pct']=float(yte.iloc[top_indices].mean())
        mlflow.log_metrics(metrics)
        info=mlflow.sklearn.log_model(model,artifact_path='model',registered_model_name=MODEL_NAME)
        version=getattr(info,'registered_model_version',None)
        if version is None:
          versions=client.search_model_versions(f"name='{MODEL_NAME}'")
          version=max(versions,key=lambda v:int(v.version)).version
        results.append({'name':name,'run_id':run.info.run_id,'version':str(version),'pr_auc':metrics['test_pr_auc'],'roc_auc':metrics['test_roc_auc']})
        print(name,{k:round(v,4) for k,v in metrics.items()},'registry_version',version)
    best=max(results,key=lambda x:(x['pr_auc'],x['roc_auc']))
    client.set_registered_model_alias(MODEL_NAME,'champion',best['version'])
    print('\nChampion:',best['name'],'version',best['version'],'metrics',best['pr_auc'],best['roc_auc'])
    print('Experiment results:',results)
if __name__=='__main__': main()
