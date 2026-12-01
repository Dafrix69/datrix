"""P-0049 SOXL + SOXS pair off-hours deviation: build + training evidence (spec proposals/P-0049.md, sections 2-7).
Data only via levetf_common.load_bars (train only, time wall inside and repeated here)."""
import os, sys
import numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..'))
from levetf_common import load_bars
OUT = os.path.join(HERE, 'P-0049_tables'); os.makedirs(OUT, exist_ok=True)
NY = 'America/New_York'
WALL = pd.Timestamp('2025-11-03 20:00', tz=NY)
SPLIT = pd.Timestamp('2024-09-01'); NB = 10000; SEED = 49; M = 4; FLOOR = 0.0030
pd.set_option('display.width', 280); pd.set_option('display.max_columns', 80); pd.set_option('display.max_rows', 400)

BA, TR = {}, {}
for s in ('SOXL', 'SOXS'):
    b = load_bars(s, 'BID_ASK'); b = b[b.index < WALL]                 # time wall: first step after reading
    t = load_bars(s, 'TRADES'); t = t[t.index < WALL]                  # time wall
    BA[s], TR[s] = b, t

L, S = BA['SOXL'], BA['SOXS']
J = pd.concat([L[['bid', 'ask', 'mid', 'half']].add_suffix('_L'), S[['bid', 'ask', 'mid', 'half']].add_suffix('_S')], axis=1).sort_index()
J = J[J.index < WALL]
tmin = J.index.hour * 60 + J.index.minute
J['tmin'] = tmin
J['cycle'] = (J.index + pd.Timedelta(hours=4)).tz_localize(None).normalize()
J['sess'] = np.select([(tmin >= 240) & (tmin < 570), (tmin >= 570) & (tmin < 960), (tmin >= 960) & (tmin < 1200)], ['PRE', 'RTH', 'POST'], 'ON')
for x in 'LS':
    J['sp_' + x] = (J['ask_' + x] - J['bid_' + x]) / J['mid_' + x]
    J['ok_' + x] = J['mid_' + x].notna() & (J['bid_' + x] > 0) & (J['ask_' + x] >= J['bid_' + x]) & (J['half_' + x] / J['mid_' + x] <= 0.02)
J['valid'] = J['ok_L'] & J['ok_S']; J['okfill'] = J['valid']

# anchors: TRADES close of the 15:55 bar, effective from 16:00 of that day
anc = {}
for s, x in (('SOXL', 'L'), ('SOXS', 'S')):
    t = TR[s]; a = t[(t.index.hour == 15) & (t.index.minute == 55)]['close']
    a.index = a.index + pd.Timedelta(minutes=5); anc[x] = a
A = pd.concat([anc['L'].rename('C_L'), anc['S'].rename('C_S')], axis=1).dropna()
J = pd.merge_asof(J.reset_index().rename(columns={'index': 'ts'}) if 'ts' not in J.reset_index().columns else J.reset_index(), A.reset_index().rename(columns={A.index.name or 'index': 'ats'}),
                  left_on='ts', right_on='ats', direction='backward')
J = J[J['ats'].notna()].copy()
J['q'] = J['mid_L'] / J['C_L'] + J['mid_S'] / J['C_S'] - 2
J.loc[~J['valid'], 'q'] = np.nan
J['spsum'] = J['sp_L'] + J['sp_S']
J['theta'] = np.maximum(FLOOR, 2 * J['spsum'])

# calendar: half days (mechanical rule) and cycles with an RTH session
t = TR['SOXL']; tm = t.index.hour * 60 + t.index.minute; d = t.index.tz_localize(None).normalize()
am = t[(tm >= 570) & (tm < 780)].groupby(d[(tm >= 570) & (tm < 780)])['volume'].sum()
pm = t[(tm >= 785) & (tm < 960)].groupby(d[(tm >= 785) & (tm < 960)])['volume'].sum().reindex(am.index).fillna(0)
HALF = set(am.index[(pm / am) < 0.05]); RTHDAYS = set(am.index)
print('half days by mechanical rule:', sorted(x.strftime('%Y-%m-%d') for x in HALF))

