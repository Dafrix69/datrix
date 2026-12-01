"""P-0043 analyze: training evidence (spec proposals/P-0043.md sections 4-7).
Inputs: P-0043_tables/{panel,trades}.parquet built by P-0043_build.py via levetf_common.load_bars (train only)."""
import os, sys
import numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, 'P-0043_tables')
NY = 'America/New_York'
WALL = pd.Timestamp('2025-11-03 20:00', tz=NY)
MEMBERS = ['TQQQ', 'SOXL', 'TSLL', 'NVDL', 'CONL', 'BITX', 'MSTU']
CELLS = ['PL', 'PS', 'OL', 'OS']
M = 4; SPLIT = pd.Timestamp('2024-09-01', tz=NY); NB = 10000; SEED = 43
pd.set_option('display.width', 280); pd.set_option('display.max_columns', 80); pd.set_option('display.max_rows', 400)

panel = pd.read_parquet(os.path.join(OUT, 'panel.parquet'))
panel = panel[panel['ts'] < WALL].copy()                         # time wall: first step after reading
tr = pd.read_parquet(os.path.join(OUT, 'trades.parquet'))
tr = tr[tr['sig_ts'] < WALL].copy()                              # time wall
tr = tr[tr['E_ts'].isna() | (tr['E_ts'] < WALL)].copy()


def cyc_of(ts):
    return (ts + pd.Timedelta(hours=4)).dt.tz_localize(None).dt.normalize()


def wk_of(c):
    iso = c.dt.isocalendar()
    return (iso['year'].astype(int) * 100 + iso['week'].astype(int)).values


tr['cycle'] = np.where(tr['win'] == 'POST', tr['key'], tr['key']); tr['cycle'] = pd.to_datetime(tr['cycle'])
tr['wk'] = wk_of(tr['cycle'])
allcyc = pd.Series(sorted(panel.loc[panel['win'] != 'RTHDIAG', 'key'].unique()))
NCYC = len(allcyc)
WEEKS = np.array(sorted(set(wk_of(pd.to_datetime(panel.loc[panel['win'] != 'RTHDIAG', 'key'].drop_duplicates()))))); W = len(WEEKS); WPOS = {w: i for i, w in enumerate(WEEKS)}
rng = np.random.default_rng(SEED)
IDX = np.empty((NB, W), dtype=np.int64); IDX[:, 0] = rng.integers(0, W, NB)
_new = rng.random((NB, W)) < 0.25; _jump = rng.integers(0, W, (NB, W))
for j in range(1, W):
    IDX[:, j] = np.where(_new[:, j], _jump[:, j], (IDX[:, j - 1] + 1) % W)
MULT = np.zeros((NB, W)); np.add.at(MULT, (np.repeat(np.arange(NB), W), IDX.ravel()), 1.0)


def wsum(values, weeks):
    out = np.zeros(W); np.add.at(out, [WPOS[w] for w in weeks], values); return out


def comm(px, alt):
    return (1.0 if alt else np.maximum(1.0, 0.005 * 10000.0 / px)) / 10000.0


def ret(emid, ehalf, xmid, xhalf, side, k, alt=False):
    if side > 0:
        bi = emid + k * ehalf; so = xmid - k * xhalf; r = so / bi - 1
    else:
        so = emid - k * ehalf; bi = xmid + k * xhalf; r = 1 - bi / so
    return r - ((comm(bi, alt) + comm(so, alt)) if k > 0 else 0.0)


# pivots for the unconditional benchmark: per (sym, win) -> mid / half / okfill matrices [key x slot]
PIV = {}
for (sym, win), g in panel[panel['win'] != 'RTHDIAG'].groupby(['sym', 'win']):
    PIV[(sym, win)] = dict(mid=g.pivot(index='key', columns='slot', values='mid'), half=g.pivot(index='key', columns='slot', values='half'),
                           ok=g.pivot(index='key', columns='slot', values='okfill').fillna(False).astype(bool))
_bc = {}


