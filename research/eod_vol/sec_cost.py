"""Real ES costs around the 15:50 / 15:55 bursts, and the 15:50 follow rule re-scored at bid/ask.
ES BID_ASK 1-s bar (TWS): open = time-avg bid, close = time-avg ask, high = max ask, low = min bid within the second.
Fills: 'avg' = buy at time-avg ask / sell at time-avg bid of the entry/exit second; 'worst' = buy at max ask / sell at min bid.
Commission 0.09 pt round trip (~$2.25/side). Rule unchanged from sec_trade.py: imp = ES mid close(15:50:00) - close(15:49:59),
|imp| >= 2.25, follow, enter in second 15:50:05, exit in second 15:54:59. Test = same later half of days."""
import glob, numpy as np, pandas as pd, warnings
warnings.filterwarnings('ignore'); rng = np.random.default_rng(6); COMM = 0.09
full = pd.date_range('15:30:00', '15:59:59', freq='1s').strftime('%H:%M:%S')
B = {}
for f in sorted(glob.glob('sec/ESBID_ASK_*.parquet')):
    x = pd.read_parquet(f); x['ts'] = x.ts.dt.tz_convert('America/New_York')
    B[pd.Timestamp(x.ts.dt.date.iloc[0])] = x.set_index(x.ts.dt.strftime('%H:%M:%S'))[['open', 'high', 'low', 'close']].reindex(full).ffill()
days = sorted(B); print('BID_ASK 天数', len(days), days[0].date(), '..', days[-1].date())
f = lambda col: pd.DataFrame({d: B[d][col] for d in days}).T
bid, ask, mxa, mnb = f('open'), f('close'), f('high'), f('low')
spr = ask - bid
def row(c): return pd.Series({'中位': spr[c].median(), 'p90': spr[c].quantile(.9), 'max': spr[c].max(), '最差成本(max ask-min bid)p90': (mxa[c] - mnb[c]).quantile(.9)})
base = spr.loc[:, '15:30:00':'15:44:59']
print(f'\n平均点差 15:30-15:45: 中位 {base.stack().median():.3f}  p90 {base.stack().quantile(.9):.3f}  (1 tick = 0.25)')
cols = ['15:49:59', '15:50:00', '15:50:01', '15:50:02', '15:50:03', '15:50:05', '15:50:10', '15:54:59', '15:55:00', '15:55:01', '15:59:59']
print(pd.DataFrame({c: row(c) for c in cols}).round(3).to_string())
# re-score
es = pd.read_parquet('sec_es_wide.parquet').sort_index().loc[days]
allD = pd.read_parquet('sec_es_wide.parquet').sort_index().index; te = allD[len(allD) // 2:]
imp = es['15:50:00'] - es['15:49:59']; d = np.sign(imp)
def score(ent, ex, thr=2.25, idx=None, mode='avg'):
    m = imp.abs() >= thr
    if idx is not None: m &= imp.index.isin(idx)
    if mode == 'mid': p = d * (es[ex] - es[ent])
    elif mode == 'avg': p = np.where(d > 0, bid[ex] - ask[ent], bid[ent] - ask[ex]); p = pd.Series(p, index=es.index)
    else: p = pd.Series(np.where(d > 0, mnb[ex] - mxa[ent], mnb[ent] - mxa[ex]), index=es.index)
    return (p - (0 if mode == 'mid' else COMM))[m].dropna()
def ci(x): b = [rng.choice(x.values, len(x)).mean() for _ in range(4000)]; return np.percentile(b, [2.5, 97.5])
print('\n15:50 顺势规则, 净点数/笔 (mid 行减 0.35 为原口径)')
for nm, idx in [('测试期', te), ('全部', None)]:
    for mode in ['mid', 'avg', 'worst']:
        x = score('15:50:05', '15:54:59', idx=idx, mode=mode)
        if mode == 'mid': x = x - 0.35
        lo, hi = ci(x); print(f'  {nm} {mode:<5} n={len(x)}  {x.mean():+.2f} [{lo:+.2f},{hi:+.2f}]  中位 {x.median():+.2f}  胜率 {(x>0).mean():.0%}  ≈ ${50*x.mean():+.0f}/张')
print('\n入场秒 × 成交口径 (全部天数, 出场 15:54:59):')
for ent in ['15:50:01', '15:50:02', '15:50:03', '15:50:05', '15:50:10']:
    print(f'  {ent}: avg {score(ent,"15:54:59").mean():+.2f}   worst {score(ent,"15:54:59",mode="worst").mean():+.2f}')