# windows
J['win'] = ''
J.loc[J['sess'] == 'POST', 'win'] = 'POST'
J.loc[J['sess'].isin(['ON', 'PRE']) | ((J['sess'] == 'RTH') & (J['tmin'] == 570)), 'win'] = 'ONPRE'
P = J[J['win'] != ''].copy()
P = P[P['cycle'].isin(RTHDAYS)]
P = P[~((P['win'] == 'POST') & P['cycle'].isin(HALF))]
# anchor sanity: POST anchor must be the same day's 16:00; ONPRE anchor must be before the cycle's 20:00
P['anchor_day'] = P['ats'].dt.tz_localize(None).dt.normalize()
bad = (P['win'] == 'POST') & (P['anchor_day'] != P['cycle'])
print('POST bars with stale anchor dropped:', int(bad.sum())); P = P[~bad]
P['clk'] = np.where(P['tmin'] >= 1200, P['tmin'] - 1440, P['tmin'])      # ONPRE clock: -240 (20:00) .. 570 (09:30); POST 960..1195
P = P.sort_values('ts').reset_index(drop=True)


def refq(g, lo, hi):
    v = g[(g['clk'] >= lo) & (g['clk'] <= hi) & g['valid']]['q']
    return v.median() if len(v) >= 4 else np.nan


ref_on = P[P['win'] == 'ONPRE'].groupby('cycle').apply(lambda g: refq(g, -240, -215))
ref_po = P[P['win'] == 'POST'].groupby('cycle').apply(lambda g: refq(g, 960, 985))
ref_sd = P[(P['win'] == 'ONPRE') & (P['clk'] <= -215) & P['valid']].groupby('cycle')['q'].agg(lambda x: x.max() - x.min())
P['ref_on'] = P['cycle'].map(ref_on); P['ref_po'] = P['cycle'].map(ref_po)
P['s'] = np.where(P['win'] == 'POST', P['q'], P['q'] - P['ref_on'])
P['s_reb'] = np.where(P['win'] == 'POST', P['q'] - P['ref_po'], np.nan)
print('ONPRE cycles', P[P['win'] == 'ONPRE']['cycle'].nunique(), ' without reference (skipped):', int(ref_on.isna().sum()), ' POST cycles', P[P['win'] == 'POST']['cycle'].nunique())
P.to_parquet(os.path.join(OUT, 'panel.parquet'))

SIGRANGE = {'POST': (960, 1180), 'ONPRE': (-210, 555), 'POSTREB': (990, 1180)}
FORCED = {'POST': 1195, 'ONPRE': 570}


def simulate(P, win, scol, mult=1.0, tag=''):
    rows = []; lo, hi = SIGRANGE[win if scol == 's' else 'POSTREB']; fclk = FORCED[win]
    for cyc, g in P[P['win'] == win].groupby('cycle'):
        g = g.reset_index(drop=True); s = g[scol].values; th = g['theta'].values * mult; clk = g['clk'].values; v = g['valid'].values & ~np.isnan(s)
        trig = np.where(v & (clk >= lo) & (clk <= hi) & (np.abs(s) >= th))[0]
        if len(trig) == 0: continue
        t = trig[0]; side = 1 if s[t] < 0 else -1
        r = dict(win=win, cycle=cyc, cell=('P' if win == 'POST' else 'O') + ('L' if side > 0 else 'S') + tag, side=side, sig_ts=g['ts'][t], sig_clk=clk[t], s_sig=s[t], th=th[t],
                 spsum=g['spsum'][t], spL=g['sp_L'][t], spS=g['sp_S'][t], sig_sess=g['sess'][t])
        if t > 0 and g['valid'][t - 1] and (clk[t] - clk[t - 1]) <= 10:
            r['dL'] = g['mid_L'][t] / g['mid_L'][t - 1] - 1; r['dS'] = g['mid_S'][t] / g['mid_S'][t - 1] - 1; r['s_prev'] = s[t - 1]
        fi = np.where(clk == fclk)[0]; f = fi[0] if len(fi) else None
        e = t + 1
        if e >= len(g) or (clk[e] - clk[t]) > 20 or (f is not None and e >= f) or (f is None and clk[e] >= fclk):
            r.update(E_ok=False, X_ok=False, F_ok=False); rows.append(r); continue
        r.update(E_ts=g['ts'][e], E_clk=clk[e], E_ok=bool(g['okfill'][e]), s_entry=s[e] if v[e] else np.nan)
        for x in 'LS': r['E_mid_' + x] = g['mid_' + x][e]; r['E_half_' + x] = g['half_' + x][e]
        xi = f; rev = False
        last = f if f is not None else len(g)
        for u in range(e, last):
            if v[u] and abs(s[u]) <= th[t] / 4:
                xi = u + 1 if u + 1 < len(g) else None; rev = True; break
        r['rev'] = rev
        for nm, ix in (('X', xi), ('F', f)):
            if ix is None or ix >= len(g): r[nm + '_ok'] = False; continue
            r[nm + '_ok'] = bool(g['okfill'][ix]); r[nm + '_ts'] = g['ts'][ix]; r[nm + '_clk'] = clk[ix]; r[nm + '_s'] = s[ix] if v[ix] else np.nan
            for x in 'LS': r[nm + '_mid_' + x] = g['mid_' + x][ix]; r[nm + '_half_' + x] = g['half_' + x][ix]
        for h in (1, 2, 3, 6, 12):
            r[f's_e{h}'] = s[e + h] if e + h < len(g) and v[e + h] else np.nan
        rows.append(r)
    return pd.DataFrame(rows)