def bench_weeks(sym, win, slot, side, k, alt):
    """weekly sums / counts of the unconditional trade: enter at `slot`, exit at the window's forced exit bar, every eligible cycle"""
    key = (sym, win, slot, side, k, alt)
    if key not in _bc:
        P = PIV[(sym, win)]; fx = 47 if win == 'POST' else 162
        if slot not in P['mid'].columns or fx not in P['mid'].columns:
            _bc[key] = (np.zeros(W), np.zeros(W))
        else:
            good = (P['ok'][slot] & P['ok'][fx]).values
            r = ret(P['mid'][slot].values, P['half'][slot].values, P['mid'][fx].values, P['half'][fx].values, side, k, alt)[good]
            wk = wk_of(pd.Series(pd.to_datetime(P['mid'].index[good])))
            _bc[key] = (wsum(r, wk), wsum(np.ones(len(r)), wk))
    return _bc[key]


def cell(t, k, alt=False, hold=False, syms=MEMBERS):
    """t = trades of one cell. hold=True: ignore reversion exit, hold to forced exit bar."""
    t = t[t['sym'].isin(syms)].copy()
    side = int(t['side'].iloc[0]) if len(t) else 1
    xm, xh, xo = (t['F_mid'], t['F_half'], t['F_ok']) if hold else (t['X_mid'], t['X_half'], t['X_ok'])
    good = t['E_ok'] & xo
    t['rc'] = ret(t['E_mid'], t['E_half'], xm, xh, side, k, alt).where(good)
    nun = int((~good).sum())
    t = t[t['rc'].notna()].copy()
    if t.empty: return None
    t['w'] = 1.0 / t.groupby('cycle')['rc'].transform('count')
    bas = t.groupby('cycle').agg(r=('rc', 'mean'), wk=('wk', 'first'), n=('rc', 'count'), ets=('E_ts', 'min'))
    A = wsum(bas['r'].values, bas['wk'].values); N = wsum(np.ones(len(bas)), bas['wk'].values)
    Nb = MULT @ N; Nb = np.where(Nb > 0, Nb, np.nan); bm = (MULT @ A) / Nb
    mean = bas['r'].mean(); bench = 0.0; bench_b = np.zeros(NB)
    for (sym, win, slot), g in t.groupby(['sym', 'win', 'entry_slot']):
        U, C = bench_weeks(sym, win, int(slot), side, k, alt)
        if C.sum() == 0: continue
        bench += g['w'].sum() / len(bas) * (U.sum() / C.sum())
        Cb = MULT @ C
        bench_b += (MULT @ wsum(g['w'].values, g['wk'].values)) / Nb * ((MULT @ U) / np.where(Cb > 0, Cb, np.nan))
    db = bm - bench_b; a = 100 * 0.05 / M / 2
    q = lambda x, p: np.nanpercentile(x, p) * 1e4
    return dict(n=len(bas), n_tr=len(t), unfill=nun, mean=mean * 1e4, lo=q(bm, 2.5), hi=q(bm, 97.5), loB=q(bm, a), hiB=q(bm, 100 - a),
                p1=np.nanmean(bm <= 0), se=np.nanstd(bm) * 1e4, win=(bas['r'] > 0).mean() * 100, sd=bas['r'].std() * 1e4,
                uncond=bench * 1e4, delta=(mean - bench) * 1e4, d_lo=q(db, 2.5), d_hi=q(db, 97.5), d_p1=np.nanmean(db <= 0),
                bas=bas, bysym=t.groupby('sym')['rc'].mean() * 1e4, bysym_n=t.groupby('sym')['rc'].count())


print('=== P-0043 training evidence ===')
print('cycles (window keys) in panel:', NCYC, ' weeks', W, ' panel', panel['ts'].min(), '->', panel['ts'].max())

print('\n-- signal distribution: valid bars and d (bp) per member x window (signal range only) --')
pp = panel[panel['win'] != 'RTHDIAG'].copy()
pp['th'] = np.maximum(0.005, 2 * pp['s'])
rows = []
for (sym, win), g in pp.groupby(['sym', 'win']):
    v = g[g['valid']]
    rows.append(dict(sym=sym, win=win, groups=g['key'].nunique(), bars=len(g), valid_share=g['valid'].mean(), d_mean=v['d'].mean() * 1e4, d_med=v['d'].median() * 1e4,
                     d_sd=v['d'].std() * 1e4, d_p1=v['d'].quantile(.01) * 1e4, d_p99=v['d'].quantile(.99) * 1e4, s_mean=v['s'].mean() * 1e4, s_med=v['s'].median() * 1e4,
                     disc_share=(v['d'] <= -v['th']).mean() * 100, prem_share=(v['d'] >= v['th']).mean() * 100, brk=int(g['brk'].sum())))
