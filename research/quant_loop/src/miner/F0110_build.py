"""F-0110 批: 每日面板 (QQQ 尾盘各段 + 0DTE 成交量集中度)。
用法: F0110_build.py disc            发现段 2023-07-03..2025-06-30
      F0110_build.py conf --locked   确认段 2025-07-01..2026-11-05 (定型后才许跑; 带此前 60 个发现段交易日作分位 / 均值预热, 预热行 warm=1)
价格口径 (factors/F-0111.md): S(T) = 开始于 T 之前最后一根 1 分钟 K 线的收盘; P(T) = 开始于 T 的那根的开盘; C = greeks_eod 的 underlying_price (官方收盘)。
"""
import sys, os, numpy as np, pandas as pd
from multiprocessing import Pool
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
from fopt_common import opt_files, read_opt
OUT = os.path.expanduser('~/Data/fopt_cache/miner/d11'); os.makedirs(OUT, exist_ok=True)
M1 = os.path.expanduser('~/Data/tws_etf_1m/QQQ/qqq_1m_20230703_20261105.parquet')
SEG = dict(disc=('2023-07-03', '2025-06-30'), conf=('2025-07-01', '2026-11-05'))


def vol_conc(a):
    """a = (day, S1530, path0, path1) -> (day, C0, C1, tot0, tot1)。成交量: 时间戳 < 15:30 的分钟, call + put。"""
    day, S, p0, p1 = a; out = [day]
    tots = []
    for p in (p0, p1):
        if p is None or not np.isfinite(S): out.append(np.nan); tots.append(np.nan); continue
        d = read_opt(p, usecols=['strike', 'timestamp', 'volume'])
        d = d[(d.timestamp.str[11:16] >= '09:30') & (d.timestamp.str[11:16] < '15:30')]
        v = d.groupby('strike').volume.sum(); tot = v.sum()
        out.append(v[np.abs(v.index.values / S - 1) <= 0.0025].sum() / tot if tot > 0 else np.nan); tots.append(tot)
    return (*out, *tots)


def main(seg, locked):
    lo, hi = map(pd.Timestamp, SEG[seg])
    if seg == 'conf' and not locked: sys.exit('确认段需要 --locked')
    m = pd.read_parquet(M1); m['ts'] = pd.to_datetime(m['ts']); m['day'] = m.ts.dt.normalize()
    alldays = sorted(m.day.unique())
    if seg == 'disc':
        m = m[(m.day >= lo) & (m.day <= hi)]                       # 时间墙: 发现段
        warm = set()
    else:
        pre = [d for d in alldays if d < lo][-60:]                 # 预热: 只用其因子值与 q 的历史, 预测对象在 eval 里置空
        m = m[(m.day >= pre[0]) & (m.day <= hi)]                   # 时间墙: 确认段 (+ 60 天发现段预热)
        warm = set(pre)
    geod = {d: f for d, f in opt_files('greeks_eod')}
    gdays = sorted(geod)
    days = sorted(m.day.unique())
    close = {}
    need = set(days) | {gdays[gdays.index(d) - 1] for d in days if d in geod and gdays.index(d) > 0}
    for d in need:
        if d in geod and d <= (hi if seg == 'conf' else pd.Timestamp(SEG['disc'][1])):
            close[d] = float(read_opt(geod[d], usecols=['underlying_price'], nrows=1).underlying_price.iloc[0])
    w7 = {}
    for d, e, f in opt_files('ohlc_1m_w7'):
        if d in set(days): w7.setdefault(d, []).append((e, f))
    rows = []; jobs = []
    for i, d in enumerate(days):
        g = m[m.day == d].sort_values('ts'); hm = g.ts.dt.strftime('%H:%M').values
        if '15:59' not in hm or len(g) < 380: continue               # 半天日 / 残缺日剔除
        cl, op = g.close.values, g.open.values
        S = lambda T: cl[hm < T][-1]
        def P(T):
            k = np.where(hm >= T)[0]
            return op[k[0]] if len(k) and hm[k[0]] <= T[:3] + f'{int(T[3:]) + 2:02d}' else np.nan
        gi = gdays.index(d) if d in geod else -1
        pc = close.get(gdays[gi - 1]) if gi > 0 else np.nan
        C = close.get(d, np.nan)
        nxt = days[i + 1] if i + 1 < len(days) else None            # 段内的下一个交易日; 段末一天的隔夜收益不取 (不越段)
        On = m[m.day == nxt].sort_values('ts').open.iloc[0] if nxt is not None and m[m.day == nxt].ts.dt.strftime('%H:%M').min() == '09:30' else np.nan
        r = np.diff(np.log(cl)); hr = hm[1:]
        day_r = r[(hr >= '09:35') & (hr <= '15:29')]; L = np.sqrt(np.mean(day_r ** 2)) * np.sqrt(30)
        rv = lambda a, b: np.sqrt(np.sum(r[(hr >= a) & (hr <= b)] ** 2))
        pre1530 = g[hm < '15:30']
        row = dict(date=d.strftime('%Y%m%d'), warm=int(d in warm), pc=pc, C=C, S1500=S('15:00'), S1530=S('15:30'), S1550=S('15:50'),
                   P1500=P('15:00'), P1530=P('15:30'), P1550=P('15:50'), P1555=P('15:55'), c1559=cl[-1], Onext=On,
                   L=L * 1e4, q=rv('15:30', '15:59') / L, rvpre=rv('15:00', '15:29') / L,
                   rng=(pre1530.high.max() - pre1530.low.min()) / op[0])
        rows.append(row)
        fs = dict(w7.get(d, [])); e1 = min([e for e in fs if e > d], default=None)
        jobs.append((d.strftime('%Y%m%d'), row['S1530'], fs.get(d), fs.get(e1) if e1 is not None else None))
    p = pd.DataFrame(rows)
    with Pool(3) as pool: vc = pd.DataFrame(pool.map(vol_conc, jobs, chunksize=8), columns=['date', 'C0', 'C1', 'tot0', 'tot1'])
    p = p.merge(vc, on='date', how='left')
    bp = 1e4
    p['x00'] = (p.S1500 / p.pc - 1) * bp; p['x30'] = (p.S1530 / p.pc - 1) * bp; p['x50'] = (p.S1550 / p.pc - 1) * bp
    p['ya'] = (p.C / p.P1550 - 1) * bp; p['yb'] = (p.P1530 / p.P1500 - 1) * bp; p['yc'] = (p.P1550 / p.P1530 - 1) * bp
    p['y3055'] = (p.P1555 / p.P1530 - 1) * bp; p['y5055'] = (p.P1555 / p.P1550 - 1) * bp; p['y55L'] = (p.c1559 / p.P1555 - 1) * bp
    p['yJ'] = (p.C / p.c1559 - 1) * bp; p['ya1'] = (p.c1559 / p.P1550 - 1) * bp; p['yon'] = (p.Onext / p.C - 1) * bp
    p['absx30'] = p.x30.abs(); p['absclose'] = (p.C / p.P1530 - 1).abs() * bp
    p['yq'] = p.q - p.q.shift(1).rolling(20, min_periods=20).mean()   # 减此前 20 个交易日的均值
    p.to_parquet(f'{OUT}/panel_{seg}.parquet'); print(seg, len(p), p.date.min(), p.date.max(), 'warm', p.warm.sum()); print(p.describe().T[['count', 'mean', 'std', 'min', 'max']].round(3).to_string())


if __name__ == '__main__':
    main(sys.argv[1], '--locked' in sys.argv)
