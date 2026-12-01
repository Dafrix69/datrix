"""P-0050 leader lead: NVDA 5-min last-trade return -> SOXL next bar (spec proposals/P-0050.md, sections 2-7).
Data only via levetf_common.load_bars (train only; the wall is the first step inside the loader and is re-applied here)."""
import os, sys
import numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..'))
from levetf_common import load_bars, WALL
OUT = os.path.join(HERE, 'P-0050_tables'); os.makedirs(OUT, exist_ok=True)
NY = 'America/New_York'
M = 2; SPLIT = pd.Timestamp('2024-09-01', tz=NY); NB = 10000; SEED = 50
MINC = 50; LOOK = 60; MINHIST = 20
B5 = pd.Timedelta(minutes=5)
pd.set_option('display.width', 280); pd.set_option('display.max_columns', 80); pd.set_option('display.max_rows', 400)

TR, BA = {}, {}
for s in ('NVDA', 'TSLA', 'SOXL', 'SOXS', 'TSLL'):
    d = load_bars(s, 'TRADES'); TR[s] = d[d.index < WALL].copy()          # time wall: first step after reading
for s in ('SOXL', 'SOXS', 'TSLL'):
    d = load_bars(s, 'BID_ASK'); d = d[d.index < WALL].copy()             # time wall: first step after reading
    d['ok'] = (d['bid'] > 0) & (d['half'] >= 0) & (d['half'] / d['mid'] <= 0.02)
    BA[s] = d


def tmin(ix):
    return ix.hour * 60 + ix.minute


def pt_ret(sym, col='close'):
    """point-to-point return over bar t using `col`, valid only if t and t-1 are contiguous, same session, both count >= MINC"""
    d = TR[sym]
    prev = d.index.to_series().shift(1)
    ok = ((d.index.to_series() - prev) == B5) & (d['sess'] == d['sess'].shift(1)) & (d['count'] >= MINC) & (d['count'].shift(1) >= MINC)
    r = (d[col] / d[col].shift(1) - 1).where(ok)
    return r


CYCLES = np.array(sorted(TR['NVDA']['cycle'].unique()))
ALLWK = pd.Series(pd.to_datetime(CYCLES)).dt.isocalendar()
WEEKS = np.array(sorted(set((ALLWK['year'].astype(int) * 100 + ALLWK['week'].astype(int)).values))); W = len(WEEKS); WPOS = {w: i for i, w in enumerate(WEEKS)}
rng = np.random.default_rng(SEED)
IDX = np.empty((NB, W), dtype=np.int64); IDX[:, 0] = rng.integers(0, W, NB)
_new = rng.random((NB, W)) < 0.25; _jump = rng.integers(0, W, (NB, W))
for j in range(1, W):
    IDX[:, j] = np.where(_new[:, j], _jump[:, j], (IDX[:, j - 1] + 1) % W)
MULT = np.zeros((NB, W)); np.add.at(MULT, (np.repeat(np.arange(NB), W), IDX.ravel()), 1.0)


def wk_of(c):
    iso = pd.Series(pd.to_datetime(c)).dt.isocalendar()
    return (iso['year'].astype(int) * 100 + iso['week'].astype(int)).values


def wsum(values, weeks):
    out = np.zeros(W); np.add.at(out, [WPOS[w] for w in weeks], values); return out


def comm(px, alt):
    return (1.0 if alt else np.maximum(1.0, 0.005 * 10000.0 / px)) / 10000.0


def ret(emid, ehalf, xmid, xhalf, side, k, alt=False):
    """side: array of +1 (long) / -1 (short)"""
    bl = emid + k * ehalf; sl = xmid - k * xhalf
    ss = emid - k * ehalf; bs = xmid + k * xhalf
    r = np.where(side > 0, sl / bl - 1, 1 - bs / ss)
    c = np.where(side > 0, comm(bl, alt) + comm(sl, alt), comm(ss, alt) + comm(bs, alt))
    return r - (c if k > 0 else 0.0)


