"""F-opt training evaluation of the 14 pre-registered cells. Spec: proposals/F-opt_train.md §2-5.
Reads only ~/Data/fopt_cache/panel_train.parquet + qqq_30m.parquet (built by the train-only readers)."""
import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
import numpy as np, pandas as pd
from fopt_common import LO, HI, CACHE

pd.set_option('display.width', 280); pd.set_option('display.max_columns', 60); pd.set_option('display.max_rows', 200)
P = pd.read_parquet(os.path.join(CACHE, 'panel_train.parquet'))
P = P[(P.index >= LO) & (P.index <= HI)]            # time wall: train = 2023-07-03 .. 2026-11-05
P = P[~P.half_day]
OUT = os.path.join(os.path.dirname(__file__), 'F-opt_tables')
weeks = pd.factorize(P.isoweek)[0]; NW = weeks.max() + 1
rng = np.random.default_rng(20261116); B = 10000
Wt = np.zeros((B, NW))
for b in range(B):
    i = rng.integers(NW); 
    jump = rng.random(NW) < 0.25; starts = rng.integers(NW, size=NW)
    seq = np.empty(NW, dtype=int)
    for j in range(NW):
        if j and not jump[j]: i = (i + 1) % NW
        elif j: i = starts[j]
        seq[j] = i
    Wt[b] = np.bincount(seq, minlength=NW)
SEGS = ['2023H2', '2024', '2025', '2026']


def wk(v, mask=None):
    """weekly sums and counts of v over finite entries (and mask)"""
    v = np.asarray(v, float); ok = np.isfinite(v)
    if mask is not None: ok &= np.asarray(mask)
    return np.bincount(weeks[ok], weights=v[ok], minlength=NW), np.bincount(weeks[ok], minlength=NW).astype(float)


def bmean(v, mask=None):
    s, c = wk(v, mask)
    with np.errstate(invalid='ignore', divide='ignore'):
        return (s.sum() / c.sum() if c.sum() else np.nan), (Wt @ s) / (Wt @ c)


def ci(x):
    x = x[np.isfinite(x)]
    return (np.nan, np.nan) if len(x) < B * 0.9 else tuple(np.percentile(x, [2.5, 97.5]))


def ret(w, d, k):
    """per-day net return of direction array d (+1/-1/0) in window w at cost k"""
    d = np.asarray(d, float)
    return np.where(d > 0, P[f'rl_{w}_{k}'].values, np.where(d < 0, P[f'rs_{w}_{k}'].values, np.nan))


