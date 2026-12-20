# 95% bootstrap intervals for ROC-AUC in the two temporal designs (Table 2).
# Resamples structural groups within the test set; one fitted model per method.
import pickle, numpy as np
from sklearn.metrics import roc_auc_score
d, y, g, code, info = pickle.load(open('prep.pkl', 'rb'))
te, o = pickle.load(open('o_temporal_0.pkl', 'rb'))
order = np.argsort(d.ts.values); tr = order[:int(.8 * len(d))]
new = ~np.isin(g[te], g[tr])
rng = np.random.default_rng(1)
def ci(yy, pp, gg, B=1000):
    ug, inv = np.unique(gg, return_inverse=True)
    idx = [np.where(inv == k)[0] for k in range(len(ug))]
    out = []
    for _ in range(B):
        s = np.concatenate([idx[k] for k in rng.integers(0, len(ug), len(ug))])
        if len(set(yy[s])) < 2: continue
        out.append(roc_auc_score(yy[s], pp[s]))
    return np.percentile(out, [2.5, 97.5]).round(3)
for name, mask in [('temporal', np.ones(len(te), bool)), ('unseen', new)]:
    for m, p in o.items():
        print(name, m, round(roc_auc_score(y[te][mask], p[mask]), 3), ci(y[te][mask], p[mask], g[te][mask]))