def signals(sig, win, pct, hold):
    """returns DataFrame of triggers (non-overlapping) for signal symbol `sig` in window win ('PRE' or 'RTH1')."""
    x = pt_ret(sig).dropna()
    t = tmin(x.index)
    if win == 'PRE':
        inw = (t >= 245) & (t <= 555)
        last_sig = 555 - 5 * (hold - 1)
    else:
        inw = (t >= 575) & (t <= 620); last_sig = 620
    x = x[inw]
    brk = x.abs() > 0.10
    if brk.any(): print('  break-protection bars dropped:', list(x.index[brk]))
    x = x[~brk]
    df = pd.DataFrame({'x': x, 'cycle': TR[sig].loc[x.index, 'cycle'], 't': tmin(x.index)})
    by = {c: g['x'].abs().values for c, g in df.groupby('cycle')}
    th = {}
    for i, c in enumerate(CYCLES):
        if i < MINHIST: continue
        h = [by[cc] for cc in CYCLES[max(0, i - LOOK):i] if cc in by]
        if h: th[c] = np.quantile(np.concatenate(h), pct)
    df['th'] = df['cycle'].map(th)
    df['trig'] = df['x'].abs() >= df['th']
    cand = df[df['trig'] & (df['t'] <= last_sig)]
    keep = []; free_at = None
    for ts in cand.index:
        if free_at is not None and ts < free_at: continue
        keep.append(ts); free_at = ts + B5 * (1 + hold)
    out = cand.loc[keep].copy()
    out['sig_ts'] = out.index; out['E_ts'] = out.index + B5; out['X_ts'] = out.index + B5 * (1 + hold)
    out['s'] = np.sign(out['x']).astype(int)
    return out.reset_index(drop=True), df


def attach(tr, up_v, dn_v, dn_side):
    """vehicle & side per trade: up -> long up_v; down -> dn_side on dn_v"""
    tr = tr.copy()
    tr['veh'] = np.where(tr['s'] > 0, up_v, dn_v); tr['side'] = np.where(tr['s'] > 0, 1, dn_side)
    for nm, col in (('E', 'E_ts'), ('X', 'X_ts')):
        for f in ('mid', 'half', 'ok'):
            v = np.full(len(tr), np.nan, dtype=object if f == 'ok' else float)
            for veh in tr['veh'].unique():
                m = (tr['veh'] == veh).values
                v[m] = BA[veh][f].reindex(tr.loc[m, col]).values
            tr[f'{nm}_{f}'] = v
        tr[f'{nm}_ok'] = tr[f'{nm}_ok'].fillna(False).astype(bool)
        tr[f'{nm}_mid'] = tr[f'{nm}_mid'].astype(float); tr[f'{nm}_half'] = tr[f'{nm}_half'].astype(float)
    tr['wk'] = wk_of(tr['cycle']); tr['slot'] = tmin(pd.DatetimeIndex(tr['E_ts']))
    return tr


_piv = {}


def piv(veh):
    if veh not in _piv:
        b = BA[veh]; t = tmin(b.index); b = b[(t >= 240) & (t < 660)].copy(); b['slot'] = tmin(b.index)
        _piv[veh] = dict(mid=b.pivot(index='cycle', columns='slot', values='mid'), half=b.pivot(index='cycle', columns='slot', values='half'),
                         ok=b.pivot(index='cycle', columns='slot', values='ok').fillna(False).astype(bool))
    return _piv[veh]


_bc = {}


def bench_weeks(veh, side, slot, hold, k, alt):
    key = (veh, side, slot, hold, k, alt)
    if key not in _bc:
        P = piv(veh); xs = slot + 5 * hold
        if slot not in P['mid'].columns or xs not in P['mid'].columns:
            _bc[key] = (np.zeros(W), np.zeros(W))
        else:
            good = (P['ok'][slot] & P['ok'][xs]).values
            r = ret(P['mid'][slot].values[good], P['half'][slot].values[good], P['mid'][xs].values[good], P['half'][xs].values[good], np.full(good.sum(), side), k, alt)
            wk = wk_of(P['mid'].index[good])
            _bc[key] = (wsum(r, wk), wsum(np.ones(len(r)), wk))
    return _bc[key]


