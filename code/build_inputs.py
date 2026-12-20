# Builds the two local input files that contain dataset labels.
# The labels are not redistributed in this repository: they are joined here from the
# original label repository (Kang, 2021), file Dataset_v1.9.csv (columns: id, Label).
import pandas as pd

m = pd.read_csv('../data/matched_tokens.csv')                       # pair, token, source_path
lab = pd.read_csv('RugPull-Prediction-AI/Dataset_v1.9.csv', usecols=['id', 'Label'])
lab['id'] = lab['id'].str.lower()
out = m.merge(lab, left_on=m['pair'].str.lower(), right_on='id', how='left')
assert out['Label'].notna().all(), 'some pairs have no label in Dataset_v1.9.csv'
out['rugpull_label'] = out['Label'].astype(int)
out[['pair', 'token', 'rugpull_label', 'source_path']].to_csv('eslesen_tokenlar.csv', index=False)
print('eslesen_tokenlar.csv:', len(out), 'tokens;', int(out.rugpull_label.sum()), 'labelled as rug pulls')

# dataset labels of the 180 tokens with on-chain evidence (used by rule.py and sens.py)
s = pd.read_csv('../data/sonuclar_v2.csv', sep=';', encoding='utf-8-sig')[['no', 'token']]
s['_t'] = s['token'].str.lower(); out['_t'] = out['token'].str.lower()
k = s.merge(out[['_t', 'pair', 'rugpull_label']], on='_t', how='left').drop(columns='_t')
assert k['rugpull_label'].notna().all()
k[['no', 'token', 'pair', 'rugpull_label']].to_csv('cevap_anahtari.csv', index=False)
print('cevap_anahtari.csv:', len(k), 'tokens')
