"""P-0042 analyze: training evidence (spec proposals/P-0042.md sections 2-7).
Input: P-0042_tables/legs.parquet built by P-0042_build.py via levetf_common.load_bars (train only).
"""
import os
import numpy as np, pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, 'P-0042_tables')
NY = 'America/New_York'
WALL = pd.Timestamp('2025-11-03 20:00', tz=NY)
MEMBERS = ['TQQQ', 'SOXL', 'TSLL', 'NVDL', 'BITX', 'CONL']
EXITS = ['X1', 'X2']; READS = ['REV', 'CON']
M = 4; SPLIT = pd.Timestamp('2024-09-01'); NB = 10000; SEED = 42
pd.set_option('display.width', 250); pd.set_option('display.max_columns', 60)

legs = pd.read_parquet(os.path.join(OUT, 'legs.parquet'))
legs['entry_ts'] = pd.to_datetime(legs['entry_ts'], utc=True).dt.tz_convert(NY)
legs = legs[legs['entry_ts'] < WALL].copy()                      # time wall: first step after reading
legs = legs[legs['warm'] & legs['next_is_td']].copy()            # eligible member-nights (incl. news nights = unconditional base)
COMM_MIN_ONLY = False
iso = legs['D'].dt.isocalendar()
legs['wk'] = (iso['year'].astype(int) * 100 + iso['week'].astype(int)).values


def ok(d, p):
    m, h, b = d[p + '_mid'], d[p + '_half'], d[p + '_bid']
    return m.notna() & h.notna() & (b > 0) & (h >= 0) & (h / m <= 0.02)


def comm(px):
    if COMM_MIN_ONLY:
        return 1.0 / 10000.0 + 0 * px
    return np.maximum(1.0, 0.005 * 10000.0 / px) / 10000.0


def rets(d, ex, k):
    """net long and short returns entry E -> exit ex at k; NaN where either leg is unfillable"""
    good = ok(d, 'E') & ok(d, ex)
    bi = d['E_mid'] + k * d['E_half']; so = d[ex + '_mid'] - k * d[ex + '_half']
    si = d['E_mid'] - k * d['E_half']; bo = d[ex + '_mid'] + k * d[ex + '_half']
    cL = comm(bi) + comm(so) if k > 0 else 0.0; cS = comm(si) + comm(bo) if k > 0 else 0.0
    return (so / bi - 1 - cL).where(good), (1 - bo / si - cS).where(good)


WEEKS = np.array(sorted(legs['wk'].unique())); W = len(WEEKS); WPOS = {w: i for i, w in enumerate(WEEKS)}
_rng = np.random.default_rng(SEED)
IDX = np.empty((NB, W), dtype=np.int64); IDX[:, 0] = _rng.integers(0, W, NB)
_new = _rng.random((NB, W)) < 0.25; _jump = _rng.integers(0, W, (NB, W))
for j in range(1, W):
    IDX[:, j] = np.where(_new[:, j], _jump[:, j], (IDX[:, j - 1] + 1) % W)


def wsum(values, weeks):
    out = np.zeros(W)
    np.add.at(out, [WPOS[w] for w in weeks], values)
    return out