tr = pd.concat([simulate(P, 'POST', 's'), simulate(P, 'ONPRE', 's'), simulate(P, 'POST', 's', 2.0, '2x'), simulate(P, 'ONPRE', 's', 2.0, '2x'), simulate(P, 'POST', 's_reb', 1.0, 'reb')], ignore_index=True)
tr = tr[tr['sig_ts'] < WALL].copy()                                   # time wall
tr.to_parquet(os.path.join(OUT, 'trades.parquet'))

# ---------- statistics ----------
def wk_of(c):
    iso = pd.to_datetime(pd.Series(c)).dt.isocalendar(); return (iso['year'].astype(int) * 100 + iso['week'].astype(int)).values


ALLCYC = {w: np.array(sorted(P[P['win'] == w]['cycle'].unique())) for w in ('POST', 'ONPRE')}
WEEKS = np.array(sorted(set(wk_of(np.concatenate(list(ALLCYC.values())))))); W = len(WEEKS); WPOS = {w: i for i, w in enumerate(WEEKS)}
rng = np.random.default_rng(SEED)
IDX = np.empty((NB, W), dtype=np.int64); IDX[:, 0] = rng.integers(0, W, NB)
_new = rng.random((NB, W)) < 0.25; _jump = rng.integers(0, W, (NB, W))
for j in range(1, W): IDX[:, j] = np.where(_new[:, j], _jump[:, j], (IDX[:, j - 1] + 1) % W)
MULT = np.zeros((NB, W)); np.add.at(MULT, (np.repeat(np.arange(NB), W), IDX.ravel()), 1.0)


def boot(vals, weeks):
    a = np.zeros(W); n = np.zeros(W); np.add.at(a, [WPOS[w] for w in weeks], vals); np.add.at(n, [WPOS[w] for w in weeks], 1.0)
    nb = MULT @ n; return (MULT @ a) / np.where(nb > 0, nb, np.nan)


def comm(px, alt): return (1.0 if alt else np.maximum(1.0, 0.005 * 10000.0 / px)) / 10000.0


def legret(em, eh, xm, xh, side, k, alt=False):
    if side > 0: bi = em + k * eh; so = xm - k * xh; r = so / bi - 1
    else: so = em - k * eh; bi = xm + k * xh; r = 1 - bi / so
    return r - ((comm(bi, alt) + comm(so, alt)) if k > 0 else 0.0)


def pairret(t, pre, side, k, alt=False):
    return 0.5 * (legret(t['E_mid_L'], t['E_half_L'], t[pre + '_mid_L'], t[pre + '_half_L'], side, k, alt) + legret(t['E_mid_S'], t['E_half_S'], t[pre + '_mid_S'], t[pre + '_half_S'], side, k, alt))


PIV = {}
for w in ('POST', 'ONPRE'):
    g = P[P['win'] == w]
    PIV[w] = {c: g.pivot(index='cycle', columns='clk', values=c) for c in ('mid_L', 'half_L', 'mid_S', 'half_S', 'okfill')}
_cc = {}


