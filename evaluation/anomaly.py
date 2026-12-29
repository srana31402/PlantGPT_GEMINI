import numpy as np
from sklearn.ensemble import IsolationForest
from sklearn.metrics import classification_report,confusion_matrix

def number(value):
    try:
        val=float(value)
        return val if np.isfinite(val) else np.nan
    except (ValueError,TypeError): return np.nan

def analyze(training,test,features,label=None,contamination=.05):
    if len(training)<20: raise ValueError("At least 20 training rows are required.")
    if not features or len(features)>50: raise ValueError("Select 1–50 numeric sensor features.")
    if len(set(features))!=len(features): raise ValueError("Duplicate sensor features.")
    for f in features:
        if any(t in f.lower() for t in ("label","target","fault","diagnos","class","anomaly","timestamp","experiment","time","date","identifier")) or f.lower() in {"id","index","row"} or f==label:
            raise ValueError(f"Excluded label/identifier/time feature: {f}")
        if f not in training[0] or f not in test[0]: raise ValueError(f"Missing column: {f}")
    X=np.array([[number(row.get(f)) for f in features] for row in training])
    Y=np.array([[number(row.get(f)) for f in features] for row in test])
    if np.any(np.sum(np.isfinite(X),axis=0)<10): raise ValueError("Every selected feature needs at least 10 finite training values.")
    if np.any(np.sum(np.isfinite(Y),axis=0)==0): raise ValueError("Selected test feature is entirely missing/non-numeric.")
    med=np.nanmedian(X,axis=0)
    X=np.where(np.isfinite(X),X,med)
    missing=~np.isfinite(Y)
    Y=np.where(missing,med,Y)
    scale=np.std(X,axis=0)
    scale=np.where(scale>1e-12,scale,1.)
    model=IsolationForest(n_estimators=100,contamination=contamination,random_state=42,n_jobs=1)
    model.fit(X)
    pred=(model.predict(Y)==-1).astype(int)
    scores=-model.decision_function(Y)
    result=[]
    for i,(row,flag,score) in enumerate(zip(Y,pred,scores)):
        z=np.abs((row-med)/scale)
        index=np.argsort(-z)[:3]
        result.append({"row":i+2,"flag":"review" if flag else "typical","score":round(float(score),6),"missing":int(missing[i].sum()),"deviations":[{"sensor":features[j],"value":float(row[j]),"training_median":float(med[j]),"deviation":round(float(z[j]),3)} for j in index if not missing[i,j]]})
    metrics=None
    if label:
        if label not in test[0]: raise ValueError("Label column missing from test.")
        normal={"0","0.0","normal","false","healthy","no"}
        fault={"1","1.0","anomaly","abnormal","fault","true","yes"}
        valid=[(i,0 if str(row.get(label,"")).strip().lower() in normal else 1) for i,row in enumerate(test) if str(row.get(label,"")).strip().lower() in normal|fault]
        if valid:
            idx,y=zip(*valid)
            metrics={"evaluated_rows":len(y),"excluded_rows":len(test)-len(y),"report":classification_report(y,pred[list(idx)],labels=[0,1],target_names=["normal","fault"],output_dict=True,zero_division=0),"confusion_matrix":confusion_matrix(y,pred[list(idx)],labels=[0,1]).tolist()}
    return {"training_rows":len(training),"test_rows":len(test),"review_count":int(pred.sum()),"rows":result,"metrics":metrics,"note":"Unsupervised statistical flags, not confirmed faults. Deviations are descriptive, not feature attributions or operating limits."}