def evaluate(name, w, rule_dir, evaluable, pv_dir=None, long_only=False):
    """rule_dir: +1/-1/0 per day; evaluable: bool; pv_dir: array (price version) or None = same-direction unconditional"""
    ev = np.asarray(evaluable) & P[f'ok_{w}'].values
    rd = np.where(ev, np.nan_to_num(np.asarray(rule_dir, float)), 0.0)
    if long_only: rd = np.where(rd > 0, rd, 0.0)
    out = {'cell': name, 'win': w, 'n_eval': int(ev.sum()), 'n': int((rd != 0).sum()), 'n_long': int((rd > 0).sum()), 'n_short': int((rd < 0).sum())}
    out['rate'] = out['n'] / max(out['n_eval'], 1)
    if out['n'] < 30:
        out['note'] = 'untestable (<30 triggers)'; return out
    r = {k: ret(w, rd, k) for k in ('k0', 'k05', 'k1')}
    for k in r: out[k] = bmean(r[k])[0] * 1e4
    m, bs = bmean(r['k05']); out['k05_lo'], out['k05_hi'] = [x * 1e4 for x in ci(bs)]
    L = np.where(ev, P[f'rl_{w}_k05'].values, np.nan); S = np.where(ev, P[f'rs_{w}_k05'].values, np.nan)
    if pv_dir is None:
        mL, bL = bmean(L); mS, bS = bmean(S)
        if long_only: mS, bS = 0.0, np.zeros(B)
        _, cL = wk(np.ones(len(P)), rd > 0); _, cS = wk(np.ones(len(P)), rd < 0)
        nL, nS = Wt @ cL, Wt @ cS
        pv_m = (cL.sum() * mL + cS.sum() * (mS if cS.sum() else 0)) / (cL.sum() + cS.sum())
        with np.errstate(invalid='ignore'):
            pv_b = (nL * bL + nS * np.where(nS > 0, bS, 0)) / (nL + nS)
        pvr = None
    else:
        pd_ = np.where(ev, np.nan_to_num(np.asarray(pv_dir, float)), 0.0)
        if long_only: pd_ = np.where(pd_ > 0, pd_, 0.0)
        pvr = ret(w, pd_, 'k05'); pv_m, pv_b = bmean(pvr)
        un = ret(w, np.where(rd == 0, pd_, 0.0), 'k05'); um, ub = bmean(un)
        out['trig_minus_untrig'] = (m - um) * 1e4; out['tmu_lo'], out['tmu_hi'] = [x * 1e4 for x in ci(bs - ub)]
    out['pv'] = pv_m * 1e4
    d = bs - pv_b; out['delta'] = (m - pv_m) * 1e4; out['d_lo'], out['d_hi'] = [x * 1e4 for x in ci(d)]
    out['t'] = (m - pv_m) / np.nanstd(d)
    mL, bL = bmean(L); out['minus_long'] = (m - mL) * 1e4; out['ml_lo'], out['ml_hi'] = [x * 1e4 for x in ci(bs - bL)]
    pos = 0
    for s in SEGS:
        sm = (P.seg == s).values; x = r['k05'][sm]; x = x[np.isfinite(x)]
        if pvr is None:
            lm, sm_ = np.nanmean(L[sm]), np.nanmean(S[sm]); d_ = rd[sm]
            pvs = ((d_ > 0).sum() * lm + ((d_ < 0).sum() * sm_ if (d_ < 0).any() else 0)) / max((d_ != 0).sum(), 1)
        else:
            pvs = np.nanmean(pvr[sm]) if np.isfinite(pvr[sm]).any() else np.nan
        out[f'n_{s}'] = len(x); out[f'r_{s}'] = x.mean() * 1e4 if len(x) else np.nan
        out[f'd_{s}'] = (x.mean() - pvs) * 1e4 if len(x) >= 5 else np.nan
        pos += bool(len(x) >= 5 and x.mean() - pvs > 0)
    out['seg_pos'] = pos
    x = np.sort(r['k05'][np.isfinite(r['k05'])]); kk = int(np.ceil(0.01 * len(x))); out['ex_best1pct'] = x[:-kk].mean() * 1e4
    out['gate'] = bool(out['delta'] > 0 and out['d_lo'] > 0 and out['k05'] > 0 and out['k1'] > 0 and pos >= 3)
    return out