def ctrl(win, e, x, side, k, alt):
    key = (win, e, x, side, k, alt)
    if key not in _cc:
        p = PIV[win]
        if e not in p['mid_L'].columns or x not in p['mid_L'].columns: _cc[key] = np.nan
        else:
            good = (p['okfill'][e].fillna(False).astype(bool) & p['okfill'][x].fillna(False).astype(bool)).values
            r = 0.5 * (legret(p['mid_L'][e].values, p['half_L'][e].values, p['mid_L'][x].values, p['half_L'][x].values, side, k, alt) +
                       legret(p['mid_S'][e].values, p['half_S'][e].values, p['mid_S'][x].values, p['half_S'][x].values, side, k, alt))[good]
            _cc[key] = r.mean() if len(r) else np.nan
    return _cc[key]


def cellstat(t, k, alt=False, pre='X'):
    t = t.copy(); side = int(t['side'].iloc[0]); win = t['win'].iloc[0]
    good = t['E_ok'].fillna(False).astype(bool) & t[pre + '_ok'].fillna(False).astype(bool)
    nun = int((~good).sum()); t = t[good].copy()
    if t.empty: return None
    t['r'] = pairret(t, pre, side, k, alt)
    t['c'] = [ctrl(win, int(e), int(x), side, k, alt) for e, x in zip(t['E_clk'], t[pre + '_clk'])]
    t['d'] = t['r'] - t['c']; wk = wk_of(t['cycle'].values)
    bm = boot(t['r'].values, wk); bd = boot(t['d'].fillna(0).values, wk); q = lambda x, p: np.nanpercentile(x, p) * 1e4
    a = 100 * 0.05 / M / 2
    return dict(n=len(t), unfill=nun, mean=t['r'].mean() * 1e4, lo=q(bm, 2.5), hi=q(bm, 97.5), loB=q(bm, a), hiB=q(bm, 100 - a), p1=np.nanmean(bm <= 0), sd=t['r'].std() * 1e4,
                win=(t['r'] > 0).mean() * 100, ctrl=t['c'].mean() * 1e4, dlt=t['d'].mean() * 1e4, d_lo=q(bd, 2.5), d_hi=q(bd, 97.5), d_p1=np.nanmean(bd <= 0), t=t)


def run(tset, cells, label, pre='X', gates=True, ncyc=None):
    res = []
    for c in cells:
        t = tset[tset['cell'] == c]
        if t.empty: print(c, 'no triggers'); continue
        c0, c5, c1, a5, a1 = cellstat(t, 0.0, pre=pre), cellstat(t, 0.5, pre=pre), cellstat(t, 1.0, pre=pre), cellstat(t, 0.5, True, pre), cellstat(t, 1.0, True, pre)
        if c5 is None: print(c, 'no fillable trades of', len(t)); continue
        b = c5['t']; h1 = b[b['cycle'] < SPLIT]['r']; h2 = b[b['cycle'] >= SPLIT]['r']; nc = len(ALLCYC[t['win'].iloc[0]])
        row = dict(cell=c, trig=len(t), n=c5['n'], trig_pct=100 * len(t) / nc, unfill=c5['unfill'], k0=c0['mean'], k0_lo=c0['lo'], k0_hi=c0['hi'], k05=c5['mean'], lo95=c5['lo'], hi95=c5['hi'],
                   loB=c5['loB'], hiB=c5['hiB'], p1=c5['p1'], k1=c1['mean'], k1_lo=c1['lo'], k1_hi=c1['hi'], win=c5['win'], sd=c5['sd'], ctrl=c5['ctrl'], dlt=c5['dlt'], d_lo=c5['d_lo'], d_hi=c5['d_hi'],
                   k0_dlt=c0['dlt'], alt_k05=a5['mean'], alt_lo=a5['lo'], alt_hi=a5['hi'], alt_k1=a1['mean'], alt_dlt=a5['dlt'], h1=h1.mean() * 1e4, n_h1=len(h1), h2=h2.mean() * 1e4, n_h2=len(h2),
                   drop5=b['r'].sort_values().iloc[:-5].mean() * 1e4 if len(b) > 5 else np.nan, rev=b['rev'].mean() if pre == 'X' else np.nan,
                   hold_med=((b[pre + '_ts'] - b['E_ts']).dt.total_seconds() / 60).median(),
                   s_sig=b['s_sig'].abs().mean() * 1e4, s_ent=b['s_entry'].abs().mean() * 1e4, s_ent_signed=(b['s_entry'] * np.sign(b['s_sig'])).mean() * 1e4)
        for y in (2023, 2024, 2025):
            yy = b[pd.to_datetime(b['cycle']).dt.year == y]['r']; row[f'y{y}'] = yy.mean() * 1e4; row[f'n{y}'] = len(yy)
        G = dict(G0=c5['n'] >= 30, G1=(c5['mean'] > 0) and (c5['lo'] > 0), G2=c5['dlt'] > 0, G3=c1['mean'] > 0, G4=bool((h1.mean() > 0) and (h2.mean() > 0)), G5=bool(row['drop5'] > 0),
                 G6=bool(row['s_ent_signed'] >= 0.5 * row['s_sig']))
        row.update(G); row['GATE'] = all(G.values()); row['ALT123'] = bool((a5['mean'] > 0) and (a5['lo'] > 0) and (a5['dlt'] > 0) and (a1['mean'] > 0)); res.append(row)
    R = pd.DataFrame(res)
    if R.empty: return R
    print(f'\n===== {label} =====')
    print(R[['cell', 'trig', 'n', 'trig_pct', 'unfill', 'k0', 'k0_lo', 'k0_hi', 'k05', 'lo95', 'hi95', 'loB', 'hiB', 'p1', 'k1', 'k1_lo', 'k1_hi', 'win', 'sd']].round(2).to_string(index=False))
    print(R[['cell', 'ctrl', 'dlt', 'd_lo', 'd_hi', 'k0_dlt', 'alt_k05', 'alt_lo', 'alt_hi', 'alt_k1', 'alt_dlt', 'rev', 'hold_med', 's_sig', 's_ent', 's_ent_signed']].round(2).to_string(index=False))
    if gates:
        print(R[['cell', 'h1', 'n_h1', 'h2', 'n_h2', 'drop5', 'y2023', 'n2023', 'y2024', 'n2024', 'y2025', 'n2025', 'G0', 'G1', 'G2', 'G3', 'G4', 'G5', 'G6', 'GATE', 'ALT123']].round(1).to_string(index=False))
    return R


