"""Second-level close window 15:30:00-16:00:00 ET (SPX index and ES front month).
Bar ts = bar start; r at second s = close(s) - close(s-1) = move during s..s+1.
1) per-second variance profile, normalised by each day's 15:30-15:45 mean per-second variance (median across days)
2) exact location / duration of the 15:50 and 15:55 bursts
3) does the 15:50 impulse (first N seconds) continue or revert to 15:51 / 15:55 / 15:59:59? (ES and SPX)
4) ES vs SPX lead-lag inside the 15:50:00-15:51:00 burst (cross-correlation of 1-s returns)
5) SPX 15:59:59 vs official close (TWS daily)"""
import glob, os, warnings, numpy as np, pandas as pd
warnings.filterwarnings("ignore")
rng = np.random.default_rng(3)
S = 'sec'
def load(name):
    out = {}
    for f in sorted(glob.glob(f'{S}/{name}_*.parquet')):
        x = pd.read_parquet(f); x['ts'] = x.ts.dt.tz_convert('America/New_York')
        day = x.ts.dt.date.iloc[0]
        g = pd.Series(x.close.values, index=x.ts.dt.strftime('%H:%M:%S'))
        full = pd.date_range('15:30:00', '15:59:59', freq='1s').strftime('%H:%M:%S')
        out[pd.Timestamp(day)] = g.reindex(full).ffill().bfill()
    return pd.DataFrame(out).T
spx, es = load('SPX'), load('ES')
days = spx.index.intersection(es.index); spx, es = spx.loc[days], es.loc[days]
print('days', len(days), days.min().date(), '..', days.max().date())
def prof(px):
    r = np.log(px).diff(axis=1).iloc[:, 1:]; r2 = r ** 2
    base = r2.loc[:, (r2.columns >= '15:30:01') & (r2.columns < '15:45:00')].mean(axis=1)
    return r, r2.div(base, axis=0)
rs, zs = prof(spx); re_, ze = prof(es)
# r column label = end second of the move here (diff), i.e. label s = move (s-1)->s
def show(z, lo, hi, step=1):
    c = z.columns[(z.columns >= lo) & (z.columns <= hi)]
    return z[c].median().iloc[::step].round(1)
print('\n每秒方差 / 当天 15:30-15:45 每秒方差(中位数)  [标签 s = (s-1)->s 的变动]')
print(pd.DataFrame({'SPX': show(zs, '15:49:55', '15:50:20'), 'ES': show(ze, '15:49:55', '15:50:20')}).T.to_string())
print(pd.DataFrame({'SPX': show(zs, '15:54:55', '15:55:15'), 'ES': show(ze, '15:54:55', '15:55:15')}).T.to_string())
def win(z, a, b): return z.loc[:, (z.columns >= a) & (z.columns <= b)].mean(axis=1).median()
print('\n分段平均倍数(中位数)       SPX    ES')
for a, b in [('15:30:01', '15:44:59'), ('15:45:00', '15:49:59'), ('15:50:00', '15:50:05'), ('15:50:06', '15:50:30'),
             ('15:50:31', '15:51:00'), ('15:51:01', '15:54:59'), ('15:55:00', '15:55:05'), ('15:55:06', '15:59:00'), ('15:59:01', '15:59:59')]:
    print(f'  {a}-{b}  {win(zs,a,b):6.2f} {win(ze,a,b):6.2f}')
# 3) impulse continuation
def at(px, t): return np.log(px[t])
def cont(px, nm):
    imp = at(px, '15:50:05') - at(px, '15:49:59')
    rows = []
    for t in ['15:50:30', '15:51:00', '15:52:00', '15:55:00', '15:59:59']:
        after = at(px, t) - at(px, '15:50:05')
        b = np.polyfit(imp, after, 1)[0] if imp.std() > 0 else np.nan
        bb = []
        for _ in range(1000):
            ix = rng.integers(0, len(imp), len(imp)); bb.append(np.polyfit(imp.iloc[ix], after.iloc[ix], 1)[0])
        rows.append(f'{t}: β={b:+.2f} [{np.percentile(bb,2.5):+.2f},{np.percentile(bb,97.5):+.2f}] 同向{(np.sign(imp)==np.sign(after)).mean():.0%}')
    print(f'\n{nm}: 15:49:59→15:50:05 冲击之后的走势 (β>0 延续, <0 回吐)'); [print('  ', r) for r in rows]
cont(spx, 'SPX'); cont(es, 'ES')
# 4) lead-lag in the burst
w = (rs.columns >= '15:50:00') & (rs.columns <= '15:51:00')
a, b = rs.loc[:, w].values.ravel(), re_.loc[:, w].values.ravel()
print('\n15:50:00-15:51:00 SPX 对 ES 的滞后相关 (k>0: ES 领先 k 秒)')
for k in range(-2, 6):
    x = rs.loc[:, w].shift(-k, axis=1) if k else rs.loc[:, w]
    m = ~np.isnan(x.values.ravel())
    print(f'  k={k:+d}  corr={np.corrcoef(x.values.ravel()[m], b[m])[0,1]:+.3f}')
# 5) official close vs 15:59:59
dly = pd.read_parquet(f'{S}/spx_daily.parquet'); dly['date'] = pd.to_datetime(dly.date); dly = dly.set_index('date').close
oc = dly.reindex(days); gap = (oc - spx['15:59:59']).dropna()
print(f'\n官方收盘 - SPX 15:59:59: n={len(gap)}  |差| 中位数 {gap.abs().median():.2f}  p90 {gap.abs().quantile(.9):.2f}  max {gap.abs().max():.2f}')
spx.to_parquet('sec_spx_wide.parquet'); es.to_parquet('sec_es_wide.parquet')
