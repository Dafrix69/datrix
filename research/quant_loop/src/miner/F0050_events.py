"""F-0050 … F-0054: 事件表与 L 段表 (只有 t 时刻已知的特征, **不含任何未来收益列**)。

用法:  python F0050_events.py disc            # 发现段 2023-07-03..2025-06-30
       python F0050_events.py conf --locked   # 确认段 2025-07-01..2026-11-05; 定型之后才许跑, 没有 --locked 拒绝
输出 ~/Data/fopt_cache/miner/d5/{events,episodes,days}_<mode>.parquet。口径见 factors/F-0050.md。
"""
import os, sys, glob, numpy as np, pandas as pd
from multiprocessing import Pool
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..')); sys.path.insert(0, os.path.dirname(__file__))
from fopt_common import opt_files, read_opt
from F0050_core import run

MIN = os.path.expanduser('~/Data/fopt_cache/miner/min')
OUT = os.path.expanduser('~/Data/fopt_cache/miner/d5'); os.makedirs(OUT, exist_ok=True)
DISC = (pd.Timestamp('2023-07-03'), pd.Timestamp('2025-06-30'))
CONF = (pd.Timestamp('2025-07-01'), pd.Timestamp('2026-11-05'))
C_B, C_D = 0.6, 0.4                       # 由 2026-11-25 案例定标 (见卡片), 写死
T0, T1 = 30, 360                          # 入场窗口 10:00..15:30 (i = 分钟 − 570)
NORM_N = 14


def panel_days(lo, hi):
    """按文件名日期过滤后才读; 返回 {day: P[0..390]} (剔除半天日)。"""
    out = {}
    for f in sorted(glob.glob(os.path.join(MIN, '*.parquet'))):
        day = pd.Timestamp(os.path.basename(f)[:8])
        if day < lo or day > hi: continue                      # 时间墙: 不打开段外的文件
        g = pd.read_parquet(f, columns=['m', 'S', 'S960', 'last_trade_m'])
        if g.last_trade_m.iloc[0] < 810 or len(g) != 390: continue     # 半天交易日
        P = np.append(g.S.values, g.S960.values[0]).astype(float)
        if not np.all(np.isfinite(P)) or (P <= 0).any(): continue
        out[day] = P
    return out


def oi_wall(a):
    day, path, open_px = a
    q = read_opt(path, usecols=['expiration', 'strike', 'right', 'open_interest'])
    e = pd.to_datetime(q.expiration); q = q[(e >= day) & (e <= day + pd.Timedelta(days=7)) & (q.strike >= 0.95 * open_px) & (q.strike <= 1.05 * open_px)]
    r = {}
    for right, tag in (('PUT', 'k_put'), ('CALL', 'k_call')):
        w = q[q.right == right].groupby('strike').open_interest.sum()
        r[tag] = float(w.idxmax()) if len(w) and w.max() > 0 else np.nan
    return day, r


def main(mode, locked):
    if mode == 'conf' and not locked: sys.exit('确认段需要 --locked (定型之后才许跑)')
    lo, hi = DISC if mode == 'disc' else CONF
    warm = lo - pd.Timedelta(days=40) if mode == 'conf' else lo        # conf: 发现段尾部只用于 14 天日波幅预热
    days = panel_days(max(warm, DISC[0]), hi)
    dl = sorted(days); oc = pd.Series({d: abs(np.log(days[d][390] / days[d][0])) for d in dl})
    norm = oc.rolling(NORM_N).mean().shift(1)                          # 此前 14 个完整交易日, 不含当天
    use = [d for d in dl if lo <= d <= hi]                             # 本段 (发现段 / 确认段) 过滤
    oip = {d: p for d, p in opt_files('oi')}
    with Pool(3) as pool: walls = dict(pool.map(oi_wall, [(d, oip[d], days[d][0]) for d in use if d in oip], chunksize=20))
    ev, eps, drows = [], [], []
    for d in use:
        P = days[d]; ds = d.strftime('%Y%m%d'); nm = norm.get(d, np.nan); w = walls.get(d, {})
        drows.append(dict(date=ds, open=P[0], close=P[390], norm=nm))
        for side in (1, -1):
            e, ep = run(P, side, C_B, C_D)
            for x in ep:
                anchor = float(np.exp(side * x['L']))
                eps.append(dict(date=ds, side=side, anchor=anchor, iL=x['iL'], i_frozen=x['i_frozen'], kmax=x['kmax'], B0=x['B0'],
                                broken=x['i_break'] is not None, i_break=(x['i_break'] if x['i_break'] is not None else -1),
                                tests=','.join(map(str, x['tests'])), drop_n=side * np.log(P[0] / anchor) / nm if nm > 0 else np.nan))
            for x in e:
                anchor = float(np.exp(side * x['L'])); kk = w.get('k_put' if side == 1 else 'k_call', np.nan)
                r5 = round(anchor / 5) * 5
                ev.append(dict(date=ds, dir=side, i=x['i'], t=570 + x['i'], k=x['k'], anchor=anchor, iL=x['iL'], age=x['i'] - x['iL'],
                               B=x['B'], d=x['d'], peak=float(np.exp(side * x['peak'])), since_prev=x['since_prev'], Pt=P[x['i']],
                               in_window=T0 <= x['i'] <= T1, drop_n=side * np.log(P[0] / anchor) / nm if nm > 0 else np.nan,
                               z=-side * np.log(P[x['i']] / P[0]) / nm if nm > 0 else np.nan,
                               round5=float(abs(anchor / r5 - 1) <= 0.001), k_oi=kk,
                               oi=(float(abs(anchor / kk - 1) <= 0.001) if np.isfinite(kk) else np.nan)))
    ev, eps, dd = pd.DataFrame(ev), pd.DataFrame(eps), pd.DataFrame(drows)
    ev.to_parquet(f'{OUT}/events_{mode}.parquet'); eps.to_parquet(f'{OUT}/episodes_{mode}.parquet'); dd.to_parquet(f'{OUT}/days_{mode}.parquet')
    w = ev[ev.in_window]
    print(f'{mode}: {len(use)} 天; 事件(全天) {len(ev)}; 入场窗口内 {len(w)} / {w.date.nunique()} 天; L 段 {len(eps)}')
    print('入场窗口内, 按方向 × k:'); print(pd.crosstab(w.dir, w.k.clip(upper=5)))
    print('k>=2:', (w.k >= 2).sum(), ' big(drop_n>=1.5) & k>=2:', ((w.k >= 2) & (w.drop_n >= 1.5)).sum(),
          ' round5 & k>=2:', ((w.k >= 2) & (w.round5 == 1)).sum(), ' oi & k>=2:', ((w.k >= 2) & (w.oi == 1)).sum())
    print('u 的中位数 (bp):', round(1e4 * (w.B / C_B).median(), 1))


if __name__ == '__main__':
    main(sys.argv[1], '--locked' in sys.argv)
