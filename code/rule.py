import pandas as pd
d=pd.read_csv('../data/sonuclar_v2.csv',sep=';',encoding='utf-8-sig')
k=pd.read_csv('cevap_anahtari.csv')
m=d.merge(k[['no','token','rugpull_label']],on=['no','token'],how='left'); assert m.rugpull_label.notna().all()
print(len(m), m.imzalayan_kurucu_mu.value_counts().to_dict())
def rule(r):
    if r.en_buyuk_cekim_yuzde>=90 and r.imzalayan_kurucu_mu=='EVET': return 'A: kurucu >=90% cekti'
    if r.en_buyuk_cekim_yuzde<50 and r.son_WETH>=0.1: return 'B: buyuk cekim yok'
    return 'C: belirsiz'
m['kural']=m.apply(rule,axis=1)
print(pd.crosstab(m.kural,m.rugpull_label,margins=True))
for t in [50,80,99]:
    a=(m.en_buyuk_cekim_yuzde>=t)&(m.imzalayan_kurucu_mu=='EVET'); print(t,m[a].rugpull_label.value_counts().to_dict())
a=m[m.kural.str.startswith('A')]
print(a.groupby('rugpull_label')[['alis_sayisi','satis_sayisi','tepe_WETH']].median())
# rows needing manual review, without dataset label
c=m[~m.kural.str.startswith(('A','B'))]
miss=k[~k.no.isin(d.no)]
out=pd.concat([c[['no','token','alis_sayisi','satis_sayisi','son_WETH','en_buyuk_cekim_yuzde','imzalayan_kurucu_mu','cekim_islemi']],miss[['no','token']]]).sort_values('no')
out['Karar']='';out['Not']=''
out.to_excel('elle_bakilacaklar.xlsx',index=False)
print(len(c),len(miss),len(out))
sel=m[(~m.kural.str.startswith(('A','B')))|(m.kural.str.startswith('A')&~m.rugpull_label)]
out=pd.concat([sel[['no','token','alis_sayisi','satis_sayisi','son_WETH','en_buyuk_cekim_yuzde','imzalayan_kurucu_mu','cekim_islemi']],miss[['no','token']]]).sort_values('no')
out['Karar']='';out['Not']=''
from openpyxl.styles import PatternFill
from openpyxl.worksheet.datavalidation import DataValidation
with pd.ExcelWriter('elle_bakilacaklar.xlsx',engine='openpyxl') as w:
    out.to_excel(w,index=False); ws=w.sheets['Sheet1']
    dv=DataValidation(type='list',formula1='"Rug pull,Değil,Belirsiz"');ws.add_data_validation(dv);dv.add(f'I2:I{len(out)+1}')
    for r in ws.iter_rows(min_row=2):
        if r[7].value: r[7].hyperlink=r[7].value; r[7].style='Hyperlink'
        r[8].fill=r[9].fill=PatternFill('solid',fgColor='FFF2CC')
    for c,x in zip('ABCDEFGHIJ',[6,46,12,12,12,20,22,50,14,30]): ws.column_dimensions[c].width=x
m.drop(columns='rugpull_label').to_csv('kural_sonuclari.csv',sep=';',index=False,encoding='utf-8-sig')
print('manual',len(out))