print(pd.DataFrame(rows).round(2).to_string(index=False))

print('\n-- mechanism A: AR(1) of d on consecutive valid bars (5 min apart), raw and within-group demeaned; half-life in bars --')
rows = []
for (sym, win), g in pp[pp['valid']].sort_values(['sym', 'win', 'key', 'slot']).groupby(['sym', 'win']):
    g = g.copy(); g['dl'] = g.groupby('key')['d'].shift(1); g['sl'] = g.groupby('key')['slot'].shift(1)
    c = g[(g['slot'] - g['sl']) == 1].copy()
    if len(c) < 200: continue
    phi = np.polyfit(c['dl'], c['d'], 1)[0]
    c['dm'] = c['d'] - c.groupby('key')['d'].transform('mean'); c['dlm'] = c['dl'] - c.groupby('key')['d'].transform('mean')
    phi2 = np.polyfit(c['dlm'], c['dm'], 1)[0]
    hl = lambda p: np.log(0.5) / np.log(p) if 0 < p < 1 else np.nan
    rows.append(dict(sym=sym, win=win, pairs=len(c), phi=phi, halflife_bars=hl(phi), phi_demeaned=phi2, halflife_dm=hl(phi2)))
print(pd.DataFrame(rows).round(3).to_string(index=False))

main = tr[tr['cell'].isin(CELLS)].copy()
print('\n-- trigger counts: trades by cell x member; rev-exit share; hold minutes --')
main['hold_min'] = (main['X_ts'] - main['E_ts']).dt.total_seconds() / 60
print(main.groupby(['cell', 'sym']).size().unstack(fill_value=0).to_string())
print(main.groupby('cell').agg(trades=('sym', 'size'), cycles=('cycle', 'nunique'), rev_share=('rev', 'mean'), hold_med=('hold_min', 'median'), hold_mean=('hold_min', 'mean'),
                               d_sig_mean=('d_sig', lambda x: x.mean() * 1e4), d_sig_med=('d_sig', lambda x: x.median() * 1e4), d_entry_mean=('d_entry', lambda x: x.mean() * 1e4),
                               d_entry_med=('d_entry', lambda x: x.median() * 1e4), d_entry_n=('d_entry', 'count'), s_sig_mean=('s_sig', lambda x: x.mean() * 1e4),
                               E_half_mean=('E_half', lambda x: 0), ).round(2).to_string())
hs = main.assign(hE=main['E_half'] / main['E_mid'] * 1e4, hX=main['X_half'] / main['X_mid'] * 1e4)
print('entry / exit half-spread (bp) by cell: mean, median'); print(hs.groupby('cell')[['hE', 'hX']].agg(['mean', 'median']).round(1).to_string())
print('unfillable: entry', main.groupby('cell')['E_ok'].apply(lambda x: int((~x).sum())).to_dict(), ' exit', main.groupby('cell')['X_ok'].apply(lambda x: int((~x).sum())).to_dict())
big = main[main['d_sig'].abs() > 0.03]
print(f'\n|d_sig| > 300 bp triggers: {len(big)}'); print(big[['cell', 'sym', 'sig_ts', 'd_sig', 's_sig', 'd_entry', 'd_exit', 'rev']].round(4).head(60).to_string(index=False))


