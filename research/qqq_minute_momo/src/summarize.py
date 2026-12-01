"""读 out/feasibility_rows.parquet, 出点差/波动/动量三张表。每张合约美元 = 每股 ×100。"""
import sys, numpy as np, pandas as pd
pd.set_option('display.width', 200); pd.set_option('display.float_format', lambda x: f'{x:,.3f}')
COMM = 0.013
df = pd.read_parquet(sys.argv[1]).reset_index(drop=True)
df['mid'] = (df.ask + df.bid) / 2; df['spr'] = df.ask - df.bid
df['sprpct'] = df.spr / df.mid * 100; df['hr'] = df.t.str[:2] + ':00'
HS = (1, 3, 5, 10)
for h in HS:
    df[f'mid{h}'] = (df[f'bid{h}'] + df[f'ask{h}']) / 2
    df[f'pnl{h}'] = (df[f'bid{h}'] - df.ask - COMM) * 100      # 买 ask 卖 bid 扣佣金, 美元/张
    df[f'dm{h}'] = (df[f'mid{h}'] - df.mid) * 100
atm = df[df.off == 0]
print('== 1. ATM 点差(按入场小时), 美元/股 与 占中间价% ==')
print(atm.groupby('hr').agg(n=('spr', 'size'), mid=('mid', 'median'), spr_med=('spr', 'median'),
      spr_mean=('spr', 'mean'), spr_pct=('sprpct', 'median')))
print('\n== 2. ATM 中间价 h 分钟变动 |Δmid| (美元/张) vs 往返成本(点差+佣金, 中位数 %.1f 美元/张) ==' % ((atm.spr.median() + COMM) * 100))
print(pd.DataFrame({h: atm[f'dm{h}'].abs().describe(percentiles=[.5, .75, .9])[['50%', '75%', '90%']] for h in HS}))
print('有利方向变动超过往返成本的分钟占比(随机买一边):',
      {h: round(((atm[f'dm{h}'] - (atm.spr + COMM) * 100) > 0).mean(), 3) for h in HS})

def stat(x, name):
    g = x.groupby('date')
    out = {}
    for h in HS:
        p = x[f'pnl{h}'].dropna(); dm = g[f'pnl{h}'].mean()
        se = dm.std() / np.sqrt(len(dm))
        out[h] = dict(n=len(p), mean=p.mean(), day_mean=dm.mean(), ci_lo=dm.mean() - 1.96 * se, ci_hi=dm.mean() + 1.96 * se,
                      win=(p > 0).mean(), mid_mean=x[f'dm{h}'].mean())
    print(f'\n== {name} (美元/张; day_mean±CI 按天聚类; mid_mean=不计点差佣金) ==')
    print(pd.DataFrame(out).T)

stat(atm, '3. 随机入场(所有分钟、call+put), ATM')
for h in HS:   # 4. 上帝视角
    x = atm[((atm[f'u{h}'] > 0) & (atm.right == 'CALL')) | ((atm[f'u{h}'] < 0) & (atm.right == 'PUT'))]
    print(f'4. 事先知道后 {h} 分钟方向: 均值 {x[f"pnl{h}"].mean():.1f} 美元/张, 胜率 {(x[f"pnl{h}"]>0).mean():.3f}; '
          f'方向反了: {atm.drop(x.index)[f"pnl{h}"].mean():.1f}')
    w, l = x[f'pnl{h}'].mean(), atm.drop(x.index)[f'pnl{h}'].mean()
    print(f'   打平所需方向正确率 ≈ {(-l) / (w - l):.3f}')
thr = df.mom.abs().quantile(.9)
print(f'\n过去3分钟标的涨跌绝对值 90 分位 = {thr*1e4:.1f} bp')
for off in (0, 1):
    d = df[df.off == off]; s = d[d.mom.abs() > thr]
    stat(s[((s.mom > 0) & (s.right == 'CALL')) | ((s.mom < 0) & (s.right == 'PUT'))], f'5. 顺势(3分钟动量前10%), off={off}')
    stat(s[((s.mom < 0) & (s.right == 'CALL')) | ((s.mom > 0) & (s.right == 'PUT'))], f'6. 逆势(同一信号反着做), off={off}')
# 时间对齐: 期权中间价变动 vs 标的变动
c = atm[atm.right == 'CALL']
print('\n对齐检查: ATM call 的 Δmid1 与同一分钟标的涨跌 u1 的相关 = %.3f; 与信号动量 mom(更早) 的相关 = %.3f' % (c.dm1.corr(c.u1), c.dm1.corr(c.mom)))
# 7. 大波动之后, 顺势+逆势合起来(=买跨式的一半)相对随机基准的中间价漂移: 持续的是波动还是方向
s = atm[atm.mom.abs() > thr]
for h in HS:
    a = s.groupby('date')[f'dm{h}'].mean(); b = atm.groupby('date')[f'dm{h}'].mean()
    d = (a - b.reindex(a.index)); se = d.std() / np.sqrt(len(d))
    print(f'7. 大动量后 call+put 平均 Δmid{h} 减 当天随机基准: {d.mean():+.3f} [{d.mean()-1.96*se:+.3f}, {d.mean()+1.96*se:+.3f}] 美元/张, {len(d)} 天')
