"""What makes a day's tail (15:45->official close) big, relative to that day's own midday volatility?
y = log( sum r^2 over 15:45->close / (15 * mean midday r^2 per minute, 10:30-15:00) ).
OLS, CIs from month-block bootstrap (1000 draws). Separate 2022-05+ model adds 0DTE gamma (gex_daily, known pre-open)."""
import numpy as np, pandas as pd
rng = np.random.default_rng(1)
m = pd.read_parquet('minret.parquet'); px = pd.read_parquet('minpx.parquet')
p = pd.read_parquet('panel_clean.parquet').set_index('date')
r2 = m ** 2
mid = r2[[c for c in m.columns if '10:30' < c <= '15:00']].mean(axis=1)
tailc = [c for c in m.columns if c > '15:45']          # 15:45->15:46 ... AUC
d = pd.DataFrame(index=m.index)
d['y'] = np.log(r2[tailc].sum(axis=1) / (len(tailc) * mid))
d['y_imb'] = np.log(r2['15:51'] / mid + 1e-3); d['y_auc'] = np.log(r2['AUC'] / mid + 1e-3)
sig = np.sqrt(mid * 375)
d['move_z'] = (np.log(px['15:45'] / px['09:31']) / sig).abs()      # day's move in own-sigma units
d['move_pct'] = np.log(px['15:45'] / px['09:31']).abs() * 100
d['pre_x'] = np.log(r2[[c for c in m.columns if '15:15' < c <= '15:45']].mean(axis=1) / mid)  # pre-tail activity
dt = d.index.to_series()
d['friday'] = (dt.dt.dayofweek == 4).astype(float)
ym = dt.dt.to_period('M')
d['month_end'] = (ym != ym.shift(-1)).astype(float)
d['quarter_end'] = (d.month_end.astype(bool) & dt.dt.month.isin([3, 6, 9, 12])).astype(float)
third_fri = (dt.dt.dayofweek == 4) & (dt.dt.day.between(15, 21))
d['opex'] = third_fri.astype(float)
d['triple_witch'] = (third_fri & dt.dt.month.isin([3, 6, 9, 12])).astype(float)
d['opex'] -= d.triple_witch
d['year'] = dt.dt.year - 2023

def fit(df, cols, y='y', boot=True):
    df = df.dropna(subset=cols + [y]); X = np.column_stack([np.ones(len(df))] + [df[c] for c in cols])
    b = np.linalg.lstsq(X, df[y], rcond=None)[0]
    out = pd.DataFrame({'coef': b[1:]}, index=cols)
    if boot:
        mo = df.index.to_period('M'); ms = mo.unique(); g = {k: np.where(mo == k)[0] for k in ms}
        B = []
        for _ in range(1000):
            ix = np.concatenate([g[k] for k in rng.choice(ms, len(ms))])
            B.append(np.linalg.lstsq(X[ix], df[y].values[ix], rcond=None)[0][1:])
        B = np.array(B); out['lo'] = np.percentile(B, 2.5, 0); out['hi'] = np.percentile(B, 97.5, 0)
        out['sig'] = np.where((out.lo > 0) | (out.hi < 0), '*', '')
    out['乘数'] = np.exp(out.coef)  # multiplicative effect on tail variance (per unit)
    r2v = 1 - ((df[y] - X @ b) ** 2).sum() / ((df[y] - df[y].mean()) ** 2).sum()
    return out.round(3), len(df), round(r2v, 3)

base = ['move_z', 'pre_x', 'friday', 'month_end', 'quarter_end', 'opex', 'triple_witch', 'year']
print(f'中位数尾盘超额(全样本): 尾盘每分钟方差 = 午盘的 {np.exp(d.y.median()):.2f} 倍\n')
for y in ['y', 'y_imb', 'y_auc']:
    t, n, r = fit(d, base, y); print(f'== {y}  n={n}  R²={r}'); print(t.to_string(), '\n')

# --- 0DTE gamma, 2022-05+
g = pd.read_parquet('../spx_fly/data/clean/gex_daily.parquet')
med = g[['n_strikes', 'oi_total']].rolling(61, center=True, min_periods=20).median()
g = g[~((g.n_strikes < .5 * med.n_strikes) | (g.oi_total < .7 * med.oi_total))]
e = d.join(g[['gex_total', 'gex_0dte', 'zero_gamma']], how='inner')
e['neg_gamma_1545'] = (px.loc[e.index, '15:45'] < e.zero_gamma).astype(float)
e['gex0_sign_neg'] = (e.gex_0dte < 0).astype(float)
t, n, r = fit(e, base + ['neg_gamma_1545', 'gex0_sign_neg'])
print(f'== y + gamma (2022-05+)  n={n}  R²={r}'); print(t.to_string())
d.to_parquet('drivers_panel.parquet'); e.to_parquet('drivers_gamma.parquet')