def cell(t, k, hold, alt=False):
    t = t.copy()
    good = t['E_ok'] & t['X_ok']
    nun = int((~good).sum()); t = t[good].copy()
    if t.empty: return None
    t['rc'] = ret(t['E_mid'].values, t['E_half'].values, t['X_mid'].values, t['X_half'].values, t['side'].values, k, alt)
    t['w'] = 1.0 / t.groupby('cycle')['rc'].transform('count')
    bas = t.groupby('cycle').agg(r=('rc', 'mean'), tot=('rc', 'sum'), wk=('wk', 'first'), n=('rc', 'count'), ets=('E_ts', 'min'))
    A = wsum(bas['r'].values, bas['wk'].values); N = wsum(np.ones(len(bas)), bas['wk'].values)
    Nb = MULT @ N; Nb = np.where(Nb > 0, Nb, np.nan); bm = (MULT @ A) / Nb
    mean = bas['r'].mean(); bench = 0.0; bench_b = np.zeros(NB)
    for (veh, side, slot), g in t.groupby(['veh', 'side', 'slot']):
        U, C = bench_weeks(veh, int(side), int(slot), hold, k, alt)
        if C.sum() == 0: continue
        bench += g['w'].sum() / len(bas) * (U.sum() / C.sum())
        Cb = MULT @ C
        bench_b += (MULT @ wsum(g['w'].values, g['wk'].values)) / Nb * ((MULT @ U) / np.where(Cb > 0, Cb, np.nan))
    db = bm - bench_b; a = 100 * 0.05 / M / 2
    q = lambda x, p: np.nanpercentile(x, p) * 1e4
    return dict(n=len(bas), n_tr=len(t), unfill=nun, mean=mean * 1e4, tot=bas['tot'].mean() * 1e4, lo=q(bm, 2.5), hi=q(bm, 97.5), loB=q(bm, a), hiB=q(bm, 100 - a),
                p1=np.nanmean(bm <= 0), se=np.nanstd(bm) * 1e4, sd=bas['r'].std() * 1e4, win=(bas['r'] > 0).mean() * 100,
                uncond=bench * 1e4, delta=(mean - bench) * 1e4, d_lo=q(db, 2.5), d_hi=q(db, 97.5), d_p1=np.nanmean(db <= 0), bas=bas, t=t)


def summarize(t, label, hold=1, full=False):
    c0 = cell(t, 0.0, hold); c05 = cell(t, 0.5, hold); c1 = cell(t, 1.0, hold); ca = cell(t, 0.5, hold, alt=True); ca1 = cell(t, 1.0, hold, alt=True)
    if c05 is None: print(label, 'no trades'); return None
    b = c05['bas']; h1 = b[b['ets'] < SPLIT]['r']; h2 = b[b['ets'] >= SPLIT]['r']
    row = dict(cell=label, n=c05['n'], trig_pct=100 * c05['n'] / len(CYCLES), n_tr=c05['n_tr'], unfill=c05['unfill'],
               k0=c0['mean'], k0_lo=c0['lo'], k0_hi=c0['hi'], k0_p1=c0['p1'], k05=c05['mean'], lo95=c05['lo'], hi95=c05['hi'], loB=c05['loB'], hiB=c05['hiB'], p1=c05['p1'],
               k1=c1['mean'], k1_lo=c1['lo'], k1_hi=c1['hi'], sd=c05['sd'], se=c05['se'], unc=c05['uncond'], dlt=c05['delta'], d_lo=c05['d_lo'], d_hi=c05['d_hi'], d_p1=c05['d_p1'],
               k0_dlt=c0['delta'], k0_dlo=c0['d_lo'], k0_dhi=c0['d_hi'], alt_k05=ca['mean'], alt_lo=ca['lo'], alt_hi=ca['hi'], alt_k1=ca1['mean'],
               h1=h1.mean() * 1e4, n_h1=len(h1), h2=h2.mean() * 1e4, n_h2=len(h2), drop5=b['r'].sort_values().iloc[:-5].mean() * 1e4 if len(b) > 5 else np.nan, tot_k05=c05['tot'])
    for y in (2023, 2024, 2025):
        row[f'y{y}'] = b['r'][pd.to_datetime(b.index).year == y].mean() * 1e4; row[f'n{y}'] = int((pd.to_datetime(b.index).year == y).sum())
    row['_c05'] = c05; row['_c1'] = c1; row['_ca'] = ca; row['_ca1'] = ca1
    return row


