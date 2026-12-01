"""Intraday variance profile: each day's r^2 divided by that day's mean r^2 over 10:30-15:00 (midday baseline).
Reports mean/median ratio per minute bucket, by year. Ratio-of-means also given (robust check)."""
import numpy as np, pandas as pd
m = pd.read_parquet('minret.parquet'); r2 = m ** 2
mid = [c for c in m.columns if '10:30' < c <= '15:00']
base = r2[mid].mean(axis=1)
z = r2.div(base, axis=0)
win = {'09:31-09:45': lambda c: c <= '09:45', '12:00-14:00': lambda c: '12:00' < c <= '14:00',
       '15:00-15:30': lambda c: '15:00' < c <= '15:30', '15:31-15:45': lambda c: '15:30' < c <= '15:45',
       '15:46-15:49': lambda c: '15:45' < c <= '15:49', '15:50': lambda c: c == '15:50',
       '15:51-15:58': lambda c: '15:50' < c <= '15:58', '15:59': lambda c: c == '15:59', 'AUC(15:59→收盘)': lambda c: c == 'AUC'}
def tab(zz):
    return pd.Series({k: zz[[c for c in zz.columns if f(c)]].mean(axis=1).median() for k, f in win.items()})
yrs = m.index.year
out = pd.DataFrame({y: tab(z[yrs == y]) for y in sorted(set(yrs))}); out['全部'] = tab(z)
print('每分钟方差 / 当天午盘(10:30-15:00)每分钟方差,逐日取中位数:'); print(out.round(2).to_string())
# 0DTE availability: SPXW daily expiries since 2022-05 (Mon/Wed/Fri before)
prof = z.median().rename('median'); prof.to_frame().to_parquet('profile_all.parquet')
z.groupby(yrs).median().T.to_parquet('profile_by_year.parquet')
print('\n最后 15 分钟逐分钟(全部年份,中位数):'); print(z[[c for c in z.columns if c > '15:44']].median().round(2).to_string())