def run(tset, label, cells=CELLS, hold=False, gates=True):
    res = []
    for cname in cells:
        t = tset[tset['cell'] == cname]
        if t.empty: print(cname, 'no trades'); continue
        c0 = cell(t, 0.0, hold=hold); c05 = cell(t, 0.5, hold=hold); c1 = cell(t, 1.0, hold=hold); ca = cell(t, 0.5, alt=True, hold=hold); ca1 = cell(t, 1.0, alt=True, hold=hold)
        if c05 is None: continue
        b = c05['bas']; h1 = b[b['ets'] < SPLIT]['r']; h2 = b[b['ets'] >= SPLIT]['r']
        row = dict(cell=cname, n=c05['n'], trig_pct=100 * c05['n'] / NCYC, n_tr=c05['n_tr'], unfill=c05['unfill'],
                   k0=c0['mean'], k0_lo=c0['lo'], k0_hi=c0['hi'], k0_unc=c0['uncond'], k0_dlt=c0['delta'], k0_dlo=c0['d_lo'], k0_dhi=c0['d_hi'],
                   k05=c05['mean'], lo95=c05['lo'], hi95=c05['hi'], loB=c05['loB'], hiB=c05['hiB'], p1=c05['p1'], win=c05['win'], sd=c05['sd'],
                   k1=c1['mean'], k1_lo=c1['lo'], k1_hi=c1['hi'], unc=c05['uncond'], dlt=c05['delta'], d_lo=c05['d_lo'], d_hi=c05['d_hi'], d_p1=c05['d_p1'],
                   alt_k05=ca['mean'], alt_lo=ca['lo'], alt_hi=ca['hi'], alt_k1=ca1['mean'], alt_dlt=ca['delta'],
                   h1=h1.mean() * 1e4, n_h1=len(h1), h2=h2.mean() * 1e4, n_h2=len(h2), drop5=b['r'].sort_values().iloc[:-5].mean() * 1e4 if len(b) > 5 else np.nan)
        for y in (2023, 2024, 2025):
            row[f'y{y}'] = b['r'][b.index.year == y].mean() * 1e4; row[f'n{y}'] = int((b.index.year == y).sum())
        npos = nmem = 0
        for s_ in MEMBERS:
            row[s_] = c05['bysym'].get(s_, np.nan); row[s_ + '_n'] = int(c05['bysym_n'].get(s_, 0))
            if row[s_ + '_n'] >= 5: nmem += 1; npos += int(row[s_] > 0)
        row['npos'] = f'{npos}/{nmem}'
        G = dict(G0=c05['n'] >= 30, G1=(c05['mean'] > 0) and (c05['lo'] > 0), G2=c05['delta'] > 0, G3=c1['mean'] > 0, G4=(h1.mean() > 0) and (h2.mean() > 0), G5=npos * 2 > nmem)
        Ga = dict(G1=(ca['mean'] > 0) and (ca['lo'] > 0), G2=ca['delta'] > 0, G3=ca1['mean'] > 0)
        row.update(G); row['GATE'] = all(G.values()); row['GATE_alt123'] = all(Ga.values()); res.append(row)
    R = pd.DataFrame(res)
    print(f'\n===== {label} =====')
    print(R[['cell', 'n', 'trig_pct', 'n_tr', 'unfill', 'k0', 'k0_lo', 'k0_hi', 'k05', 'lo95', 'hi95', 'loB', 'hiB', 'p1', 'k1', 'k1_lo', 'k1_hi', 'win', 'sd']].round(2).to_string(index=False))
    print('cond - uncond (k0.5 main; k0 gross); alt = min $1 per order commission')
    print(R[['cell', 'unc', 'dlt', 'd_lo', 'd_hi', 'd_p1', 'k0_unc', 'k0_dlt', 'k0_dlo', 'k0_dhi', 'alt_k05', 'alt_lo', 'alt_hi', 'alt_k1', 'alt_dlt']].round(2).to_string(index=False))
    if gates:
        print(R[['cell', 'h1', 'n_h1', 'h2', 'n_h2', 'npos', 'drop5', 'G0', 'G1', 'G2', 'G3', 'G4', 'G5', 'GATE', 'GATE_alt123']].round(1).to_string(index=False))
        print(R[['cell', 'y2023', 'n2023', 'y2024', 'n2024', 'y2025', 'n2025'] + [x for s_ in MEMBERS for x in (s_, s_ + '_n')]].round(1).to_string(index=False))
    return R


R = run(main, 'MAIN 4 cells (basket mean per triggered cycle, bp)')
R.to_csv(os.path.join(OUT, 'main.csv'), index=False)
print('\nGATE passed cells:', R[R['GATE']]['cell'].tolist())

