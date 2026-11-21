import pandas as pd, numpy as np, json
R=__import__('os').environ.get('P3_ROOT','project3')+'/'
def load(v):
    o=pd.read_csv(R+f'05_results/tables/oof_predictions_lfo_rolling_corrected_{v}.csv',dtype={'fips':str})
    return o.pivot_table(index=['county','fips','year','disease','group','up'],columns='model',values='p').reset_index()
def auc(y,s):
    y=np.asarray(y);s=np.asarray(s);p=s[y==1];n=s[y==0]
    if len(p)==0 or len(n)==0: return None
    r=pd.Series(np.concatenate([p,n])).rank().values[:len(p)]
    return (r.sum()-len(p)*(len(p)+1)/2)/(len(p)*len(n)), len(p)*len(n)
def strat(w,m):
    num=den=0
    for _,g in w.groupby(['year','disease']):
        a=auc(g.up,g[m])
        if a: num+=a[0]*a[1];den+=a[1]
    return num/den if den else np.nan
def boot(w,B=2000,seed=1,ms=('B','C','D')):
    rng=np.random.default_rng(seed);cs=w.county.unique();grp={c:g for c,g in w.groupby('county')}
    out={m:[] for m in ms}
    for _ in range(B):
        b=pd.concat([grp[c] for c in rng.choice(cs,len(cs))],ignore_index=True)
        a=strat(b,'A')
        if np.isnan(a): continue
        for m in ms:
            out[m].append(strat(b,m)-a)
    return {m:(np.percentile(v,2.5),np.percentile(v,97.5),len(v),np.mean(np.array(v)<=0)) for m,v in out.items()}
res={}
for v in ('v2','v3'):
    w=load(v); res[v]={'obs':{m:strat(w,m) for m in 'ABCD'}}
    res[v]['delta']={m:strat(w,m)-strat(w,'A') for m in 'BCD'}
    res[v]['boot']=boot(w)
    res[v]['events']=int(w.up.sum()); res[v]['n']=len(w)
w=load('v3')
# per-year / leave-one-event-out
loo=[]
ev=w[w.up==1].index
for i in ev:
    x=w.drop(i); loo.append((w.loc[i,'county'],w.loc[i,'year'],w.loc[i,'disease'],strat(x,'B')-strat(x,'A'),strat(x,'D')-strat(x,'A')))
res['loeo']=loo
# leave-one-county-out (counties with events)
lcc=[]
for c in w[w.up==1].county.unique():
    x=w[w.county!=c]; lcc.append((c,strat(x,'B')-strat(x,'A')))
res['lcco']=lcc
# random-score null: permute B scores within strata? ΔAUC of random score vs A
rng=np.random.default_rng(7)
nulls=[]
for _ in range(2000):
    x=w.copy(); x['R']=rng.random(len(x)); nulls.append(strat(x,'R')-strat(x,'A'))
res['random_score_delta']=dict(mean=float(np.mean(nulls)),p95=float(np.percentile(nulls,95)),p975=float(np.percentile(nulls,97.5)),frac_ge_B=float(np.mean(np.array(nulls)>=strat(w,'B')-strat(w,'A'))))
# v3 AUC of B vs 0.5 : bootstrap CI of B itself
rng=np.random.default_rng(3);cs=w.county.unique();grp={c:g for c,g in w.groupby('county')}
bb=[]
for _ in range(2000):
    b=pd.concat([grp[c] for c in rng.choice(cs,len(cs))],ignore_index=True);bb.append(strat(b,'B'))
res['B_auc_ci']=(float(np.nanpercentile(bb,2.5)),float(np.nanpercentile(bb,97.5)))
# by-year v2
w2=load('v2'); res['v2_by_year']={int(y):{m:strat(g,m) for m in 'ABCD'}|{'events':int(g.up.sum())} for y,g in w2.groupby('year')}
# single-event strata count in v3
cnt=w[w.up==1].groupby(['year','disease']).size()
res['strata_events']={f'{a}-{b}':int(c) for (a,b),c in cnt.items()}
# event threshold margins
t=pd.read_csv(R+'02_data/processed/transitions_rolling_lfo.csv',dtype={'fips':str})
e=w[w.up==1][['fips','year','disease']].merge(t,left_on=['fips','year','disease'],right_on=['fips','forecast_origin','disease'],how='left')
res['margins']=e[['fips','year_x','disease','p_rising_local','p_rising_local_previous']].round(3).to_dict('records')
json.dump(res,open(R+'05_results/tables_rolling/rob.json','w'),default=float,indent=1)
print(json.dumps({k:res[k] for k in ('v2','v3')},default=float,indent=1))
print('LOEO',[(a,b,c,round(d,3),round(e,3)) for a,b,c,d,e in loo])
print('LCCO',[(a,round(b,3)) for a,b in lcc])
print(res['random_score_delta'],res['B_auc_ci'],res['v2_by_year'],res['strata_events'])
print(pd.DataFrame(res['margins']))
