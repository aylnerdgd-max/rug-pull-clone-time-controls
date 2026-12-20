exec(open('agg.py').read().split("res={'info'")[0])
import numpy as np
def M(yy,p):
    return f"{met(yy,p)['ap_normal']:.3f} {met(yy,p)['mcc']:.3f} {met(yy,p)['rec']:.3f} {met(yy,p)['spec']:.3f}"
oof={}
for n in ['random','grouped']:
    o_={m:np.zeros(len(d)) for m in ['LR','RF','GB']}
    for f in range(5):
        te,o=pickle.load(open(f'o_{n}_{f}.pkl','rb'))
        for m in o_:o_[m][te]=o[m]
    for m in o_: print(n,m,M(y,o_[m]))
te,o=pickle.load(open('o_temporal_0.pkl','rb'))
order=np.argsort(d.ts.values);tr=order[:int(.8*len(d))];new=~np.isin(g[te],g[tr])
for m,p in o.items(): print('temporal',m,M(y[te],p)); print('unseen',m,M(y[te][new],p[new]))
s=d.g.value_counts(); print('singletons',(s==1).sum(),'median',s.median(),'max',s.max(),'groups>=10',(s>=10).sum(),int(s[s>=10].sum()))
