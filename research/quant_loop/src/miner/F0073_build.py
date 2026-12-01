"""F-0073 / F-0074: 一遍逐笔 (trade_quote_dte0, 只经 fopt_common), 每天落两张小表到 ~/Data/fopt_cache/miner/d7/tick/。
  <day>_min.parquet : 每分钟 彩票买入 (size<=5, |delta|<0.2, price>=ask) 的 call / put 权利金与笔数; 同口径不限单笔大小; 全部单腿合计。
  <day>_fill.parquet: F-0074 的 (合约, m0, ask0) 清单在 [m0, m0+60s) 内的单腿成交统计 (若 d7/f74_quotes.parquet 存在)。
用法: python F0073_build.py disc [N]      # 只有发现段 2023-07-03..2025-06-30; N = 试跑天数 (从第 200 天起连续 N 天)
本脚本没有确认段模式。"""
import os, sys, time, numpy as np, pandas as pd
from multiprocessing import Pool
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..')); sys.path.insert(0, os.path.dirname(__file__))
from fopt_common import opt_files
from F0010_build_minutes import load_trades
D7 = os.path.expanduser('~/Data/fopt_cache/miner/d7'); OUT = os.path.join(D7, 'tick'); os.makedirs(OUT, exist_ok=True)
DISC = (pd.Timestamp('2023-07-03'), pd.Timestamp('2025-06-30'))


def one(a):
    day, path, upath, evs = a; ds = day.strftime('%Y%m%d'); f = os.path.join(OUT, ds + '_min.parquet')
    if os.path.exists(f) and (evs is None or os.path.exists(os.path.join(OUT, ds + '_fill.parquet'))): return ds, 0
    d, S = load_trades(day, path, upath)
    sz = d['size'].values.astype(float); prem = d.price.values * sz * 100.0; buy = d.s.values > 0; cp = d.cp.values
    low = np.abs(d.delta.values) < 0.2; small = sz <= 5; lot = buy & low & small; ab = buy & low
    cols = dict(lcb=prem * lot * (cp > 0), lpb=prem * lot * (cp < 0), ln=lot * 1.0, lvol=sz * lot,
                acb=prem * ab * (cp > 0), apb=prem * ab * (cp < 0), an=ab * 1.0,
                n_all=np.ones(len(d)), vol_all=sz, pv_all=prem, n_small=small * 1.0, n_low=low * 1.0, n_buy=buy * 1.0)
    g = pd.DataFrame(cols).groupby(d.m.values).sum().reindex(range(570, 960)).fillna(0.0); g.index.name = 'm'
    g.reset_index().to_parquet(f + '.tmp'); os.replace(f + '.tmp', f)
    if evs is not None:
        rows = []
        key = d.assign(r1=d.right.str[0]).groupby(['r1', 'strike', 'm']).indices if len(d) else {}
        px = d.price.values; ask = d.ask.values
        for r in evs.itertuples():
            ix = key.get((r.right, r.strike, r.m0), None)
            if ix is None: rows.append(dict(eid=r.eid, n=0, n_ge=0, v_ge=0.0, n_own=0)); continue
            ge = px[ix] >= r.ask0 - 1e-9
            rows.append(dict(eid=r.eid, n=len(ix), n_ge=int(ge.sum()), v_ge=float(sz[ix][ge].sum()), n_own=int((px[ix] >= ask[ix]).sum())))
        pd.DataFrame(rows).to_parquet(os.path.join(OUT, ds + '_fill.parquet'))
    return ds, len(d)


if __name__ == '__main__':
    assert sys.argv[1] == 'disc'
    tq = dict(opt_files('trade_quote_dte0')); u = dict(opt_files('underlying_1m'))
    days = [d for d in sorted(set(tq) & set(u)) if DISC[0] <= d <= DISC[1]]          # 发现段
    if len(sys.argv) > 2: days = days[200:200 + int(sys.argv[2])]
    qf = os.path.join(D7, 'f74_quotes.parquet'); ev = None
    if os.path.exists(qf):
        ev = pd.read_parquet(qf); ev = ev[(ev.date >= '20230703') & (ev.date <= '20250630')]   # 发现段
        ev = {k: g for k, g in ev.groupby('date')}
    jobs = [(d, tq[d], u[d], (ev.get(d.strftime('%Y%m%d'), pd.DataFrame(columns=['eid', 'right', 'strike', 'm0', 'ask0'])) if ev is not None else None)) for d in days]
    t0 = time.time()
    with Pool(4) as p:
        for i, (ds, n) in enumerate(p.imap_unordered(one, jobs, chunksize=2)):
            if i % 25 == 0: print(ds, n, round(time.time() - t0), flush=True)
    print('done', len(days), round(time.time() - t0))