def cell(d, ex, read, k, trigcol='trig', sub=None, syms=MEMBERS):
    """returns dict with per-cycle basket series, bootstrap of mean, and cond-minus-uncond with bootstrap.
    sub: None | 'up' | 'down' (signal sign filter)."""
    d = d[d['sym'].isin(syms)].copy()
    rL, rS = rets(d, ex, k)
    d['rL'], d['rS'] = rL, rS
    s = np.sign(d['r'])
    pos = -s if read == 'REV' else s                                   # +1 long, -1 short
    d['side'] = np.where(pos > 0, 'L', 'S')
    d['rc'] = np.where(pos > 0, d['rL'], d['rS'])
    t = d[d[trigcol] & d['rc'].notna() & (s != 0)]
    if sub == 'up':
        t = t[t['r'] > 0]
    if sub == 'down':
        t = t[t['r'] < 0]
    t = t.copy(); t['w'] = 1.0 / t.groupby('D')['rc'].transform('count')
    bas = t.groupby('D').agg(r=('rc', 'mean'), wk=('wk', 'first'), n=('rc', 'count'))
    if len(bas) == 0:
        return None
    A = wsum(bas['r'].values, bas['wk'].values); N = wsum(np.ones(len(bas)), bas['wk'].values)
    Ab = A[IDX].sum(1); Nb = N[IDX].sum(1)
    bm = Ab / np.where(Nb > 0, Nb, np.nan)
    mean = bas['r'].mean()
    # unconditional benchmark per (member, side)
    bench = 0.0; bench_b = np.zeros(NB)
    for (sym, side), g in t.groupby(['sym', 'side']):
        u = d[(d['sym'] == sym)]; ur = u['r' + side]; okk = ur.notna()
        U = wsum(ur[okk].values, u.loc[okk, 'wk'].values); C = wsum(np.ones(int(okk.sum())), u.loc[okk, 'wk'].values)
        Wt = wsum(g['w'].values, g['wk'].values)
        bench += g['w'].sum() / len(bas) * ur[okk].mean()
        Cb = C[IDX].sum(1)
        bench_b += Wt[IDX].sum(1) / np.where(Nb > 0, Nb, np.nan) * (U[IDX].sum(1) / np.where(Cb > 0, Cb, np.nan))
    db = bm - bench_b
    a = 100 * 0.05 / M / 2
    return dict(n=len(bas), n_mem=len(t), mean=mean * 1e4, lo=np.nanpercentile(bm, 2.5) * 1e4, hi=np.nanpercentile(bm, 97.5) * 1e4,
                loB=np.nanpercentile(bm, a) * 1e4, hiB=np.nanpercentile(bm, 100 - a) * 1e4, p1=np.nanmean(bm <= 0), sd=np.nanstd(bm) * 1e4,
                win=(bas['r'] > 0).mean() * 100, uncond=bench * 1e4, delta=(mean - bench) * 1e4,
                d_lo=np.nanpercentile(db, 2.5) * 1e4, d_hi=np.nanpercentile(db, 97.5) * 1e4, d_p1=np.nanmean(db <= 0),
                bas=bas, bysym=t.groupby('sym')['rc'].mean() * 1e4, bysym_n=t.groupby('sym')['rc'].count())


mem = legs[legs['sym'].isin(MEMBERS)]
print('=== P-0042 training evidence ===')
print('eligible member-cycles', len(mem), 'eligible signal days', mem['D'].nunique(), 'triggers', int(mem['trig'].sum()),
      'triggered days', mem[mem['trig']]['D'].nunique())

print('\n-- fillability and half-spread (bp): triggered member-cycles vs all eligible --')
rows = []
for name, g in (('triggered', mem[mem['trig']]), ('all eligible', mem)):
    for p in ['E', 'X1', 'X2']:
        o = ok(g, p); hs = g[p + '_half'] / g[p + '_mid'] * 1e4; miss = g[p + '_mid'].isna()
        rows.append(dict(set=name, point=p, n=len(g), fillable=int(o.sum()), missing=int(miss.sum()), wide_or_bad=int((~o & ~miss).sum()),
                         half_med=hs[o].median(), half_mean=hs[o].mean(), half_p90=hs[o].quantile(.9)))
print(pd.DataFrame(rows).round(1).to_string(index=False))
print('entry venue of triggered:', mem[mem['trig']]['E_exch'].value_counts(dropna=False).to_dict())