print('\n-- mechanism B: after entry bar, h bars later (both bars valid): mean dd, r_ETF, L*r_U (bp); ETF share = r_E / (r_E - L r_U) --')
rows = []
for cname in CELLS:
    t = main[(main['cell'] == cname) & main['E_ok']]
    for h in (1, 3, 6, 12, 36):
        x = t[[f'h{h}_dd', f'h{h}_rE', f'h{h}_LrU']].dropna()
        if len(x) < 5: continue
        rE, lU = x[f'h{h}_rE'].mean() * 1e4, x[f'h{h}_LrU'].mean() * 1e4
        rows.append(dict(cell=cname, h=h, n=len(x), dd=x[f'h{h}_dd'].mean() * 1e4, rE=rE, LrU=lU, hedged=rE - lU, etf_share=rE / (rE - lU) if abs(rE - lU) > 1e-9 else np.nan,
                         rE_se=x[f'h{h}_rE'].std() / np.sqrt(len(x)) * 1e4, hedged_se=(x[f'h{h}_rE'] - x[f'h{h}_LrU']).std() / np.sqrt(len(x)) * 1e4))
    x = t.dropna(subset=['E_wap', 'X_wap']); x = x[x['X_ok']]
    if len(x) >= 5:
        rE = (x['X_mid'] / x['E_mid'] - 1); lU = x['L'] * (x['X_wap'] / x['E_wap'] - 1)
        rows.append(dict(cell=cname, h=-1, n=len(x), dd=(x['d_exit'] - x['d_entry']).mean() * 1e4, rE=rE.mean() * 1e4, LrU=lU.mean() * 1e4, hedged=(rE - lU).mean() * 1e4,
                         etf_share=rE.mean() / (rE - lU).mean(), rE_se=rE.std() / np.sqrt(len(x)) * 1e4, hedged_se=(rE - lU).std() / np.sqrt(len(x)) * 1e4))
print('(h = -1 : entry bar -> actual exit bar, exit bar valid)'); print(pd.DataFrame(rows).round(2).to_string(index=False))

run(main, 'REPORT hold to forced exit bar (no reversion exit)', hold=True, gates=False)
hi = tr[tr['cell'].isin([c + '100' for c in CELLS])].copy(); hi['hold_min'] = 0
run(hi, 'REPORT dose: floor 100 bp', cells=[c + '100' for c in CELLS], gates=False)

# anchor-failure sensitivity (uses later information; report only)
rd = panel[(panel['win'] == 'RTHDIAG') & panel['valid']].groupby(['sym', 'key'])['d'].agg(['median', 'count']).reset_index()
rd = rd[rd['count'] >= 12]
tdays = np.array(sorted(panel.loc[panel['win'] == 'RTHDIAG', 'key'].unique()))
nxt = dict(zip(tdays[:-1], tdays[1:]))
main['diag_key'] = np.where(main['win'] == 'ONPRE', main['key'], main['key'].map(nxt)); main['diag_key'] = pd.to_datetime(main['diag_key'])
mm = main.merge(rd.rename(columns={'key': 'diag_key', 'median': 'rth_med'})[['sym', 'diag_key', 'rth_med']], on=['sym', 'diag_key'], how='left')
mm['sus'] = mm['rth_med'].abs() > 0.0030
print('\nanchor-failure suspects (|RTH median d| > 30 bp next session) by cell:'); print(mm.groupby('cell').agg(trades=('sus', 'size'), suspects=('sus', 'sum'), no_diag=('rth_med', lambda x: int(x.isna().sum()))).to_string())
print('suspects by member:', mm[mm['sus']].groupby('sym').size().to_dict())
run(mm[~mm['sus']], 'REPORT excluding anchor-failure suspects (ex post info)', gates=True)

on = main[(main['win'] == 'ONPRE')]
run(on[on['sig_slot'] <= 94], 'REPORT ONPRE: overnight-session triggers only (20:00-03:50)', cells=['OL', 'OS'], gates=False)
run(on[on['sig_slot'] >= 96], 'REPORT ONPRE: pre-market triggers only (04:00-08:55)', cells=['OL', 'OS'], gates=False)
run(main[main['sym'].isin(['TQQQ', 'TSLL', 'NVDL', 'BITX'])], 'REPORT liquid-underlying pairs only (TQQQ TSLL NVDL BITX)', gates=False)