el = np.ones(len(P), bool)
sg = lambda c: np.sign(P[c].values)
fin = lambda *cs: np.all([np.isfinite(P[c].values.astype(float)) for c in cs], axis=0)
gneg = P.gex.values < 0
big = P.m_pm.abs().values >= P.abs_m_pm_q80.values
lowg = P.g_norm.values <= P.g_norm_q33.values; highg = P.g_norm.values >= P.g_norm_q67.values
nearP = P.d_put.values <= P.d_put_q20.values; nearC = P.d_call.values <= P.d_call_q20.values
bigF = P.F_am.abs().values >= P.abs_F_am_q80.values
kd = P.kdist.values
CELLS = {  # name: (window, rule_dir, evaluable, pv_dir or None)
    'G1':  ('W3', np.where(gneg, sg('m_pm'), 0), fin('gex', 'm_pm'), sg('m_pm')),
    'G2a': ('W2', np.where(lowg, sg('m_am'), 0), fin('g_norm', 'g_norm_q33', 'm_am'), sg('m_am')),
    'G2b': ('W2', np.where(highg, -sg('m_am'), 0), fin('g_norm', 'g_norm_q67', 'm_am'), sg('m_am')),
    'G3':  ('W4', np.where(lowg, sg('m_gap'), 0), fin('g_norm', 'g_norm_q33', 'm_gap'), sg('m_gap')),
    'G4':  ('W2', -P.above_flip.values * sg('m_am'), fin('above_flip', 'm_am'), sg('m_am')),
    'G5a': ('W2', np.where(nearP & ~nearC, 1, 0), fin('d_put', 'd_call', 'd_put_q20', 'd_call_q20'), None),
    'G5b': ('W2', np.where(nearC & ~nearP, -1, 0), fin('d_put', 'd_call', 'd_put_q20', 'd_call_q20'), None),
    'G6':  ('W2', np.where(bigF, sg('F_am'), 0), fin('F_am', 'abs_F_am_q80', 'm_am'), sg('m_am')),
    'G7':  ('W1', sg('F5'), fin('F5', 'm_gap'), sg('m_gap')),
    'G8':  ('W2', np.where(P.h_w7.values <= P.h_w7_q33.values, sg('m_am'), 0), fin('h_w7', 'h_w7_q33', 'm_am'), sg('m_am')),
    'G9':  ('W2', -sg('e_iv'), fin('e_iv'), None),
    'G10': ('W4', np.where(P.skew25.values < P.skew25_q50.values, 1, 0), fin('skew25', 'skew25_q50'), None),
    'G11': ('W3', np.where(P.has_exp.values.astype(bool) & (np.abs(kd) >= 0.001), np.sign(kd), 0), fin('kdist'), None),
    'G12': ('W3', np.where(gneg & big, sg('m_pm'), 0), fin('gex', 'm_pm', 'abs_m_pm_q80'), np.where(big, sg('m_pm'), 0)),
}
if __name__ == '__main__':
    print('eligible days', len(P), 'weeks', NW)
    print('avg half-spread bp per window:', {w: round(P[f'hs_{w}'].mean(), 2) for w in ('W1', 'W2', 'W3', 'W4')})
    print('unconditional long k0/k05/k1 bp:', {w: [round(P[f'rl_{w}_{k}'].mean() * 1e4, 1) for k in ('k0', 'k05', 'k1')] for w in ('W1', 'W2', 'W3', 'W4')})
    print('sd of window long return bp:', {w: round(P[f'rl_{w}_k05'].std() * 1e4) for w in ('W1', 'W2', 'W3', 'W4')})
    print('GEX<0 rate', gneg.mean().round(3), 'by seg', P.groupby('seg').apply(lambda x: (x.gex < 0).mean()).round(2).to_dict())
    print('above_flip>0 rate', (P.above_flip > 0).mean().round(3), '| sign(gex)==sign(gex_bs_1155)', (np.sign(P.gex) == P.above_flip).mean().round(3))
    print('w7 am signed share', P.w7_am_signed_share.mean().round(3), 'multi share', P.w7_am_multi_share.mean().round(3))
    print('sign(F_am)==sign(m_am)', (sg('F_am') == sg('m_am'))[fin('F_am', 'm_am')].mean().round(3), '| sign(F5)==sign(m_gap)', (sg('F5') == sg('m_gap'))[fin('F5', 'm_gap')].mean().round(3))
    res = pd.DataFrame([evaluate(n, *c) for n, c in CELLS.items()]).set_index('cell')
    res.to_csv(os.path.join(OUT, 'cells.csv'))
    c1 = ['win', 'n', 'rate', 'k0', 'k05', 'k05_lo', 'k05_hi', 'k1', 'pv', 'delta', 'd_lo', 'd_hi', 't', 'seg_pos', 'gate']
    print('\n== main cells (bp) =='); print(res[c1].round(2).to_string())
    c2 = ['n_long', 'n_short', 'trig_minus_untrig', 'tmu_lo', 'tmu_hi', 'minus_long', 'ml_lo', 'ml_hi', 'ex_best1pct'] + [f'{a}_{s}' for s in SEGS for a in ('n', 'r', 'd')]
    print(res[c2].round(1).to_string())
    lo = pd.DataFrame([evaluate(n, *c, long_only=True) for n, c in CELLS.items()]).set_index('cell'); lo.to_csv(os.path.join(OUT, 'cells_long_only.csv'))
    print('\n== long-only expression =='); print(lo[[c for c in c1 if c in lo]].round(2).to_string())
    # ---- legs / reported subsets and variants
    am = sg('m_am'); F = sg('F_am')
    sub = {
        'G4 below-flip leg (follow)': ('W2', np.where(P.above_flip.values < 0, am, 0), fin('above_flip', 'm_am'), am),
        'G4 above-flip leg (fade)': ('W2', np.where(P.above_flip.values > 0, -am, 0), fin('above_flip', 'm_am'), am),
        'G9 long leg (e<0)': ('W2', np.where(P.e_iv.values < 0, 1, 0), fin('e_iv'), None),
        'G9 short leg (e>0)': ('W2', np.where(P.e_iv.values > 0, -1, 0), fin('e_iv'), None),
        'G6 subset sign(F)!=sign(m_am)': ('W2', np.where(bigF & (F != am), F, 0), fin('F_am', 'abs_F_am_q80', 'm_am'), am),
        'G6v every day follow sign(F)': ('W2', F, fin('F_am', 'abs_F_am_q80', 'm_am'), am),
        'G6v incl multi-leg': ('W2', np.where(P.F_am_all.abs().values >= P.abs_F_am_all_q80.values, sg('F_am_all'), 0), fin('F_am_all', 'abs_F_am_all_q80', 'm_am'), am),
        'G6v w7+dte0': ('W2', np.where(P.F_am_d0.abs().values >= P.abs_F_am_d0_q80.values, sg('F_am_d0'), 0), fin('F_am_d0', 'abs_F_am_d0_q80', 'm_am'), am),
        'G7 subset sign(F5)!=sign(m_gap)': ('W1', np.where(sg('F5') != sg('m_gap'), sg('F5'), 0), fin('F5', 'm_gap'), sg('m_gap')),
        'G11 placebo next-expiry K*': ('W3', np.where(np.abs(P.kdist_pl.values) >= 0.001, np.sign(P.kdist_pl.values), 0), fin('kdist_pl'), None),
    }
    sr = pd.DataFrame([evaluate(n, *c) for n, c in sub.items()]).set_index('cell'); sr.to_csv(os.path.join(OUT, 'subsets.csv'))
    print('\n== legs / subsets / report variants =='); print(sr[[c for c in c1 if c in sr]].round(2).to_string())
    # ---- RV20 placebo
    rp = P.rv20_pct.values; g1rate = np.nanmean(gneg[fin('gex', 'm_pm')])
    pl = {
        'PL G1 (RV pct >= 1-rate)': ('W3', np.where(rp >= 1 - g1rate, sg('m_pm'), 0), fin('rv20_pct', 'm_pm'), sg('m_pm')),
        'PL G2a (RV high tercile, follow)': ('W2', np.where(rp >= 2 / 3, am, 0), fin('rv20_pct', 'm_am'), am),
        'PL G2b (RV low tercile, fade)': ('W2', np.where(rp <= 1 / 3, -am, 0), fin('rv20_pct', 'm_am'), am),
        'PL G3 (RV high tercile)': ('W4', np.where(rp >= 2 / 3, sg('m_gap'), 0), fin('rv20_pct', 'm_gap'), sg('m_gap')),
        'PL G8 (RV low tercile)': ('W2', np.where(rp <= 1 / 3, am, 0), fin('rv20_pct', 'm_am'), am),
        'PL G8 (RV high tercile)': ('W2', np.where(rp >= 2 / 3, am, 0), fin('rv20_pct', 'm_am'), am),
        'PL G10 (RV below median)': ('W4', np.where(rp < 0.5, 1, 0), fin('rv20_pct'), None),
        'PL G12 (RV high & big move)': ('W3', np.where((rp >= 1 - g1rate) & big, sg('m_pm'), 0), fin('rv20_pct', 'm_pm', 'abs_m_pm_q80'), np.where(big, sg('m_pm'), 0)),
    }
    pr = pd.DataFrame([evaluate(n, *c) for n, c in pl.items()]).set_index('cell'); pr.to_csv(os.path.join(OUT, 'placebo_rv.csv'))
    print('\n== RV20 placebo =='); print(pr[[c for c in c1 if c in pr]].round(2).to_string())
    # ---- factor correlations (Spearman)
    fc = ['gex', 'g_norm', 'gex_bs_1155', 'd_put', 'd_call', 'F_am', 'F5', 'h_w7', 'e_iv', 'skew25', 'iv30', 'rv20', 'm_am']
    cm = P[fc].corr(method='spearman'); cm.to_csv(os.path.join(OUT, 'factor_corr.csv'))
    print('\n== Spearman =='); print(cm.round(2).to_string())
    print('G2 trigger overlap QQQ-ADV vs TQQQ-ADV normalisation: low tercile', (lowg & (P.g_norm_tqqq <= P.g_norm_tqqq_q33).values).sum() / max(lowg.sum(), 1),
          'high', (highg & (P.g_norm_tqqq >= P.g_norm_tqqq_q67).values).sum() / max(highg.sum(), 1))
    # ---- mechanism checks (QQQ, underlying_1m)
    Q = pd.read_parquet(os.path.join(CACHE, 'qqq_30m.parquet')); Q = Q[(Q.index >= LO) & (Q.index <= HI)].reindex(P.index)
    cols = [f'{h:02d}:{m:02d}' for h in range(9, 17) for m in (0, 30)][1:-1]; R = np.log(Q[cols]).diff(axis=1).iloc[:, 1:].values   # 13 half-hours
    def pooled(mask, x, y):          # weekly sufficient statistics -> corr and slope, with bootstrap
        ok = np.isfinite(x) & np.isfinite(y) & mask
        st = np.array([np.bincount(weeks[ok], weights=v[ok], minlength=NW) for v in (np.ones(len(x)), x, y, x * x, y * y, x * y)])
        def f(s):
            n, sx, sy, sxx, syy, sxy = s
            cov = sxy / n - sx * sy / n ** 2; vx = sxx / n - (sx / n) ** 2; vy = syy / n - (sy / n) ** 2
            return cov / np.sqrt(vx * vy), cov / vx
        return f(st.sum(1)), f(st @ Wt.T), int(ok.sum())
    def acf(mask):                   # pairs (r_j, r_j+1) within day -> stack by repeating weeks
        x = R[:, :-1]; y = R[:, 1:]; n = x.shape[1]; ok = np.isfinite(x) & np.isfinite(y) & mask[:, None]
        wkk = np.repeat(weeks[:, None], n, 1)
        st = np.array([np.bincount(wkk[ok], weights=v[ok], minlength=NW) for v in (np.ones_like(x), x, y, x * x, y * y, x * y)])
        def f(s):
            nn, sx, sy, sxx, syy, sxy = s
            cov = sxy / nn - sx * sy / nn ** 2
            return cov / np.sqrt((sxx / nn - (sx / nn) ** 2) * (syy / nn - (sy / nn) ** 2))
        return f(st.sum(1)), f(st @ Wt.T), int(mask.sum())
    ev = fin('g_norm', 'g_norm_q33')
    groups = {'low g tercile': lowg & ev, 'mid': ev & ~lowg & ~highg, 'high g tercile': highg & ev, 'GEX<0': gneg & fin('gex'), 'GEX>=0': ~gneg & fin('gex')}
    print('\n== mechanism 1: pooled lag-1 autocorrelation of 30-min QQQ returns ==')
    A = {k: acf(m) for k, m in groups.items()}
    for k, (p, b, n) in A.items(): print(f'{k:16s} days {n:4d} acf {p:+.4f}  [{ci(b)[0]:+.4f}, {ci(b)[1]:+.4f}]')
    for a, b_ in (('low g tercile', 'high g tercile'), ('GEX<0', 'GEX>=0')):
        d = A[a][1] - A[b_][1]; print(f'  {a} - {b_}: {A[a][0] - A[b_][0]:+.4f} [{ci(d)[0]:+.4f}, {ci(d)[1]:+.4f}]')
    print('== mechanism 2: slope of last-30-min return (15:30->16:00) on prev close->15:30 ==')
    x = np.log(Q['15:30'].values / P.S_prev.values); y = np.log(Q['16:00'].values / Q['15:30'].values)
    Bm = {k: pooled(m, x, y) for k, m in groups.items()}
    for k, (p, b, n) in Bm.items(): print(f'{k:16s} days {n:4d} slope {p[1]:+.4f} [{ci(b[1])[0]:+.4f}, {ci(b[1])[1]:+.4f}]  corr {p[0]:+.3f}')
    for a, b_ in (('low g tercile', 'high g tercile'), ('GEX<0', 'GEX>=0')):
        d = Bm[a][1][1] - Bm[b_][1][1]; print(f'  {a} - {b_}: {Bm[a][0][1] - Bm[b_][0][1]:+.4f} [{ci(d)[0]:+.4f}, {ci(d)[1]:+.4f}]')
    allm = np.ones(len(P), bool); p, b, n = pooled(allm, x, y); print(f'all days slope {p[1]:+.4f} [{ci(b[1])[0]:+.4f}, {ci(b[1])[1]:+.4f}]'); p, b, n = acf(allm); print(f'all days acf {p:+.4f} [{ci(b)[0]:+.4f}, {ci(b)[1]:+.4f}]')
