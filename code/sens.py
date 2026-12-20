import pickle,pandas as pd,numpy as np
from sklearn.metrics import roc_auc_score
exec(open('rule.py').read().split("# rows needing")[0].replace('print(','(lambda *a,**k:None)(').split('for t in')[0])
d,y,g,code,info=pickle.load(open('prep.pkl','rb'))
oof={k:np.zeros(len(d)) for k in ['LR','RF','GB']}
for f in range(5):
    te,o=pickle.load(open(f'o_grouped_{f}.pkl','rb'))
    for k in oof: oof[k][te]=o[k]
ix={t:i for i,t in enumerate(d.token)}
i=np.array([ix[t] for t in m.token]); L=m.kural.str[0].values; ds=m.rugpull_label.astype(int).values
rule=np.where(L=='A',1,0)
sc={'veri seti etiketi (180)':(np.ones(180,bool),ds),
    'veri seti etiketi (A+B)':(L!='C',ds),
    'kural etiketi (A+B)':(L!='C',rule),
    'celisen vakalar cikarilmis':((L!='C')&~((L=='A')&(ds==0)),ds)}
for n,(mask,lab) in sc.items():
    print(n,mask.sum(),int(lab[mask].sum()),{k:round(roc_auc_score(lab[mask],p[i][mask]),3) for k,p in oof.items()})
rng=np.random.default_rng(1)
for n,(mask,lab) in sc.items():
    x=np.where(mask)[0]
    for k,p in oof.items():
        b=[roc_auc_score(lab[s],p[i][s]) for s in (rng.choice(x,len(x)) for _ in range(2000))]
        print(n,k,np.percentile(b,[2.5,97.5]).round(3))
d_=[]
x=np.where(L!='C')[0]
for k,p in oof.items():
    b=[roc_auc_score(ds[s],p[i][s])-roc_auc_score(rule[s],p[i][s]) for s in (rng.choice(x,len(x)) for _ in range(2000))]
    print('diff',k,np.percentile(b,[2.5,97.5]).round(3))
