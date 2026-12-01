"""F-0090 批(方向 d9: QQQ 整数关口 → 科技小盘股)面板。范围 B: 发现段 2024-10-28..2025-05-30, 确认段 2025-06-02..2025-10-31。
    python F0090_build.py disc            # 发现段
    python F0090_build.py conf --locked   # 确认段, 定型后才许跑
每行 = (date, m): m = 自 09:30 起的分钟数 0..390。qqq = underlying_1m 在 09:30+m 时刻的价(已知于该时刻)。
o_/c_/v_<SYM> = 小盘股开始于 09:30+m 的 1 分钟 K 线的开/收/量(m=390 无)。另存每日表: 盘前高低(QQQ 5 分钟 04:00..09:25)、前收。
"""
import sys, os, glob
import numpy as np, pandas as pd
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
from fopt_common import opt_files, read_opt, bars

SYMS = ['ALAB', 'APLD', 'AXTI', 'CLSK', 'CRDO', 'IREN', 'LITE', 'NBIS', 'NVTS', 'OKLO', 'QBTS', 'QUBT', 'RKLB']   # 13 只有完整历史的; SNDK(2025-02 起)、WOLF(2025-10 起) 不进
SC = '/Users/dafrix/Developer/ibkr/work/datrix-qt/research/small_cap_orb/data'
OUT = os.path.expanduser('~/Data/fopt_cache/miner/d9')
SEG = dict(disc=('2024-10-28', '2025-05-30', '20241101', '20250530'), conf=('2025-06-02', '2025-10-31', '20250606', '20251031'))


def main():
    seg = sys.argv[1]
    if seg == 'conf' and '--locked' not in sys.argv: raise SystemExit('确认段要 --locked')
    d0, d1, f0, f1 = SEG[seg]; D0, D1 = pd.Timestamp(d0), pd.Timestamp(d1)
    # QQQ 1 分钟价
    rows = []
    for day, path in opt_files('underlying_1m'):
        if day < D0 or day > D1: continue                       # 时间墙: 本段
        u = read_opt(path, usecols=['underlying_timestamp', 'underlying_price'])
        ts = pd.to_datetime(u.underlying_timestamp); m = (ts.dt.hour * 60 + ts.dt.minute - 570).values
        s = pd.Series(u.underlying_price.values, index=m); s = s[(s > 0)]; s = s[~s.index.duplicated()]
        s = s.reindex(range(391))
        if s.notna().sum() < 385: print('skip (半天/缺)', day.date(), s.notna().sum()); continue
        rows.append(pd.DataFrame(dict(date=day.strftime('%Y%m%d'), m=np.arange(391), qqq=s.ffill().values)))
    P = pd.concat(rows, ignore_index=True)
    days = set(P.date.unique())
    for sym in SYMS:
        fs = [f for f in sorted(glob.glob(f'{SC}/{sym}_TRADES_EXT/*.parquet')) if f0 <= os.path.basename(f)[:8] <= f1]   # 时间墙: 文件名
        x = pd.concat([pd.read_parquet(f) for f in fs], ignore_index=True)
        x = x[(x.ts.dt.tz_localize(None) >= D0) & (x.ts.dt.tz_localize(None) < D1 + pd.Timedelta(days=1))]            # 时间墙: K 线日期
        x['date'] = x.ts.dt.strftime('%Y%m%d'); x['m'] = x.ts.dt.hour * 60 + x.ts.dt.minute - 570
        pm = x[(x.m < 0)].assign(dv=lambda d: d.volume * d.wap).groupby('date').dv.sum().rename(f'pmdv_{sym}')
        x = x[(x.m >= 0) & (x.m < 390) & x.date.isin(days)].drop_duplicates(['date', 'm'])
        x = x.rename(columns={'open': f'o_{sym}', 'close': f'c_{sym}', 'volume': f'v_{sym}'})[['date', 'm', f'o_{sym}', f'c_{sym}', f'v_{sym}']]
        P = P.merge(x, on=['date', 'm'], how='left'); print(sym, len(fs), x.date.nunique(), 'days', round((x[f'v_{sym}'] == 0).mean(), 3), '零成交占比')
        pm.to_frame().to_parquet(f'{OUT}/pmdv_{sym}_{seg}.parquet')
    P.to_parquet(f'{OUT}/panel_{seg}.parquet')
    # 每日盘前表
    b = bars('QQQ'); b = b[b.index.tz_localize(None) < pd.Timestamp('2025-11-01')]                                   # 时间墙
    b = b[(b.index.tz_localize(None) >= D0 - pd.Timedelta(days=7)) & (b.index.tz_localize(None) < D1 + pd.Timedelta(days=1))]
    b = b[b.exch == 'SMART']; b['date'] = b.index.strftime('%Y%m%d'); mm = b.index.hour * 60 + b.index.minute - 570
    pmb = b[(mm >= -330) & (mm < 0)]; rth = b[(mm >= 0) & (mm < 390)]
    dly = pd.DataFrame(dict(pmh=pmb.groupby('date').high.max(), pml=pmb.groupby('date').low.min(), pmn=pmb.groupby('date').size(),
                            rclose=rth.groupby('date').close.last(), ropen=rth.groupby('date').open.first()))
    dly['prev_close'] = dly.rclose.shift(1); dly = dly[dly.index.isin(days)]
    dly.to_parquet(f'{OUT}/daily_{seg}.parquet'); print(dly.describe().round(2)); print(seg, P.date.nunique(), 'days', len(P))
    # 时间戳核对: underlying_1m(T) 对 5 分钟 K 线在 T 的开盘 / 前一根收盘
    k = rth.copy(); k['m'] = (k.index.hour * 60 + k.index.minute - 570); k['pc'] = k.groupby('date').close.shift(1)
    j = P.merge(k[['date', 'm', 'open', 'pc', 'close']], on=['date', 'm'])
    print('qqq(T) − 5m open(T): 中位绝对差', (j.qqq - j.open).abs().median().round(4), ' qqq(T) − 前一根收盘:', (j.qqq - j.pc).abs().median().round(4), ' qqq(T) − 本根收盘(应大):', (j.qqq - j.close).abs().median().round(4))


if __name__ == '__main__': main()