print('\n=== P-0049 training evidence ===')
print('weeks', W, ' cycles POST', len(ALLCYC['POST']), ' ONPRE', len(ALLCYC['ONPRE']))
print('\n-- s distribution on valid bars (bp), by session; trig = share of bars with |s| >= theta --')
PP = P[P['valid'] & P['s'].notna()].copy(); PP['insig'] = ((PP['win'] == 'POST') & (PP['clk'] <= 1180)) | ((PP['win'] == 'ONPRE') & (PP['clk'] >= -210) & (PP['clk'] <= 555))
rows = []
for ss, g in PP[PP['insig']].groupby('sess'):
    x = g['s'] * 1e4
    rows.append(dict(sess=ss, bars=len(g), mean=x.mean(), sd=x.std(), p1=x.quantile(.01), p5=x.quantile(.05), p50=x.median(), p95=x.quantile(.95), p99=x.quantile(.99), absmax=x.abs().max(),
                     theta_med=g['theta'].median() * 1e4, trig_lo=(g['s'] <= -g['theta']).mean() * 100, trig_hi=(g['s'] >= g['theta']).mean() * 100))
print(pd.DataFrame(rows).round(2).to_string(index=False))
print('ONPRE reference q_ref (bp): ', (ref_on * 1e4).describe(percentiles=[.01, .05, .5, .95, .99]).round(1).to_dict())
print('POST raw q at 16:00 bar (bp):', (P[(P['win'] == 'POST') & (P['clk'] == 960)]['q'] * 1e4).describe(percentiles=[.01, .05, .5, .95, .99]).round(1).to_dict())

print('\n-- mechanism A1: AR(1) of s on consecutive valid bars (within-cycle demeaned) --')
rows = []
for ss, g in PP.sort_values('ts').groupby('sess'):
    g = g.copy(); g['sl'] = g.groupby(['win', 'cycle'])['s'].shift(1); g['cl'] = g.groupby(['win', 'cycle'])['clk'].shift(1)
    c = g[(g['clk'] - g['cl']) == 5].copy()
    if len(c) < 50: continue
    mu = c.groupby(['win', 'cycle'])['s'].transform('mean')
    phi = np.polyfit(c['sl'], c['s'], 1)[0]; phi2 = np.polyfit(c['sl'] - mu, c['s'] - mu, 1)[0]; hl = lambda p: np.log(.5) / np.log(p) if 0 < p < 1 else np.nan
    rows.append(dict(sess=ss, pairs=len(c), phi=phi, hl_bars=hl(phi), phi_dm=phi2, hl_dm=hl(phi2)))
