exec(open('fold.py').read().split("import sys,pickle,time")[0])
import pickle,json
d,y,g,code,info=pickle.load(open('prep.pkl','rb'))
exec(open('metrics.py').read())
res={'info':info};rng=np.random.default_rng(1)
ug,inv=np.unique(g,return_inverse=True);idx=[[] for _ in ug]
for i,k in enumerate(inv): idx[k].append(i)
for n in ['random','grouped']:
    oof={m:np.zeros(len(d)) for m in ['LR','RF','GB']}
    for f in range(5):
        te,o=pickle.load(open(f'o_{n}_{f}.pkl','rb'))
        for m in oof: oof[m][te]=o[m]
    res[n]={m:met(y,p) for m,p in oof.items()}
    for m,p in oof.items():
        b=[]
        for _ in range(1000):
            s=np.concatenate([idx[k] for k in rng.integers(0,len(ug),len(ug))]);b.append(roc_auc_score(y[s],p[s]))
        res[n][m]['ci']=list(np.percentile(b,[2.5,97.5]))
te,o=pickle.load(open('o_temporal_0.pkl','rb'))
order=np.argsort(d.ts.values);tr=order[:int(.8*len(d))]
new=~np.isin(g[te],g[tr])
res['temporal']={m:met(y[te],p) for m,p in o.items()}
res['unseen']={m:met(y[te][new],p[new]) for m,p in o.items()}
res['t']=[len(tr),len(te),int(y[te].sum()),int(new.sum()),int(y[te][new].sum()),str(pd.to_datetime(d.ts.values[te].min(),unit='s'))]
for k,v in res.items(): print(k,json.dumps(v,default=lambda x:float(x)))
