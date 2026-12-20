import pandas as pd,numpy as np,re,hashlib,json
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.ensemble import RandomForestClassifier,HistGradientBoostingClassifier
from sklearn.decomposition import TruncatedSVD
from sklearn.model_selection import StratifiedKFold,StratifiedGroupKFold
from sklearn.metrics import *
d=pd.read_csv('eslesen_tokenlar.csv')
p=pd.read_csv('RugPull-Prediction-AI/1. Labeling/Pairs_v2.1.csv',low_memory=False)
t={str(a).lower():b for a,b in zip(p['id'],p.createdAtTimestamp)}
d['ts']=pd.to_numeric(d.pair.str.lower().map(t))
KW=set('pragma solidity contract function returns return public private internal external view pure payable constant mapping address uint uint256 uint8 bool string bytes bytes32 require revert assert if else for while modifier event emit constructor interface library is memory storage calldata msg sender value block timestamp this true false owner onlyOwner approve transfer transferFrom balanceOf allowance totalSupply _transfer _approve'.split())
code=[];struct=[]
for f in d.source_path:
    s=open('s/'+f,errors='ignore').read()
    s=re.sub(r'/\*.*?\*/|//[^\n]*',' ',s,flags=re.S)
    s=re.sub(r'"[^"\n]*"|\'[^\'\n]*\'',' STR ',s)
    s=re.sub(r'0x[0-9a-fA-F]{40}',' ADDR ',s)
    code.append(s)
    tk=re.findall(r'[A-Za-z_]\w*|\d+|[^\s\w]',s)
    tk=[x if (x in KW or not (x[0].isalnum() or x[0]=='_')) else ('N' if x[0].isdigit() else 'I') for x in tk]
    struct.append(hashlib.md5(' '.join(tk).encode()).hexdigest())
d['g']=struct; y=d.rugpull_label.astype(int).values
exact=pd.Series([hashlib.md5(' '.join(c.split()).encode()).hexdigest() for c in code])
g=d.g.values
info=dict(n=len(d),pos=int(y.sum()),exact_unique=int(exact.nunique()),struct_unique=int(d.g.nunique()),top10=int(d.g.value_counts().head(10).sum()),
 mixed=int(d.groupby('g').rugpull_label.nunique().gt(1).sum()),tmin=str(pd.to_datetime(d.ts.min(),unit='s')),tmax=str(pd.to_datetime(d.ts.max(),unit='s')))
def run(tr,te):
    v=TfidfVectorizer(token_pattern=r'[A-Za-z_]\w*',ngram_range=(1,2),min_df=5,max_features=10000,sublinear_tf=True,lowercase=False)
    A=v.fit_transform([code[i] for i in tr]);B=v.transform([code[i] for i in te])
    out={}
    out['LR']=LogisticRegression(C=1,class_weight='balanced',max_iter=2000).fit(A,y[tr]).predict_proba(B)[:,1]
    out['RF']=RandomForestClassifier(80,class_weight='balanced_subsample',min_samples_leaf=5,n_jobs=-1,random_state=1).fit(A,y[tr]).predict_proba(B)[:,1]
    sv=TruncatedSVD(80,random_state=1);A2=sv.fit_transform(A);B2=sv.transform(B)
    out['GB']=HistGradientBoostingClassifier(class_weight='balanced',random_state=1,max_iter=100).fit(A2,y[tr]).predict_proba(B2)[:,1]
    return out
def met(yy,pr):
    h=(pr>=.5).astype(int);tn,fp,fn,tp=confusion_matrix(yy,h,labels=[0,1]).ravel()
    return dict(auc=roc_auc_score(yy,pr),ap_normal=average_precision_score(1-yy,1-pr),mcc=matthews_corrcoef(yy,h),bacc=balanced_accuracy_score(yy,h),rec=tp/(tp+fn),spec=tn/(tn+fp))

import sys,pickle
pickle.dump((d,y,g,code,info),open('prep.pkl','wb'))
