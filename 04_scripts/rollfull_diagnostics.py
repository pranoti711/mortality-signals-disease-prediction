"""Diagnostics for the full rolling-origin run (05e + 05f + 06).

Run from the project root, once per threshold:
    $env:P3_ROOT = "."
    python 04_scripts\\rollfull_diagnostics.py --tag rollfull_tau080 --label full --tau 0.80

It reads   05_results/tables/oof_predictions_lfo_<tag>.csv
           02_data/processed/model_table_rolling_full_<label>_tau<tau>.csv
           02_data/processed/transitions_rolling_full_<label>.csv
and writes 05_results/tables_rolling/<tag>_diagnostics.json (copy the printed text to me too).
"""
import argparse, json, os
import numpy as np, pandas as pd

ROOT = os.environ.get('P3_ROOT', '.') + '/'
ap = argparse.ArgumentParser()
ap.add_argument('--tag', required=True)
ap.add_argument('--label', default='full')
ap.add_argument('--tau', type=float, default=0.80)
ap.add_argument('--boot', type=int, default=2000)
ap.add_argument('--seed', type=int, default=1)
a = ap.parse_args()

o = pd.read_csv(ROOT + f'05_results/tables/oof_predictions_lfo_{a.tag}.csv', dtype={'fips': str})
w = o.pivot_table(index=['county', 'fips', 'year', 'disease', 'group', 'up'], columns='model', values='p').reset_index()
w_full = w.copy()
n_all, ev_all = len(w), int(w.up.sum())
# strata without both classes cannot contribute to the stratified AUC; drop them (same result, faster)
ok = w.groupby(['year', 'disease']).up.transform(lambda s: (s.sum() > 0) and (s.sum() < len(s)))
w = w[ok].reset_index(drop=True)
strata = w.groupby(['year', 'disease']).up.agg(['sum', 'count'])


def auc(y, s):
    y = np.asarray(y); s = np.asarray(s); p = s[y == 1]; n = s[y == 0]
    r = pd.Series(np.concatenate([p, n])).rank().values[:len(p)]
    return (r.sum() - len(p) * (len(p) + 1) / 2) / (len(p) * len(n)), len(p) * len(n)


def strat(d, m):
    num = den = 0.0
    for _, g in d.groupby(['year', 'disease']):
        if g.up.sum() == 0 or g.up.sum() == len(g):
            continue
        v, k = auc(g.up, g[m]); num += v * k; den += k
    return num / den if den else np.nan


def pooled(d, m): return auc(d.up, d[m])[0]


M = [m for m in 'ABCD' if m in w.columns]
res = {'tag': a.tag, 'tau': a.tau, 'rows': n_all, 'events': ev_all, 'scored_strata': int(len(strata)),
       'single_event_strata': int((strata['sum'] == 1).sum())}
res['auc'] = {m: strat(w, m) for m in M}
res['auc_pooled'] = {m: pooled(w_full, m) for m in M}
res['delta'] = {m: res['auc'][m] - res['auc']['A'] for m in M if m != 'A'}

rng = np.random.default_rng(a.seed)
cs = w.county.unique(); grp = {c: g for c, g in w.groupby('county')}
bs = {m: [] for m in M}
for _ in range(a.boot):
    b = pd.concat([grp[c] for c in rng.choice(cs, len(cs))], ignore_index=True)
    for m in M: bs[m].append(strat(b, m))
bs = {m: np.array(v) for m, v in bs.items()}
res['auc_ci'] = {m: [float(np.nanpercentile(bs[m], 2.5)), float(np.nanpercentile(bs[m], 97.5))] for m in M}
res['delta_ci'] = {}
for m in M:
    if m == 'A': continue
    d = bs[m] - bs['A']
    res['delta_ci'][m] = {'lo': float(np.nanpercentile(d, 2.5)), 'hi': float(np.nanpercentile(d, 97.5)),
                          'se': float(np.nanstd(d)), 'share_le_0': float(np.nanmean(d <= 0))}

# random-score reference
rs = []
for _ in range(2000):
    x = w.copy(); x['R'] = rng.random(len(x)); rs.append(strat(x, 'R') - res['auc']['A'])