res = []; store = {}
for read in READS:
    for ex in EXITS:
        c05 = cell(legs, ex, read, 0.5); c0 = cell(legs, ex, read, 0.0); c1 = cell(legs, ex, read, 1.0)
        b = c05['bas']['r']
        h1 = b[b.index < SPLIT]; h2 = b[b.index >= SPLIT]
        row = dict(read=read, exit=ex, n=c05['n'], n_mem=c05['n_mem'], k0=c0['mean'], k0_delta=c0['delta'], k0_dlo=c0['d_lo'], k0_dhi=c0['d_hi'],
                   k05=c05['mean'], lo95=c05['lo'], hi95=c05['hi'], loB=c05['loB'], hiB=c05['hiB'], p1=c05['p1'], win=c05['win'],
                   k1=c1['mean'], k1_lo=c1['lo'], k1_hi=c1['hi'],
                   uncond=c05['uncond'], delta=c05['delta'], d_lo=c05['d_lo'], d_hi=c05['d_hi'], d_p1=c05['d_p1'],
                   h1=h1.mean() * 1e4, n_h1=len(h1), h2=h2.mean() * 1e4, n_h2=len(h2),
                   pos_members=int((c05['bysym'] > 0).sum()), drop5=b.sort_values().iloc[:-5].mean() * 1e4, sr=c05['mean'] / c05['sd'])
        for y in (2023, 2024, 2025):
            row[f'y{y}'] = b[b.index.year == y].mean() * 1e4
        for s_ in MEMBERS:
            row[s_] = c05['bysym'].get(s_, np.nan)
        for sub in ('up', 'down'):
            cs = cell(legs, ex, read, 0.5, sub=sub); cs0 = cell(legs, ex, read, 0.0, sub=sub)
            row.update({f'{sub}_n': cs['n'], f'{sub}_k0': cs0['mean'], f'{sub}_k05': cs['mean'], f'{sub}_lo': cs['lo'], f'{sub}_hi': cs['hi'],
                        f'{sub}_delta': cs['delta'], f'{sub}_dlo': cs['d_lo'], f'{sub}_dhi': cs['d_hi'], f'{sub}_k0delta': cs0['delta']})
        G = dict(G1=(c05['mean'] > 0) and (c05['lo'] > 0), G2=c05['delta'] > 0, G3=c1['mean'] > 0,
                 G4=(h1.mean() > 0) and (h2.mean() > 0), G5=int((c05['bysym'] > 0).sum()) >= 4)
        row.update(G); row['GATE'] = all(G.values()); res.append(row); store[(read, ex)] = c05
R = pd.DataFrame(res)
print('\n-- main 4 cells: basket mean per triggered cycle, bp --')
print(R[['read', 'exit', 'n', 'n_mem', 'k0', 'k05', 'lo95', 'hi95', 'loB', 'hiB', 'p1', 'k1', 'k1_lo', 'k1_hi', 'win', 'sr']].round(2).to_string(index=False))
print('\n-- conditional minus unconditional (k0.5; and k0 gross) --')
print(R[['read', 'exit', 'uncond', 'delta', 'd_lo', 'd_hi', 'd_p1', 'k0_delta', 'k0_dlo', 'k0_dhi']].round(2).to_string(index=False))
print('\n-- gates --')
print(R[['read', 'exit', 'h1', 'n_h1', 'h2', 'n_h2', 'pos_members', 'G1', 'G2', 'G3', 'G4', 'G5', 'GATE']].round(1).to_string(index=False))
print('\n-- by year / drop best 5 / by member (k0.5, bp) --')
print(R[['read', 'exit', 'y2023', 'y2024', 'y2025', 'drop5'] + MEMBERS].round(1).to_string(index=False))
print('\n-- up-signal days vs down-signal days (k0.5; delta = cond - uncond same side) --')
print(R[['read', 'exit', 'up_n', 'up_k0', 'up_k05', 'up_lo', 'up_hi', 'up_delta', 'up_dlo', 'up_dhi', 'up_k0delta',
         'down_n', 'down_k0', 'down_k05', 'down_lo', 'down_hi', 'down_delta', 'down_dlo', 'down_dhi', 'down_k0delta']].round(1).to_string(index=False))
