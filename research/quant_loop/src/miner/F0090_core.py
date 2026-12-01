"""F-0090 批共用: 面板 → 数组、未来收益、成本、beta。口径见 factors/F-0090.md「共用口径」。"""
import os, sys
import numpy as np, pandas as pd
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
import factor_eval as fe

OUT = os.path.expanduser('~/Data/fopt_cache/miner/d9')
SYMS = ['ALAB', 'APLD', 'AXTI', 'CLSK', 'CRDO', 'IREN', 'LITE', 'NBIS', 'NVTS', 'OKLO', 'QBTS', 'QUBT', 'RKLB']
SPREAD = dict(IREN=3.5, AXTI=13.8, LITE=11.3, OKLO=6.9)          # REPORT.md; 其余按 10 bp(申报)
HALF = {'20241129', '20241224', '20250703'}
WALL = dict(disc=('20241028', '20250530'), conf=('20250602', '20251031'))
SPLIT = dict(disc='20250214', conf='20250815')                  # 分两半


class Panel:
    def __init__(self, seg, warm=None):
        """seg='disc' 或 'conf'。warm: conf 时可带发现段面板的最后 20 天作分位 / beta 预热(其未来收益由调用方置缺失)。"""
        P = pd.read_parquet(f'{OUT}/panel_{seg}.parquet')
        P = P[(P.date >= WALL[seg][0]) & (P.date <= WALL[seg][1])]                    # 时间墙: 本段
        self.warm_days = []
        if warm is not None:
            W = pd.read_parquet(f'{OUT}/panel_disc.parquet'); W = W[(W.date >= WALL['disc'][0]) & (W.date <= WALL['disc'][1]) & ~W.date.isin(HALF)]
            wd = sorted(W.date.unique())[-warm:]; self.warm_days = wd; P = pd.concat([W[W.date.isin(wd)], P], ignore_index=True)
        P = P[~P.date.isin(HALF)].sort_values(['date', 'm'])
        self.days = sorted(P.date.unique()); nd = len(self.days); self.nd = nd
        self.qqq = P.qqq.values.reshape(nd, 391)
        self.o = np.stack([P[f'o_{s}'].values.reshape(nd, 391) for s in SYMS], 2)
        self.c = np.stack([P[f'c_{s}'].values.reshape(nd, 391) for s in SYMS], 2)
        self.v = np.nan_to_num(np.stack([P[f'v_{s}'].values.reshape(nd, 391) for s in SYMS], 2))
        px = self.o[:, 0, :]; px = np.where(np.isfinite(px), px, np.nanmedian(self.o, 1))
        sp = np.array([SPREAD.get(s, 10.0) for s in SYMS])
        self.cost = np.maximum(sp[None, :], 1e4 * 0.01 / px) + 1e4 * 2 * 0.0035 / px          # 往返, bp, 天 × 股
        self.px0 = px

    def stock_fwd(self, e, h, filt=True):
        """天 × 391 × 股: o(m+e+h)/o(m+e) − 1 (bp)。filt: 入场根、前一根、出场根都有成交。"""
        nd = self.nd; r = np.full((nd, 391, len(SYMS)), np.nan)
        for m in range(max(1 - e, 0), 390 - e - h):
            a, b = m + e, m + e + h
            x = 1e4 * (self.o[:, b] / self.o[:, a] - 1)
            if filt: x = np.where((self.v[:, a - 1] > 0) & (self.v[:, a] > 0) & (self.v[:, b] > 0), x, np.nan)
            r[:, m] = x
        return r

    @staticmethod
    def basket(r, idx=None, minn=8):
        if idx is not None: r = np.where(idx[:, None, :], r, np.nan)
        n = np.isfinite(r).sum(2)
        with np.errstate(all='ignore'): return np.where(n >= minn, np.nanmean(r, 2), np.nan)

    def basket_cost(self, r):
        """与 basket(r) 同一有效集合上的平均往返成本。"""
        ok = np.isfinite(r); c = np.where(ok, self.cost[:, None, :], np.nan)
        with np.errstate(all='ignore'): return np.nanmean(c, 2)

    def betas(self, look=20):
        """天 × 股: 此前 look 天 5 分钟收益过原点斜率(不含当天)。"""
        ms = np.arange(4, 390, 5)                                 # 收盘于 m+1
        sr = self.c[:, ms[1:], :] / self.c[:, ms[:-1], :] - 1; qr = self.qqq[:, ms[1:] + 1] / self.qqq[:, ms[:-1] + 1] - 1
        ok = np.isfinite(sr); xy = np.nansum(sr * qr[:, :, None], 1); xx = (np.where(ok, qr[:, :, None] ** 2, 0)).sum(1)
        b = np.full((self.nd, len(SYMS)), np.nan)
        for i in range(look, self.nd): b[i] = xy[i - look:i].sum(0) / xx[i - look:i].sum(0)
        return b

    def frame(self, cols):
        """cols: {name: 天 × 391 数组} → 长表, 带 date, m。"""
        d = pd.DataFrame(dict(date=np.repeat(self.days, 391), m=np.tile(np.arange(391), self.nd)))
        for k, a in cols.items(): d[k] = a.reshape(-1)
        return d


def cl(x, date):
    m, se, t, n = fe._cluster(x, date); from math import erfc, sqrt
    return dict(mean=m, t=t, n=n, p=erfc(abs(t) / sqrt(2)) if np.isfinite(t) else np.nan)


def diff_cl(y, g, date):
    """mean(y|g=1) − mean(y|g=0), 按天聚类(回归 y ~ 1 + g 的三明治)。"""
    y = np.asarray(y, float); g = np.asarray(g, float); date = np.asarray(date); ok = np.isfinite(y) & np.isfinite(g); y, g, date = y[ok], g[ok], date[ok]
    n1, n0 = int(g.sum()), int((1 - g).sum())
    if min(n1, n0) < 10: return dict(diff=np.nan, t=np.nan, n1=n1, n0=n0, p=np.nan, m1=np.nan, m0=np.nan)
    m1, m0 = y[g == 1].mean(), y[g == 0].mean(); infl = np.where(g == 1, (y - m1) / n1, -(y - m0) / n0)
    se = np.sqrt((pd.Series(infl).groupby(date).sum() ** 2).sum()); t = (m1 - m0) / se; from math import erfc, sqrt
    return dict(diff=m1 - m0, t=t, n1=n1, n0=n0, p=erfc(abs(t) / sqrt(2)), m1=m1, m0=m0)
