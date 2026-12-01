"""P-0060 build (spec proposals/P-0060.md sections 2-3). NO RETURNS are computed here.
Signals: s_a (prev US close -> Korea close; source E = EWY overnight TRADES, source Q = KORU overnight BID_ASK mid),
s_b (QQQ prev close -> close of the 15:25 bar), rolling 60-obs thresholds (50/80/90th pct of previous valid |s|),
KORU quotes at 09:30 / 15:30 / 15:55, KORU eligibility gate (previous 20 days), EWY reference prices.
Reads ONLY through levetf_common.load_bars (time wall inside the loader); train() repeats the wall as first step.
Prints availability, signal distribution, spread table, the signal-source choice and the half split date.
Output: P-0060_tables/days.parquet, P-0060_tables/source_choice.txt
"""
import os, sys
import numpy as np, pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..'))
from levetf_common import load_bars, WALL  # noqa: E402

OUT = os.path.join(HERE, 'P-0060_tables'); os.makedirs(OUT, exist_ok=True)
NY = 'America/New_York'
LOOK = 60
HALF = pd.DatetimeIndex(['2023-07-03', '2023-11-24', '2024-07-03', '2024-11-29', '2024-12-24', '2025-07-03'])
GAPS = pd.DatetimeIndex(['2023-08-01', '2024-05-01', '2024-07-01', '2024-10-01', '2025-07-01', '2025-10-01'])
# KRX closed days, FROM MEMORY, UNVERIFIED (sensitivity only; spec section 2)
KRHOL = pd.DatetimeIndex([
    '2023-08-15', '2023-09-28', '2023-09-29', '2023-10-02', '2023-10-03', '2023-10-09', '2023-12-25', '2023-12-29',
    '2024-01-01', '2024-02-09', '2024-02-12', '2024-03-01', '2024-04-10', '2024-05-01', '2024-05-06', '2024-05-15',
    '2024-06-06', '2024-08-15', '2024-09-16', '2024-09-17', '2024-09-18', '2024-10-01', '2024-10-03', '2024-10-09',
    '2024-12-25', '2024-12-31',
    '2025-01-01', '2025-01-27', '2025-01-28', '2025-01-29', '2025-01-30', '2025-03-03', '2025-05-01', '2025-05-05',
    '2025-05-06', '2025-06-03', '2025-06-06', '2025-08-15', '2025-10-03', '2025-10-06', '2025-10-07', '2025-10-08',
    '2025-10-09'])


def train(d):
    return d[d.index < WALL]                                   # time wall: first step after reading


def valid(q):
    return (q['bid'] > 0) & (q['ask'] > q['bid']) & (q['half'] / q['mid'] <= 0.02)


def at(df, days, hhmm, col):
    ts = pd.DatetimeIndex([pd.Timestamp(x.strftime('%Y-%m-%d ') + hhmm, tz=NY) for x in days])
    return df[col].reindex(ts).values


def roll_thr(a):
    """a: |s| with NaN where invalid; thresholds from the PREVIOUS 60 valid values (current excluded)"""
    th = {50: [], 80: [], 90: []}; vals = []
    for x in a:
        for q in th:
            th[q].append(np.percentile(vals[-LOOK:], q) if len(vals) >= LOOK else np.nan)
        if not np.isnan(x):
            vals.append(x)
    return th