def show(rows, title, gates=False):
    rows = [r for r in rows if r is not None]
    R = pd.DataFrame([{k: v for k, v in r.items() if not k.startswith('_')} for r in rows])
    print(f'\n===== {title} =====')
    print(R[['cell', 'n', 'trig_pct', 'n_tr', 'unfill', 'k0', 'k0_lo', 'k0_hi', 'k0_p1', 'k05', 'lo95', 'hi95', 'loB', 'hiB', 'p1', 'k1', 'k1_lo', 'k1_hi', 'sd', 'se']].round(2).to_string(index=False))
    print(R[['cell', 'unc', 'dlt', 'd_lo', 'd_hi', 'd_p1', 'k0_dlt', 'k0_dlo', 'k0_dhi', 'alt_k05', 'alt_lo', 'alt_hi', 'alt_k1', 'h1', 'n_h1', 'h2', 'n_h2', 'drop5', 'tot_k05', 'y2023', 'n2023', 'y2024', 'n2024', 'y2025', 'n2025']].round(2).to_string(index=False))
    return R


print('=== P-0050 training evidence ===')
print('cycles', len(CYCLES), 'weeks', W, CYCLES[0], '->', CYCLES[-1])

# ---------------- main cells ----------------
sigN, dfN = signals('NVDA', 'PRE', 0.95, 1)
print(f"NVDA PRE valid signal bars {len(dfN)}, with threshold {int(dfN['th'].notna().sum())}, triggered bars {int(dfN['trig'].sum())} ({100*dfN['trig'].sum()/dfN['th'].notna().sum():.2f}%), trades after non-overlap {len(sigN)}")
print('threshold bp: mean', round(dfN['th'].mean() * 1e4, 1), 'min', round(dfN['th'].min() * 1e4, 1), 'max', round(dfN['th'].max() * 1e4, 1), '; |x| at trigger mean', round(sigN['x'].abs().mean() * 1e4, 1), 'median', round(sigN['x'].abs().median() * 1e4, 1))
print('up / down triggers:', int((sigN['s'] > 0).sum()), int((sigN['s'] < 0).sum()), ' trades per triggered cycle: ', sigN.groupby('cycle').size().describe().round(2).to_dict())
print('trigger by hour:', sigN.groupby(sigN['t'] // 60).size().to_dict())
LS = attach(sigN, 'SOXL', 'SOXL', -1); LO = attach(sigN, 'SOXL', 'SOXS', 1)
for nm, t in (('LS', LS), ('LO', LO)):
    print(nm, 'entry / exit half-spread bp mean, median by vehicle:')
    print(t.assign(hE=t['E_half'] / t['E_mid'] * 1e4, hX=t['X_half'] / t['X_mid'] * 1e4).groupby('veh')[['hE', 'hX']].agg(['mean', 'median']).round(2).to_string())
rLS = summarize(LS, 'LS'); rLO = summarize(LO, 'LO')
R = show([rLS, rLO], 'MAIN 2 cells (per-cycle mean of trades, bp per trade)')
early = lambda t: t[t['t'] < 420]; late = lambda t: t[t['t'] >= 420]
seg = [summarize(early(LS), 'LS early 04:05-06:55'), summarize(late(LS), 'LS late 07:00-09:15'), summarize(early(LO), 'LO early'), summarize(late(LO), 'LO late')]
show(seg, 'REPORT by sub-window')
print('\n-- gates --')
for r, e, l in ((rLS, seg[0], seg[1]), (rLO, seg[2], seg[3])):
    G = dict(G0=r['n'] >= 30, G1=(r['k05'] > 0) and (r['lo95'] > 0), G2=r['dlt'] > 0, G3=r['k1'] > 0, G4=(r['h1'] > 0) and (r['h2'] > 0), G5=(e['k05'] > 0) and (l['k05'] > 0),
             G6=(r['alt_k05'] > 0) and (r['alt_lo'] > 0) and (r['alt_k1'] > 0))
    print(r['cell'], G, 'GATE', all(G.values()))
R.to_csv(os.path.join(OUT, 'main.csv'), index=False)
LS.to_parquet(os.path.join(OUT, 'trades_LS.parquet')); LO.to_parquet(os.path.join(OUT, 'trades_LO.parquet'))

show([summarize(LS[LS['s'] > 0], 'LS up -> long SOXL'), summarize(LS[LS['s'] < 0], 'LS down -> short SOXL'), summarize(LO[LO['s'] < 0], 'LO down -> long SOXS')], 'REPORT up / down legs')

# ---------------- control cells ----------------
sigT, dfT = signals('TSLA', 'PRE', 0.95, 1)
print(f"\nTSLA PRE trades {len(sigT)}; |x| at trigger mean {sigT['x'].abs().mean()*1e4:.1f}")
CT = attach(sigT, 'TSLL', 'TSLL', -1)
sigR, dfR = signals('NVDA', 'RTH1', 0.95, 1)
print(f"NVDA RTH first hour trades {len(sigR)}; |x| at trigger mean {sigR['x'].abs().mean()*1e4:.1f}")
CR = attach(sigR, 'SOXL', 'SOXL', -1)
show([summarize(CT, 'CTRL TSLA->TSLL PRE'), summarize(early(CT), 'CTRL TSLA->TSLL early'), summarize(late(CT), 'CTRL TSLA->TSLL late'), summarize(CR, 'CTRL NVDA->SOXL RTH 1h')], 'REPORT control cells (long/short)')

# ---------------- dose and decay ----------------
rows = []
for p in (0.90, 0.99):
    sg, _ = signals('NVDA', 'PRE', p, 1); rows.append(summarize(attach(sg, 'SOXL', 'SOXL', -1), f'LS pct {int(p*100)}'))
show(rows, 'REPORT dose (threshold percentile)')
rows = []
for h in (2, 3):
    sg, _ = signals('NVDA', 'PRE', 0.95, h); rows.append(summarize(attach(sg, 'SOXL', 'SOXL', -1), f'LS hold {h}', hold=h))
show(rows, 'REPORT decay (hold bars)')

# ---------------- mechanism regressions ----------------


def ols_cl(y, X, wk):
    X = np.column_stack([np.ones(len(y))] + list(X)); XtXi = np.linalg.inv(X.T @ X); b = XtXi @ X.T @ y; e = y - X @ b
    meat = np.zeros((X.shape[1], X.shape[1]))
    for g in np.unique(wk):
        m = wk == g; s = X[m].T @ e[m]; meat += np.outer(s, s)
    V = XtXi @ meat @ XtXi
    return b, np.sqrt(np.diag(V))


def panel(sig, veh, win='PRE'):
    xN = pt_ret(sig); xW = pt_ret(sig, 'wap'); xS = pt_ret(veh); mid = BA[veh]['mid'].where(BA[veh]['ok'])
    ix = xN.dropna().index; t = tmin(ix)
    ix = ix[((t >= 245) & (t <= 555)) if win == 'PRE' else ((t >= 575) & (t <= 620))]
    p = pd.DataFrame(index=ix)
    p['xN'] = xN.reindex(ix).values; p['xW'] = xW.reindex(ix).values; p['xS'] = xS.reindex(ix).values
    m0 = mid.reindex(ix).values; mm1 = mid.reindex(ix - B5).values; m1 = mid.reindex(ix + B5).values; m2 = mid.reindex(ix + 2 * B5).values
    p['xB'] = m0 / mm1 - 1; p['yT'] = m2 / m1 - 1; p['yO'] = m1 / m0 - 1
    p['yC'] = xS.reindex(ix + B5).values; p['zC'] = xN.reindex(ix + B5).values; p['zW'] = xW.reindex(ix + B5).values
    p['wk'] = wk_of(TR[sig].loc[ix, 'cycle'].values); p['t'] = tmin(ix)
    return p[p['xN'].abs() <= 0.10]


def reg(p, y, xs, label):
    d = p[[y] + xs + ['wk']].dropna()
    b, se = ols_cl(d[y].values, [d[x].values for x in xs], d['wk'].values)
    parts = [f"{x}: b {b[i+1]:+.4f} (t {b[i+1]/se[i+1]:+.2f}, std-beta {b[i+1]*d[x].std()/d[y].std():+.4f})" for i, x in enumerate(xs)]
    print(f"  {label:<46s} n {len(d):>6d}  " + ' | '.join(parts))


for sig, veh in (('NVDA', 'SOXL'), ('TSLA', 'TSLL')):
    for win in ('PRE', 'RTH1'):
        p = panel(sig, veh, win)
        print(f'\n-- mechanism regressions {sig} -> {veh}, {win} (all valid signal bars; week-clustered t) --')
        print(f"  sd bp: xN {p['xN'].std()*1e4:.1f} xS {p['xS'].std()*1e4:.1f} xB {p['xB'].std()*1e4:.1f} yT {p['yT'].std()*1e4:.1f}; corr(xN, xS) {p[['xN','xS']].dropna().corr().iloc[0,1]:.3f}; "
              f"contemporaneous slope xS~xN {np.polyfit(p[['xN','xS']].dropna()['xN'], p[['xN','xS']].dropna()['xS'], 1)[0]:.3f}")
        reg(p, 'yT', ['xN'], 'T1a tradeable yT ~ xN')
        reg(p, 'yT', ['xN', 'xS'], 'T1b yT ~ xN + xS')
        reg(p, 'yT', ['xN', 'xS', 'xB'], 'T1c yT ~ xN + xS + xB')
        c = p.dropna(subset=['xN', 'xS', 'yC', 'zC'])
        reg(c, 'yC', ['xN', 'xS'], 'T2 fwd  veh close(t+1) ~ xN + xS [common]')
        reg(c, 'zC', ['xS', 'xN'], 'T2 rev  sig close(t+1) ~ xS + xN [common]')
        reg(p, 'yO', ['xN'], 'T3a overlap yO ~ xN (artifact, untradeable)')
        reg(p, 'zW', ['xS'], 'T3b sig wap(t+1)/wap(t) ~ xS (artifact)')
        reg(p, 'zW', ['xS', 'xW'], 'T3b2 zW ~ xS + xW')
        reg(p, 'yC', ['xW'], 'T3c veh close(t+1) ~ sig wap ret')
        reg(p, 'yC', ['xN'], 'T3c2 veh close(t+1) ~ xN (no own control)')
        if win == 'PRE':
            for nm, q in (('early', p[p['t'] < 420]), ('late', p[p['t'] >= 420])):
                reg(q, 'yT', ['xN', 'xS'], f'T1b {nm}')
                cq = q.dropna(subset=['xN', 'xS', 'yC', 'zC'])
                reg(cq, 'yC', ['xN', 'xS'], f'T2 fwd {nm}'); reg(cq, 'zC', ['xS', 'xN'], f'T2 rev {nm}')

# trigger-sample increment: s*yT on s*xS, intercept = follow-direction gross not explained by SOXL's own same-bar return
xS = pt_ret('SOXL')
g = LS[LS['E_ok'] & LS['X_ok']].copy()
g['sy'] = g['s'] * (g['X_mid'] / g['E_mid'] - 1); g['sxS'] = g['s'] * xS.reindex(pd.DatetimeIndex(g['sig_ts'])).values
g = g.dropna(subset=['sy', 'sxS'])
b, se = ols_cl(g['sy'].values, [g['sxS'].values], g['wk'].values)
print(f"\ntrigger-sample increment (LS, n {len(g)}): s*yT = {b[0]*1e4:+.2f} bp (t {b[0]/se[0]:+.2f}) + {b[1]:+.4f} (t {b[1]/se[1]:+.2f}) * s*xS ; mean s*xS {g['sxS'].mean()*1e4:+.1f} bp, mean s*yT {g['sy'].mean()*1e4:+.2f} bp")
print('\n20 largest |x| triggers:')
print(LS.assign(xbp=LS['x'] * 1e4, r0=LS['s'] * (LS['X_mid'] / LS['E_mid'] - 1) * 1e4).sort_values('xbp', key=abs, ascending=False).head(20)[['sig_ts', 'xbp', 'th', 'r0']].round(4).to_string(index=False))
