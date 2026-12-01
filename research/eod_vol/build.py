"""Build per-day panel: SPX realized variance by intraday window + VIX close.
Source: ThetaData SPXW/underlying_1m (minute SPX), SPXW/greeks_eod underlying_price (official close),
VIX/greeks_eod underlying_price (VIX close, checked vs TWS vix_1d)."""
import glob, os, gzip, io
import numpy as np, pandas as pd
R = os.path.expanduser('~/Data/thetadata')
OUT = os.path.join(os.path.dirname(__file__), 'panel.parquet')

def eod_price(sym, path):
    try:
        d = pd.read_csv(path, usecols=['underlying_price'])
    except Exception:
        return np.nan
    v = d.underlying_price[d.underlying_price > 0]
    return v.median() if len(v) else np.nan

rows = []
files = sorted(glob.glob(f'{R}/SPXW/underlying_1m/*/*.csv.gz'))
for f in files:
    day = os.path.basename(f)[:8]
    u = pd.read_csv(f, usecols=['timestamp', 'underlying_price'])
    u = u[u.underlying_price > 0]
    u['ts'] = pd.to_datetime(u.timestamp)
    u = u[u.ts.dt.strftime('%H:%M') <= '15:59'].set_index('ts').underlying_price
    if len(u) < 300 or u.index[-1].strftime('%H:%M') != '15:59':
        continue  # half days / gaps
    y = day[:4]
    settle = eod_price('SPXW', f'{R}/SPXW/greeks_eod/{y}/{day}.csv.gz')
    vix = eod_price('VIX', f'{R}/VIX/greeks_eod/{y}/{day}.csv.gz')
    if np.isnan(settle):
        continue
    # reject stale/garbage minute moves vs settle
    s = pd.concat([u, pd.Series([settle], index=[u.index[-1] + pd.Timedelta(minutes=1)])])
    s = s[~s.index.duplicated()]
    s = s.asfreq('1min').ffill()  # gaps -> 0 return, variance pushed to next obs
    r = np.log(s).diff().dropna()
    hm = r.index.strftime('%H:%M')
    def rv(lo, hi): return float((r[(hm > lo) & (hm <= hi)] ** 2).sum())
    open_px = s.iloc[0]
    p1545 = s[s.index.strftime('%H:%M') == '15:45']
    if p1545.empty: continue
    p1545 = p1545.iloc[0]
    rows.append(dict(
        date=pd.Timestamp(day), vix=vix, settle=settle, open1=open_px, p1545=p1545,
        rv_day=float((r ** 2).sum()),
        rv_first30=rv('09:30', '10:00'),
        rv_1500_1530=rv('15:00', '15:30'),
        rv_1530_1545=rv('15:30', '15:45'),
        rv_tail=rv('15:45', '16:00'),          # 15:45 -> official close
        rv_1545_1550=rv('15:45', '15:50'),
        rv_1550_close=rv('15:50', '16:00'),
        ret_day_to1545=np.log(p1545 / open_px),
        ret_tail=np.log(settle / p1545),
        n_min=len(u),
    ))
df = pd.DataFrame(rows).sort_values('date')
df['vix_prev'] = df.vix.shift(1)
df.to_parquet(OUT)
print(len(df), df.date.min(), df.date.max())