print(pd.DataFrame(rows).round(3).to_string(index=False))

CELLS = ['PL', 'PS', 'OL', 'OS']
main = tr[tr['cell'].isin(CELLS)].copy()
print('\n-- triggers: count, clock distribution --')
print(main.groupby('cell').agg(trig=('side', 'size'), E_ok=('E_ok', 'sum'), s_sig_mean=('s_sig', lambda x: x.mean() * 1e4), s_sig_med=('s_sig', lambda x: x.median() * 1e4), th_med=('th', lambda x: x.median() * 1e4),
                               spsum_mean=('spsum', lambda x: x.mean() * 1e4), spsum_med=('spsum', lambda x: x.median() * 1e4)).round(1).to_string())
main['hr'] = (main['sig_clk'] // 60) % 24
print('signal hour (ET) x cell:'); print(main.groupby(['cell', 'hr']).size().unstack(fill_value=0).to_string())
print('by year:'); print(main.groupby(['cell', pd.to_datetime(main['cycle']).dt.year]).size().unstack(fill_value=0).to_string())

R = run(main, CELLS, 'MAIN 4 cells (pair return per triggered cycle, bp)')
R.to_csv(os.path.join(OUT, 'main.csv'), index=False)
print('\nGATE passed cells:', R[R['GATE']]['cell'].tolist() if len(R) else [])

print('\n-- mechanism A2: event-time path of s (bp, signed so that signal is positive = sign(s_sig)*s) --')
rows = []
for c in CELLS:
    t = main[(main['cell'] == c) & main['E_ok'].fillna(False).astype(bool)]
    if t.empty: continue
    sg = np.sign(t['s_sig']); r = dict(cell=c, n=len(t), sig_mean=(t['s_sig'] * sg).mean() * 1e4, sig_med=(t['s_sig'] * sg).median() * 1e4, prev_mean=(t['s_prev'] * sg).mean() * 1e4)
    for nm, col in (('entry', 's_entry'), ('e+1', 's_e1'), ('e+2', 's_e2'), ('e+3', 's_e3'), ('e+6', 's_e6'), ('e+12', 's_e12')):
        r[nm + '_mean'] = (t[col] * sg).mean() * 1e4; r[nm + '_med'] = (t[col] * sg).median() * 1e4
    r['surv_ge_half'] = ((t['s_entry'] * sg) >= 0.5 * (t['s_sig'] * sg)).mean() * 100; r['still_trig_at_entry'] = ((t['s_entry'] * sg) >= t['th']).mean() * 100
    rows.append(r)
print(pd.DataFrame(rows).round(1).to_string(index=False))

print('\n-- mechanism B: leg contributions, entry bar -> exit bar mids (bp); expected sum = -s_entry --')
rows = []
for c in CELLS:
    t = main[(main['cell'] == c) & main['E_ok'].fillna(False).astype(bool) & main['X_ok'].fillna(False).astype(bool)]
    if t.empty: continue
    rL = t['X_mid_L'] / t['E_mid_L'] - 1; rS = t['X_mid_S'] / t['E_mid_S'] - 1; n = len(t)
    rows.append(dict(cell=c, n=n, rL=rL.mean() * 1e4, rL_se=rL.std() / np.sqrt(n) * 1e4, rS=rS.mean() * 1e4, rS_se=rS.std() / np.sqrt(n) * 1e4, sum=(rL + rS).mean() * 1e4, sum_se=(rL + rS).std() / np.sqrt(n) * 1e4,
                     minus_s_entry=-t['s_entry'].mean() * 1e4, ds=(t['X_s'] - t['s_entry']).mean() * 1e4, absL_med=rL.abs().median() * 1e4, absS_med=rS.abs().median() * 1e4,
                     corr_LS=np.corrcoef(rL, rS)[0, 1] if n > 2 else np.nan))
print(pd.DataFrame(rows).round(2).to_string(index=False))
print('signal-bar leg moves vs previous bar (bp): which leg moved into the deviation')
mm = main.dropna(subset=['dL', 'dS']).copy(); mm['ds_bar'] = (mm['s_sig'] - mm['s_prev'])
print(mm.groupby('cell').agg(n=('dL', 'size'), dL=('dL', lambda x: x.mean() * 1e4), dS=('dS', lambda x: x.mean() * 1e4), absdL=('dL', lambda x: x.abs().median() * 1e4), absdS=('dS', lambda x: x.abs().median() * 1e4),
                             ds_bar=('ds_bar', lambda x: x.mean() * 1e4)).round(1).to_string())

print('\n-- mechanism C: stale / wide-spread grouping (k0, k0.5 pair return bp; s signed) --')
med = P[P['valid']].groupby('sess')[['sp_L', 'sp_S']].median()
main['wideL'] = main['spL'] > 2 * main['sig_sess'].map(med['sp_L']); main['wideS'] = main['spS'] > 2 * main['sig_sess'].map(med['sp_S'])
main['widegrp'] = np.select([main['wideL'] & main['wideS'], main['wideL'], main['wideS']], ['both', 'SOXL', 'SOXS'], 'none')
main['stale'] = np.select([(main['dL'].abs() < 0.5e-4) & (main['dS'].abs() > 10e-4), (main['dS'].abs() < 0.5e-4) & (main['dL'].abs() > 10e-4)], ['SOXL_stale', 'SOXS_stale'], 'no')
main['sp_terc'] = main.groupby('cell')['spsum'].transform(lambda x: pd.qcut(x, 3, labels=['lo', 'mid', 'hi'], duplicates='drop') if x.nunique() >= 3 else 'all')
ok = main[main['E_ok'].fillna(False).astype(bool) & main['X_ok'].fillna(False).astype(bool)].copy()
ok['r0'] = [pairret(ok.loc[[i]], 'X', int(ok.loc[i, 'side']), 0.0).iloc[0] for i in ok.index]; ok['r5'] = [pairret(ok.loc[[i]], 'X', int(ok.loc[i, 'side']), 0.5).iloc[0] for i in ok.index]
ok['sg'] = np.sign(ok['s_sig'])
for col in ('widegrp', 'stale', 'sp_terc', 'sig_sess'):
    print(f'by {col}:')
    print(ok.groupby(['cell', col], observed=True).agg(n=('r0', 'size'), s_sig=('s_sig', lambda x: (x * ok.loc[x.index, 'sg']).mean() * 1e4), s_entry=('s_entry', lambda x: (x * ok.loc[x.index, 'sg']).mean() * 1e4),
                                                        spsum=('spsum', lambda x: x.mean() * 1e4), k0=('r0', lambda x: x.mean() * 1e4), k05=('r5', lambda x: x.mean() * 1e4)).round(1).to_string())
ok['refrng'] = ok['cycle'].map(ref_sd) * 1e4
o = ok[ok['win'] == 'ONPRE'].copy()
if len(o) >= 6:
    o['refgrp'] = pd.qcut(o['refrng'], 3, labels=['lo', 'mid', 'hi'], duplicates='drop')
    print('ONPRE by reference-window q range tercile:'); print(o.groupby(['cell', 'refgrp'], observed=True).agg(n=('r0', 'size'), refrng=('refrng', 'mean'), k0=('r0', lambda x: x.mean() * 1e4), k05=('r5', lambda x: x.mean() * 1e4)).round(1).to_string())
ok.drop(columns=['sp_terc']).to_csv(os.path.join(OUT, 'main_trades.csv'), index=False)
print('\nlargest 25 |s_sig| triggers:'); print(ok.reindex(ok['s_sig'].abs().sort_values(ascending=False).index).head(25)[['cell', 'sig_ts', 's_sig', 'th', 's_entry', 'X_s', 'spL', 'spS', 'rev', 'r0', 'r5']].round(5).to_string(index=False))

run(main, CELLS, 'REPORT hold to forced exit bar', pre='F', gates=False)
on = main[main['win'] == 'ONPRE']
run(on[on['sig_sess'] == 'ON'], ['OL', 'OS'], 'REPORT ONPRE: overnight-session triggers', gates=False)
run(on[on['sig_sess'] == 'PRE'], ['OL', 'OS'], 'REPORT ONPRE: pre-market triggers', gates=False)
run(tr, ['PLreb', 'PSreb'], 'REPORT POST rebased (ref 16:00-16:25, signals from 16:30)', gates=False)
run(tr, [c + '2x' for c in CELLS], 'REPORT dose: theta x 2', gates=False)