rs = np.array(rs)
res['random_score'] = {'mean': float(rs.mean()), 'p2_5': float(np.percentile(rs, 2.5)), 'p97_5': float(np.percentile(rs, 97.5)),
                       'share_ge_obs': {m: float((rs >= res['delta'][m]).mean()) for m in M if m != 'A'},
                       'share_le_obs': {m: float((rs <= res['delta'][m]).mean()) for m in M if m != 'A'}}
# by origin
res['auc_by_origin'] = {int(y): {m: strat(g, m) for m in M} | {'events': int(g.up.sum())} for y, g in w.groupby('year')}
# leave-one-event-out
loe = []
for i in w.index[w.up == 1]:
    x = w.drop(i); loe.append(strat(x, 'B') - strat(x, 'A'))
res['leave_one_event_out_B_minus_A'] = [float(min(loe)), float(max(loe))]
res['events_by_stratum'] = {f'{y}-{d}': int(s) for (y, d), s in strata['sum'].items()}

# label audit
t = pd.read_csv(ROOT + f'02_data/processed/transitions_rolling_full_{a.label}.csv', dtype={'fips': str})
mt = pd.read_csv(ROOT + f'02_data/processed/model_table_rolling_full_{a.label}_tau{a.tau:.2f}.csv', dtype={'fips': str})
t['up_tau'] = ((t.p_rising_local >= a.tau) & (t.p_rising_local_previous < a.tau)).astype(int)
x = mt.merge(t[['fips', 'forecast_origin', 'disease', 'up_tau', 'p_rising_local', 'p_rising_local_previous']],
             left_on=['fips', 'year', 'disease'], right_on=['fips', 'forecast_origin', 'disease'], how='left')
res['model_table_vs_label_file_mismatches'] = int((x.up != x.up_tau).sum())
ev = x[(x.up == 1) & x.year.isin(sorted(w.year.unique()))]
mc_se = float(np.sqrt(a.tau * (1 - a.tau) / 1000))
res['event_margin'] = {'n_events': int(len(ev)), 'within_0.03_of_tau': int((abs(ev.p_rising_local - a.tau) <= 0.03).sum()),
                       'within_2se_of_tau': int((abs(ev.p_rising_local - a.tau) <= 2 * mc_se).sum()), 'mc_se_1000_samples': mc_se}
by_o = mt.groupby('year').up.agg(['sum', 'count']); by_o['rate_pct'] = (100 * by_o['sum'] / by_o['count']).round(2)
res['label_event_rate_by_origin_pct'] = {int(k): float(v) for k, v in by_o['rate_pct'].items()}
res['train_events_before_origin'] = {int(T): int(mt[mt.year <= T - 1].up.sum()) for T in sorted(w.year.unique())}
res['min_detectable_gain_approx'] = float(1.96 * res['delta_ci']['B']['se']) if 'B' in res['delta_ci'] else None

json.dump(res, open(ROOT + f'05_results/tables_rolling/{a.tag}_diagnostics.json', 'w'), indent=1, default=float)
r3 = lambda d: {k: round(v, 3) if isinstance(v, float) else v for k, v in d.items()}
print(f"\n=== {a.tag} (tau {a.tau}) : {ev_all} events in {n_all} rows; {res['scored_strata']} scored strata, {res['single_event_strata']} with one event")
print('Stratified AUC      ', r3(res['auc']))
print('  95% CI            ', {m: [round(v, 3) for v in c] for m, c in res['auc_ci'].items()})
print('Pooled AUC          ', r3(res['auc_pooled']))
print('Delta vs A          ', r3(res['delta']))
print('  CI / SE / P(<=0)  ', {m: r3(c) for m, c in res['delta_ci'].items()})
print('Random-score ref    ', r3({k: v for k, v in res['random_score'].items() if not isinstance(v, dict)}),
      {k: r3(v) for k, v in res['random_score'].items() if isinstance(v, dict)})
print('AUC by origin       ', {y: r3(v) for y, v in res['auc_by_origin'].items()})
print('Leave-one-event-out B-A range', [round(v, 3) for v in res['leave_one_event_out_B_minus_A']])
print('Mismatches model table vs label file:', res['model_table_vs_label_file_mismatches'])
print('Event margins       ', res['event_margin'])
print('Label event rate % by origin (all origins):', res['label_event_rate_by_origin_pct'])
print('Training events before each scored origin :', res['train_events_before_origin'])
print('Approx. detectable gain (1.96 x SE of B-A):', round(res['min_detectable_gain_approx'], 3))