def main():
    lines = []
    def pr(s=''):
        print(s); lines.append(s)

    qq = train(load_bars('QQQ', 'TRADES'))
    ew = train(load_bars('EWY', 'TRADES'))
    kt = train(load_bars('KORU', 'TRADES'))
    kb = train(load_bars('KORU', 'BID_ASK'))

    rq = qq[qq['sess'] == 'RTH']; t = rq.index
    d930 = pd.DatetimeIndex(rq[(t.hour == 9) & (t.minute == 30)].index.tz_localize(None).normalize())
    d1555 = pd.DatetimeIndex(rq[(t.hour == 15) & (t.minute == 55)].index.tz_localize(None).normalize())
    tdays = d930.intersection(d1555)                           # trading days present in the data
    pr(f'QQQ trading days in data {len(tdays)} {tdays.min().date()} .. {tdays.max().date()}')
    postgap = pd.DatetimeIndex([tdays[tdays > g].min() for g in GAPS if (tdays > g).any()])
    pr(f'gap days present in data (should be 0): {int(tdays.isin(GAPS).sum())}; post-gap days: {[str(x.date()) for x in postgap]}')

    D = pd.DataFrame(index=tdays); D.index.name = 'D'
    D['prev'] = [pd.NaT] + list(tdays[:-1])
    D['half'] = D.index.isin(HALF); D['postgap'] = D.index.isin(postgap); D['krhol'] = D.index.isin(KRHOL)

    # ---- last RTH bar (<= 15:55) close per day: QQQ, EWY; KORU 15:55 mid ----
    def last_rth_close(df):
        r = df[(df['sess'] == 'RTH') & (df['volume'] > 0)]
        return r.groupby('cycle')['close'].last()
    qc = last_rth_close(qq); ec = last_rth_close(ew)
    D['qqq_prev_close'] = qc.reindex(D['prev']).values
    D['ewy_prev_close'] = ec.reindex(D['prev']).values
    kbv = kb[valid(kb)]
    prev_ok = D['prev'].notna()
    D['koru_prev_mid'] = np.nan
    D.loc[prev_ok, 'koru_prev_mid'] = at(kbv, D.loc[prev_ok, 'prev'], '15:55', 'mid')

    # ---- Korea close K(D) in ET and the [K, K+30m) window ----
    K = pd.DatetimeIndex([pd.Timestamp(x.strftime('%Y-%m-%d 15:30'), tz='Asia/Seoul').tz_convert(NY) for x in D.index])
    D['K_et'] = [k.strftime('%H:%M') for k in K]
    ewon = ew[(ew['sess'] == 'ON') & (ew['volume'] > 0)]
    kbon = kbv[kbv['sess'] == 'ON']
    p1e, p1q, p1q_half, lag_e = [], [], [], []
    for k in K:
        w = ewon[(ewon.index >= k) & (ewon.index < k + pd.Timedelta(minutes=30))]
        p1e.append(w['close'].iloc[0] if len(w) else np.nan)
        lag_e.append((w.index[0] - k).total_seconds() / 60 if len(w) else np.nan)
        w = kbon[(kbon.index >= k) & (kbon.index < k + pd.Timedelta(minutes=30))]
        p1q.append(w['mid'].iloc[0] if len(w) else np.nan)
        p1q_half.append((w['half'] / w['mid']).iloc[0] * 1e4 if len(w) else np.nan)
    D['p1_e'] = p1e; D['p1_q'] = p1q; D['p1_q_half_bp'] = p1q_half; D['p1_e_lag_min'] = lag_e
    D['s_E'] = D['p1_e'] / D['ewy_prev_close'] - 1
    D['s_Q'] = D['p1_q'] / D['koru_prev_mid'] - 1

    # ---- (b) QQQ prev close -> close of 15:25 bar ----
    D['qqq_1525'] = at(qq, D.index, '15:25', 'close')
    D['s_b'] = D['qqq_1525'] / D['qqq_prev_close'] - 1

    # ---- reference: EWY legs / waps (report items only) ----
    ewpre = ew[(ew['sess'] == 'PRE') & (ew['volume'] > 0)]
    D['ewy_pre_last'] = ewpre.groupby('cycle')['close'].last().reindex(D.index).values
    for hhmm in ('09:30', '15:25', '15:30', '15:55'):
        p = 'ewy' + hhmm.replace(':', '')
        D[p + '_wap'] = at(ew, D.index, hhmm, 'wap'); D[p + '_close'] = at(ew, D.index, hhmm, 'close')

    # ---- KORU quotes and trade counts ----
    for hhmm in ('09:30', '15:30', '15:55'):
        p = 'q' + hhmm.replace(':', '')
        D[p + '_mid'] = at(kb, D.index, hhmm, 'mid'); D[p + '_half'] = at(kb, D.index, hhmm, 'half'); D[p + '_bid'] = at(kb, D.index, hhmm, 'bid')
        D['c' + hhmm.replace(':', '')] = at(kt, D.index, hhmm, 'count')
    def okq(p):
        m, h, b = D[p + '_mid'], D[p + '_half'], D[p + '_bid']
        return m.notna() & h.notna() & (b > 0) & (h >= 0) & (h / m <= 0.02)

    # ---- eligibility gate: previous 20 full trading days ----
    full = ~D['half']
    for T in ('0930', '1530'):
        both = (okq('q' + T) & okq('q1555')).astype(float).where(full)
        hs = (D['q' + T + '_half'] / D['q' + T + '_mid'] * 1e4).where(okq('q' + T) & full)
        trd = (D['c' + T].fillna(0) >= 1).astype(float).where(full)
        fb = both.dropna(); fh = hs.reindex(fb.index); ft = trd.dropna()
        n_both = fb.rolling(20).sum().shift(1); m_half = fh.rolling(20, min_periods=1).mean().shift(1); n_trd = ft.rolling(20).sum().shift(1)
        D['g_both_' + T] = n_both.reindex(D.index); D['g_half_' + T] = m_half.reindex(D.index); D['g_trd_' + T] = n_trd.reindex(D.index)
        D['elig_' + T] = (D['g_both_' + T] >= 18) & (D['g_half_' + T] <= 30) & (D['g_trd_' + T] >= 18)

    # ---- base validity (main: post-gap days invalid; orig: kept) ----
    D['base'] = full & D['prev'].notna()
    D['base_main'] = D['base'] & ~D['postgap']
    base = D[D['base_main']]
    pr(f'\nfull-session days with a previous day {int(D["base"].sum())}; main (ex post-gap) {len(base)}')

    # ---- (a) source availability and choice (availability + spread only) ----
    avE = base['s_E'].notna().mean(); avQ = base['s_Q'].notna().mean()
    comb = base['s_E'].where(base['s_E'].notna(), base['s_Q'] / 3); avC = comb.notna().mean()
    qh = base['p1_q_half_bp']
    pr('\n(a) signal-source availability on main days')
    pr(f'  E (EWY ON TRADES first traded bar in [K,K+30m)): {avE:.3f}  (P0 missing {int(base["ewy_prev_close"].isna().sum())}, P1 missing {int(base["p1_e"].isna().sum())}); '
       f'lag of first traded bar after K, min: median {base["p1_e_lag_min"].median():.0f} mean {base["p1_e_lag_min"].mean():.1f}')
    pr(f'  Q (KORU ON BID_ASK first valid bar in [K,K+30m)): {avQ:.3f}  (P0 missing {int(base["koru_prev_mid"].isna().sum())}, P1 missing {int(base["p1_q"].isna().sum())}); '
       f'P1 half-spread bp median {qh.median():.1f} mean {qh.mean():.1f} p90 {qh.quantile(.9):.1f}')
    pr(f'  combined: {avC:.3f}')
    pr('  availability by year  E: ' + str(base['s_E'].notna().groupby(base.index.year).mean().round(3).to_dict()) + '  Q: ' + str(base['s_Q'].notna().groupby(base.index.year).mean().round(3).to_dict()))
    if avE >= 0.90: src = 'E'
    elif avQ >= 0.90 and qh.mean() <= 100: src = 'Q'
    elif avC >= 0.80: src = 'C'
    else: src = 'NONE'
    pr(f'SOURCE CHOICE (a): {src}')
    both_ = base.dropna(subset=['s_E', 's_Q'])
    if len(both_) > 30:
        pr(f'  cross-check where both exist (n {len(both_)}): corr(s_E, s_Q) {both_["s_E"].corr(both_["s_Q"]):.3f}, slope s_Q on s_E {np.polyfit(both_["s_E"], both_["s_Q"], 1)[0]:.2f}')
    D['s_C'] = D['s_E'].where(D['s_E'].notna(), D['s_Q'] / 3)
    D['s_a'] = D['s_' + src] if src != 'NONE' else np.nan
    D['s_alt'] = D['s_Q'] if src == 'E' else D['s_E']

    # ---- thresholds: variants main / orig (gap) / krhol-excluded ----
    def flags(scol, mask, suf, elig):
        a = D[scol].abs().where(mask & D[scol].notna())
        th = roll_thr(a.values)
        D['warm' + suf] = ~np.isnan(np.array(th[80])) & mask.values
        for q in th:
            s2 = suf + ('' if q == 80 else f'_{q}')
            D['thr' + s2] = th[q]
            v = mask & D[scol].notna() & D['warm' + suf] & D[elig]
            D['U' + s2] = v & (D[scol] >= D['thr' + s2]); D['Dn' + s2] = v & (D[scol] <= -D['thr' + s2])
        D['in' + suf] = D['warm' + suf] & D[elig]            # days in the unconditional benchmark

    flags('s_a', D['base_main'], '_a', 'elig_0930')
    flags('s_b', D['base_main'], '_b', 'elig_1530')
    flags('s_a', D['base'], '_a_orig', 'elig_0930')
    flags('s_b', D['base'], '_b_orig', 'elig_1530')
    flags('s_a', D['base_main'] & ~D['krhol'], '_a_exkr', 'elig_0930')
    flags('s_alt', D['base_main'], '_alt', 'elig_0930')
    # user's rule for (b): |s_b| >= 1.5 %
    D['U_b_user'] = D['in_b'] & (D['s_b'] >= 0.015); D['Dn_b_user'] = D['in_b'] & (D['s_b'] <= -0.015)

    for tag, scol, T in (('a', 's_a', '0930'), ('b', 's_b', '1530')):
        w = D[D['warm_' + tag]]; e = D[D['in_' + tag]]
        pr(f'\n({tag}) warm days {len(w)} first warm {w.index.min().date() if len(w) else None}; valid signal among warm {int(w[scol].notna().sum())}; '
           f'eligible (gate) {len(e)}; gate fails among warm: both<18 {int((w["g_both_"+T] < 18).sum())}, half>30bp {int((w["g_half_"+T] > 30).sum())}, trades<18 {int((w["g_trd_"+T] < 18).sum())}')
        pr(f'  |s| median {e[scol].abs().median()*100:.2f}% mean {e[scol].abs().mean()*100:.2f}% p80 {e[scol].abs().quantile(.8)*100:.2f}% p90 {e[scol].abs().quantile(.9)*100:.2f}% max {e[scol].abs().max()*100:.2f}%'
           f'  thr80 median {e["thr_"+tag].median()*100:.2f}%  s>0 share {(e[scol] > 0).mean():.3f}')
        med = e.index[len(e) // 2] if len(e) else None
        pr(f'  HALF SPLIT (median date of warm eligible cycles): {med.date() if med is not None else None}')
        for c in ('U', 'Dn'):
            for q in ('', '_50', '_90'):
                x = D[D[f'{c}_{tag}{q}']]
                pr(f'  {c}{q or "_80":4s} n {len(x):4d} rate {len(x)/max(len(e),1):.3f} by year {x.groupby(x.index.year).size().to_dict()} mean |s| {x[scol].abs().mean()*100:.2f}%')
    pr(f"\n(b) user rule |s_b| >= 1.5%: U {int(D['U_b_user'].sum())} Dn {int(D['Dn_b_user'].sum())}")
    pr(f"(a) Korea-holiday (memory list) days among U/Dn triggers: {int(((D['U_a'] | D['Dn_a']) & D['krhol']).sum())}; warm eligible krhol days {int((D['in_a'] & D['krhol']).sum())}")
    pr(f"(a) and (b) triggered on the same day: {int(((D['U_a'] | D['Dn_a']) & (D['U_b'] | D['Dn_b'])).sum())}")
    ext = D[D['in_a']].sort_values('s_a', key=np.abs, ascending=False).head(5)
    pr('(a) five largest |s_a|: ' + ', '.join(f'{i.date()} {v*100:+.1f}%' for i, v in ext['s_a'].items()))

    # ---- spread table (no returns) ----
    pr('\nKORU half-spread (bp) and fillability: all eligible days | triggered days')
    for tag, T in (('a', '0930'), ('b', '1530')):
        e = D[D['in_' + tag]]; tg = e['U_' + tag] | e['Dn_' + tag]
        for p in ('q' + T, 'q1555'):
            m, h, b = e[p + '_mid'], e[p + '_half'], e[p + '_bid']
            ok = m.notna() & (b > 0) & (h >= 0) & (h / m <= 0.02); hs = h / m * 1e4
            pr(f'  ({tag}) {p[1:]} n {len(e):4d} fillable {ok.mean():.3f} half med {hs[ok].median():6.1f} mean {hs[ok].mean():6.1f} p90 {hs[ok].quantile(.9):6.1f}'
               f' | trig n {int(tg.sum()):3d} fillable {ok[tg].mean():.3f} med {hs[ok & tg].median():6.1f} mean {hs[ok & tg].mean():6.1f}')
        pr(f'  ({tag}) KORU price at entry: median {e["q"+T+"_mid"].median():.2f} min {e["q"+T+"_mid"].min():.2f} max {e["q"+T+"_mid"].max():.2f}; trades in entry bar: median count {e["c"+T].median():.0f}, p10 {e["c"+T].quantile(.1):.0f}')

    D['entry_ts_a'] = pd.DatetimeIndex([pd.Timestamp(x.strftime('%Y-%m-%d 09:30'), tz=NY) for x in D.index])
    D = D[D['entry_ts_a'] < WALL]
    D.to_parquet(os.path.join(OUT, 'days.parquet'))
    open(os.path.join(OUT, 'source_choice.txt'), 'w').write('\n'.join(lines) + '\n')


if __name__ == '__main__':
    main()
