import pandas as pd, numpy as np, json, matplotlib
matplotlib.use('Agg'); import matplotlib.pyplot as plt
exec(open(__import__('os').path.join(__import__('os').path.dirname(__file__),'rolling_diagnostics.py')).read().split("res={}")[0])  # reuse functions
plt.rcParams.update({'font.size':10,'axes.spines.top':False,'axes.spines.right':False,'font.family':'DejaVu Sans'})
col={'A':'#555555','B':'#D55E00','C':'#0072B2','D':'#009E73'}
w=load('v3'); R_=__import__('os').environ.get('P3_ROOT','project3')+'/'
# bootstrap CIs of each model's AUC
rng=np.random.default_rng(11);cs=w.county.unique();grp={c:g for c,g in w.groupby('county')}
bs={m:[] for m in 'ABCD'}
for _ in range(2000):
    b=pd.concat([grp[c] for c in rng.choice(cs,len(cs))],ignore_index=True)
    for m in 'ABCD': bs[m].append(strat(b,m))
ci={m:(np.nanpercentile(bs[m],2.5),np.nanpercentile(bs[m],97.5)) for m in 'ABCD'}
obs={m:strat(w,m) for m in 'ABCD'}
json.dump({'obs':obs,'ci':ci},open(R_+'05_results/tables_rolling/aucci.json','w'),default=float)
# random-score null
rng=np.random.default_rng(7);nulls=[]
for _ in range(2000):
    x=w.copy();x['R']=rng.random(len(x));nulls.append(strat(x,'R')-obs['A'])
nulls=np.array(nulls)
# Fig R1
fig,ax=plt.subplots(1,2,figsize=(10,4.2),gridspec_kw={'width_ratios':[1,1.15]})
for i,m in enumerate('ABCD'):
    ax[0].errorbar(i,obs[m],yerr=[[obs[m]-ci[m][0]],[ci[m][1]-obs[m]]],fmt='o',color=col[m],capsize=4,ms=7)
ax[0].axhline(0.5,color='k',ls='--',lw=1); ax[0].text(3.45,0.505,'chance',ha='right',fontsize=8)
ax[0].set_xticks(range(4));ax[0].set_xticklabels(['A\nhistory','B\n+mortality','C\n+environment','D\n+both']);ax[0].set_ylabel('Stratified AUC (12 events)');ax[0].set_ylim(0.1,0.95)
ax[0].set_title('a  Model AUCs with 95% CI (all include 0.5)',loc='left',fontsize=10)
ax[1].hist(nulls,bins=30,color='#bbbbbb',edgecolor='white')
for m in 'BCD': ax[1].axvline(obs[m]-obs['A'],color=col[m],lw=2,label=f'Model {m}: {obs[m]-obs["A"]:+.3f}')
ax[1].axvline(0.5-obs['A'],color='k',ls=':',lw=1)
ax[1].set_xlabel('ΔAUC versus model A'); ax[1].set_ylabel('Random scores (n=2,000)')
ax[1].set_title('b  Uninformative random scores also "beat" A',loc='left',fontsize=10); ax[1].legend(frameon=False,fontsize=8)
plt.tight_layout(); plt.savefig(R_+'05_results/figures_rolling/R1_baseline_artifact.png',dpi=200); plt.close()
print('random: mean',nulls.mean(),'frac>=B',(nulls>=obs['B']-obs['A']).mean(),'frac>=D',(nulls>=obs['D']-obs['A']).mean(),'frac>=C',(nulls>=obs['C']-obs['A']).mean())
# Fig R2 training starvation
mt=pd.read_csv(R_+'02_data/processed/model_table.csv',dtype={'fips':str})
fr=[int(mt[mt.year<=T-1].up.sum()) for T in (2018,2019,2020)]
rr=[4,7,12]
fig,ax=plt.subplots(figsize=(6.2,3.8)); x=np.arange(3);wd=0.36
ax.bar(x-wd/2,fr,wd,color='#0072B2',label='Frozen leave-future-out (full history)')
ax.bar(x+wd/2,rr,wd,color='#D55E00',label='Rolling-origin rebuild (2017 onward only)')
for i in range(3):
    ax.text(x[i]-wd/2,fr[i]*1.08,str(fr[i]),ha='center',fontsize=8);ax.text(x[i]+wd/2,rr[i]*1.15,str(rr[i]),ha='center',fontsize=8)
ax.set_yscale('log');ax.set_xticks(x);ax.set_xticklabels(['origin 2018','origin 2019','origin 2020']);ax.set_ylabel('Labelled training events (log scale)');ax.legend(frameon=False,fontsize=8,loc='upper left');ax.set_ylim(1,1200)
plt.tight_layout();plt.savefig(R_+'05_results/figures_rolling/R2_training_events.png',dpi=200);plt.close();print(fr)
# Fig R3 threshold margins
m=pd.DataFrame(json.load(open(R_+'05_results/tables_rolling/rob.json'))['margins'])
m['lab']=m.disease.str.replace('Early Syphilis','ES').str.replace('Gonorrhea','Gon').str.replace('Chlamydia','Chl')+' '+m.year_x.astype(str)
m=m.sort_values('p_rising_local')
fig,ax=plt.subplots(figsize=(6.4,4.2))
ax.axvspan(0.80-0.025,0.80+0.025,color='#fde0c5',label='±2 Monte Carlo SE (≈0.025)')
ax.axvline(0.80,color='k',lw=1)
ax.scatter(m.p_rising_local,range(len(m)),color='#D55E00',zorder=3,label='Event year (posterior P of rising trend)')
ax.scatter(m.p_rising_local_previous,range(len(m)),color='#999999',marker='s',zorder=3,label='Prior year')
for i,(a,b) in enumerate(zip(m.p_rising_local_previous,m.p_rising_local)): ax.plot([a,b],[i,i],color='#cccccc',zorder=1)
ax.set_yticks(range(len(m)));ax.set_yticklabels(m.lab,fontsize=8);ax.set_xlabel('Posterior probability of a rising local trend (threshold 0.80)');ax.legend(frameon=False,fontsize=8,loc='lower right')
plt.tight_layout();plt.savefig(R_+'05_results/figures_rolling/R3_threshold_margins.png',dpi=200);plt.close()
print((abs(m.p_rising_local-0.8)<=0.03).sum(),(abs(m.p_rising_local-0.8)<=0.025).sum())
# Fig R4 by origin AUC for A,B,C,D
res=json.load(open(R_+'05_results/tables_rolling/rob.json'));
fig,ax=plt.subplots(figsize=(6.4,3.8))
yrs=[2018,2019,2020];ev=[3,5,4]
for j,mm in enumerate('ABCD'):
    v=[strat(w[w.year==y],mm) for y in yrs]; ax.plot(range(3),v,'o-',color=col[mm],label=f'Model {mm}')
ax.axhline(0.5,color='k',ls='--',lw=1);ax.set_xticks(range(3));ax.set_xticklabels([f'origin {y}\n({e} events)' for y,e in zip(yrs,ev)]);ax.set_ylabel('Stratified AUC');ax.legend(frameon=False,fontsize=8,ncol=2);ax.set_ylim(0.2,0.85)
plt.tight_layout();plt.savefig(R_+'05_results/figures_rolling/R4_auc_by_origin.png',dpi=200);plt.close()
