"""F-0074 (描述, 不立闸): 回踩事件上被动卖方 (按 ask 卖出最近行权价 0DTE) 的损益拆解与成交代理。只有发现段。定义见 factors/F-0074.md。
用法: python F0074_eval.py"""
import os, sys, glob, numpy as np, pandas as pd
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..')); sys.path.insert(0, os.path.dirname(__file__))
from factor_eval import _cluster
D7 = os.path.expanduser('~/Data/fopt_cache/miner/d7'); pd.set_option('display.width', 250)


def gdiff(x, g, date):                       # 两组均值差, 按天聚类 (同 F0050_eval.gdiff)
    x, g, date = np.asarray(x, float), np.asarray(g, float), np.asarray(date); a, b = g == 1, g == 0; n1, n0 = a.sum(), b.sum(); m1, m0 = x[a].mean(), x[b].mean()
    infl = np.where(a, (x - m1) / n1, 0.0) - np.where(b, (x - m0) / n0, 0.0); se = np.sqrt((pd.Series(infl).groupby(date).sum() ** 2).sum())
    return dict(diff=round(m1 - m0, 3), t=round((m1 - m0) / se, 2), n1=int(n1), n0=int(n0))


if __name__ == '__main__':
    t = pd.read_parquet(f'{D7}/f74_quotes.parquet'); t = t[(t.date >= '20230703') & (t.date <= '20250630')]                 # 发现段
    f = pd.concat([pd.read_parquet(x) for x in sorted(glob.glob(f'{D7}/tick/*_fill.parquet')) if '20230703' <= os.path.basename(x)[:8] <= '20250630'])
    t = t.merge(f, on='eid', how='left'); assert t.n.notna().all()
    mid0, mid1 = (t.bid0 + t.ask0) / 2, (t.bid1 + t.ask1) / 2; dS = t.S1 - t.S0
    t['hold'] = t.m1 - t.m0; t['spread0'] = 100 * (t.ask0 - t.bid0); t['buyer_ask_bid'] = 100 * (t.bid1 - t.ask0)
    t['buyer_mid'] = 100 * (mid1 - mid0); t['delta_part'] = 100 * t.delta0 * dS; t['rest'] = t.buyer_mid - t.delta_part
    t['sell_worst'] = 100 * (t.ask0 - t.ask1); t['sell_mid'] = 100 * (t.ask0 - mid1); t['sell_hedged'] = t.sell_mid + t.delta_part
    t['filled'] = (t.n_ge > 0).astype(float); t['filled_own'] = (t.n_own > 0).astype(float); t['ev'] = (t.kind == 'event').astype(float)
    cols = ['hold', 'spread0', 'delta0', 'buyer_ask_bid', 'buyer_mid', 'delta_part', 'rest', 'sell_worst', 'sell_mid', 'sell_hedged', 'filled', 'filled_own']
    def tab(g):
        r = {}
        for c in cols:
            v = g[c].abs() if c == 'delta0' else g[c]; m, se, tt, n = _cluster(v, g.date); r[c] = f'{m:.2f} (t {tt:.1f})' if c not in ('hold', 'spread0', 'delta0', 'filled', 'filled_own') else f'{m:.2f}'
        r['n'] = len(g); r['days'] = g.date.nunique(); return r
    print('单位: 美元/张, 不含佣金 (两边佣金 1.30)。'); out = {}
    for nm, g in (('事件 (全部)', t[t.ev == 1]), ('事件 call', t[(t.ev == 1) & (t.right == 'C')]), ('事件 put', t[(t.ev == 1) & (t.right == 'P')]), ('随机对照', t[t.ev == 0]),
                  ('事件·有成交打在 ask0', t[(t.ev == 1) & (t.filled == 1)]), ('事件·没有', t[(t.ev == 1) & (t.filled == 0)]), ('对照·有成交', t[(t.ev == 0) & (t.filled == 1)]), ('对照·没有', t[(t.ev == 0) & (t.filled == 0)])):
        out[nm] = tab(g)
    print(pd.DataFrame(out).T.to_string())
    e = t[t.ev == 1]
    print('事件 − 对照:', {c: gdiff(t[c], t.ev, t.date) for c in ('buyer_mid', 'delta_part', 'rest', 'sell_worst', 'sell_mid', 'sell_hedged', 'filled')})
    print('事件内 有成交 − 没有:', {c: gdiff(e[c], e.filled, e.date) for c in ('buyer_mid', 'sell_worst', 'sell_mid', 'sell_hedged')})
    print('事件分年 sell_hedged:', e.groupby(e.date.str[:4]).sell_hedged.mean().round(2).to_dict(), ' sell_mid:', e.groupby(e.date.str[:4]).sell_mid.mean().round(2).to_dict(), ' sell_worst 胜率', round((e.sell_worst > 0).mean(), 3), ' sell_hedged 胜率', round((e.sell_hedged > 0).mean(), 3),
          ' sell_mid p5 / p95:', e.sell_mid.quantile(.05).round(1), e.sell_mid.quantile(.95).round(1), ' 成交量 (>=ask0, 1 分钟内) 中位:', e.v_ge.median())
    print('抽 3 笔:'); print(e.sample(3, random_state=7)[['date', 'right', 'strike', 'm0', 'm1', 'bid0', 'ask0', 'bid1', 'ask1', 'S0', 'S1', 'delta0', 'n', 'n_ge', 'v_ge', 'buyer_mid', 'delta_part', 'sell_worst', 'sell_hedged']].to_string(index=False))
    t.to_parquet(f'{D7}/f74_disc.parquet')
