import pandas as pd,numpy as np,re,hashlib,json
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.ensemble import RandomForestClassifier,HistGradientBoostingClassifier
from sklearn.decomposition import TruncatedSVD
from sklearn.model_selection import StratifiedKFold,StratifiedGroupKFold
from sklearn.metrics import *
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

import sys,pickle,time
d,y,g,code,info=pickle.load(open('prep.pkl','rb'))
k=sys.argv[1];f=int(sys.argv[2])
if k=='temporal':
    o=np.argsort(d.ts.values);c=int(.8*len(d));tr,te=o[:c],o[c:]
else:
    cv=StratifiedKFold(5,shuffle=True,random_state=1) if k=='random' else StratifiedGroupKFold(5,shuffle=True,random_state=1)
    tr,te=list(cv.split(d,y,g if k=='grouped' else None))[f]
pickle.dump((te,run(tr,te)),open(f'o_{k}_{f}.pkl','wb'));print(k,f,flush=True)