print('members per triggered cycle (REV X2):', store[('REV', 'X2')]['bas']['n'].value_counts().sort_index().to_dict())
R.to_csv(os.path.join(OUT, 'main.csv'), index=False)
print('\nGATE passed cells:', R[R['GATE']][['read', 'exit']].values.tolist())

# ---------- report: long-only expressions ----------
print('\n-- report (a): reversal long leg only = down-signal days, see table above (down_* of REV rows) --')
print('-- report (b): SOXL up-signal days, buy SOXS at 20:00 instead of shorting SOXL (k0.5, bp) --')
sx = legs[legs['sym'] == 'SOXS'].set_index('D'); so = legs[(legs['sym'] == 'SOXL') & legs['trig'] & (legs['r'] > 0)].set_index('D')
for ex in EXITS:
    g = sx.reindex(so.index)
    rl = rets(g, ex, 0.5)[0].dropna(); rs = rets(so, ex, 0.5)[1].dropna()
    ua = rets(sx, ex, 0.5)[0].dropna()
    print(ex, 'SOXS long n %d mean %.1f | SOXL short same days n %d mean %.1f | SOXS long every eligible night n %d mean %.1f'
          % (len(rl), rl.mean() * 1e4, len(rs), rs.mean() * 1e4, len(ua), ua.mean() * 1e4))


# ---------- report: commission sensitivity (min $1 per order = 1 bp per side) ----------
print('\n-- sensitivity: commission = $1 per order only (k0.5 / k1 mean, 95% CI of k0.5, delta, gates) --')
COMM_MIN_ONLY = True
for read in READS:
    for ex in EXITS:
        c05 = cell(legs, ex, read, 0.5); c1 = cell(legs, ex, read, 1.0)
        b = c05['bas']['r']; h1 = b[b.index < SPLIT].mean(); h2 = b[b.index >= SPLIT].mean()
        G = [(c05['mean'] > 0) and (c05['lo'] > 0), c05['delta'] > 0, c1['mean'] > 0, (h1 > 0) and (h2 > 0), int((c05['bysym'] > 0).sum()) >= 4]
        print(read, ex, 'k05 %.1f [%.1f, %.1f] k1 %.1f delta %.1f [%.1f, %.1f] halves %.1f / %.1f pos %d gates %s -> %s'
              % (c05['mean'], c05['lo'], c05['hi'], c1['mean'], c05['delta'], c05['d_lo'], c05['d_hi'], h1 * 1e4, h2 * 1e4,
                 int((c05['bysym'] > 0).sum()), G, all(G)))
COMM_MIN_ONLY = False

# ---------- report: news nights only, and all triggers (no news exclusion) ----------
legs['trig_news'] = legs['trig_all'] & legs['news']
for name, col in (('news nights only', 'trig_news'), ('all triggers (news not excluded)', 'trig_all')):
    print('\n-- report: %s --' % name)
    for read in READS:
        for ex in EXITS:
            c0 = cell(legs, ex, read, 0.0, trigcol=col); c = cell(legs, ex, read, 0.5, trigcol=col); c1 = cell(legs, ex, read, 1.0, trigcol=col)
            if c is None:
                print(read, ex, 'n 0'); continue
            print(read, ex, 'n %d (mem %d) k0 %.1f k05 %.1f [%.1f, %.1f] k1 %.1f delta %.1f [%.1f, %.1f] k0delta %.1f'
                  % (c['n'], c['n_mem'], c0['mean'], c['mean'], c['lo'], c['hi'], c1['mean'], c['delta'], c['d_lo'], c['d_hi'], c0['delta']))
print('\n|r_AH| at trigger (non-news), pct: median %.2f mean %.2f' % (mem.loc[mem['trig'], 'r'].abs().median() * 100, mem.loc[mem['trig'], 'r'].abs().mean() * 100))
print('unconditional long every eligible night, member-equal, bp: ', {ex: {k: round(float(np.nanmean([rets(mem[mem['sym'] == s_], ex, k)[0].mean() for s_ in MEMBERS]) * 1e4), 1) for k in (0.0, 0.5, 1.0)} for ex in EXITS})
