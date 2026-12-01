"""Descriptive look at SPX's last 30 minutes in 1-second bars (TWS). No trading rule.

    ../spx_fly/.venv/bin/python -I src/close_1s_stats.py > reports/close_1s_tables.md
"""
import glob
import os
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)


def md(df, index=True):
    df = df.reset_index() if index else df
    out = ["| " + " | ".join(map(str, df.columns)) + " |", "|" + "---|" * len(df.columns)]
    out += ["| " + " | ".join(str(v) for v in r) + " |" for r in df.itertuples(index=False)]
    return "\n".join(out)


def load():
    out = []
    for f in sorted(glob.glob(os.path.join(ROOT, "data", "spx_1s_close", "*.parquet"))):
        d = pd.read_parquet(f)
        d["ts"] = d.ts.dt.tz_convert("America/New_York").dt.tz_localize(None)
        d["date"] = os.path.basename(f)[:8]
        out.append(d)
    return pd.concat(out, ignore_index=True)


def settle_table():
    dly = pd.read_parquet(os.path.join(ROOT, "data", "spx_daily_tws.parquet"))
    s = {pd.Timestamp(x).strftime("%Y%m%d"): c for x, c in zip(dly.date, dly.close)}
    cal = pd.read_parquet(os.path.join(ROOT, "..", "spx_fly", "data", "clean", "calendar.parquet"))
    for d, c in zip(pd.to_datetime(cal.index).strftime("%Y%m%d"), cal.settle):
        s.setdefault(d, c)
    return s, {pd.Timestamp(x).strftime("%Y%m%d"): c for x, c in zip(dly.date, dly.close)}, \
        {d: c for d, c in zip(pd.to_datetime(cal.index).strftime("%Y%m%d"), cal.settle)}


def main():
    b = load()
    settle, tws_close, eod_close = settle_table()
    days = sorted(b.date.unique())
    end = b.groupby("date").ts.max()
    full = [d for d in days if end[d].strftime("%H:%M:%S") == "15:59:59"]
    b = b[b.date.isin(full)]
    print(f"# SPX 收盘前 30 分钟（1 秒线，TWS）\n\n日数 {len(full)}（{full[0]} → {full[-1]}，剔除半天 {len(days) - len(full)} 天）\n")

    both = [d for d in full if d in tws_close and d in eod_close]
    if both:
        diff = np.array([tws_close[d] - eod_close[d] for d in both])
        print(f"核对：TWS 日线收盘 vs ThetaData 官方收盘，{len(both)} 天，|差| 最大 {np.abs(diff).max():.2f}\n")

    rows = []
    for d, g in b.groupby("date"):
        g = g.set_index("ts").close
        X = settle[d]
        t = lambda hh, mm, ss=0: g.asof(pd.Timestamp(f"{d[:4]}-{d[4:6]}-{d[6:]} {hh}:{mm:02d}:{ss:02d}"))
        last = g.iloc[-1]
        r = {"date": d, "X": X, "last": last, "gap_close": X - last}
        for lab, (hh, mm, ss) in {"10m": (15, 49, 59), "5m": (15, 54, 59), "2m": (15, 57, 59), "1m": (15, 58, 59),
                                   "30s": (15, 59, 29), "10s": (15, 59, 49)}.items():
            r[f"mv_{lab}"] = X - t(hh, mm, ss)
        last60 = g[g.index >= pd.Timestamp(f"{d[:4]}-{d[4:6]}-{d[6:]} 15:59:00")]
        r["cross5_last60"] = int((np.floor(last60 / 5).diff().fillna(0) != 0).sum())
        r["range_last5m"] = g[g.index >= pd.Timestamp(f"{d[:4]}-{d[4:6]}-{d[6:]} 15:55:00")].agg(lambda s: s.max() - s.min())
        rows.append(r)
    R = pd.DataFrame(rows)

    print("## 1. 官方收盘 − 最后一根 1 秒线（15:59:59）\n")
    q = R.gap_close.abs().quantile([.5, .75, .9, .99]).round(2)
    print(f"|差| 中位 {q[.5]}，p75 {q[.75]}，p90 {q[.9]}，p99 {q[.99]}，最大 {R.gap_close.abs().max():.2f} 点；"
          f"差 > 1 点的天 {(R.gap_close.abs() > 1).mean():.0%}；平均（带号）{R.gap_close.mean():+.2f}\n")

    print("## 2. 从收盘前某时刻到官方收盘的移动（点）\n")
    t = []
    for lab in ["10m", "5m", "2m", "1m", "30s", "10s"]:
        v = R[f"mv_{lab}"]
        t.append({"距收盘": lab, "|移动| 中位": round(v.abs().median(), 2), "p75": round(v.abs().quantile(.75), 2),
                  "p90": round(v.abs().quantile(.9), 2), "p99": round(v.abs().quantile(.99), 2),
                  "> 5 点": f"{(v.abs() > 5).mean():.0%}", "> 10 点": f"{(v.abs() > 10).mean():.0%}",
                  "均值(带号)": round(v.mean(), 2)})
    print(md(pd.DataFrame(t), index=False))

    print("\n## 3. 每分钟的波动（1 秒收益平方和开根号，点；各天中位）\n")
    b2 = b.sort_values(["date", "ts"]).copy()
    b2["r"] = b2.groupby("date").close.diff()
    b2["min"] = b2.ts.dt.strftime("%H:%M")
    rv = b2.groupby(["date", "min"]).r.apply(lambda x: np.sqrt((x ** 2).sum())).unstack()
    med = rv.median().round(2)
    print(md(pd.DataFrame({"分钟": med.index, "波动中位": med.values}), index=False))

    print("\n## 4. 最后 60 秒内穿过 5 点整数档的次数\n")
    c = R.cross5_last60.value_counts().sort_index()
    print(md(pd.DataFrame({"次数": c.index, "天": c.values, "占比": [f"{x / len(R):.0%}" for x in c.values]}), index=False))
    print(f"\n最后 5 分钟的高低差：中位 {R.range_last5m.median():.2f}，p90 {R.range_last5m.quantile(.9):.2f} 点\n")

    tr = os.path.join(ROOT, "data", "trades.parquet")
    if os.path.exists(tr):
        T = pd.read_parquet(tr)
        G = T[(T.centre == "G1") & (T.entry == "15:50") & (T.k == 0.5)][["date", "center", "S"]]
        G = G.merge(R[["date", "X", "mv_10m"]], on="date")
        b15 = b.set_index("ts")
        G["S1550"] = [b15[b15.date == d].close.asof(pd.Timestamp(f"{d[:4]}-{d[4:6]}-{d[6:]} 15:49:59")) for d in G.date]
        G["dist"] = G.center - G.S1550
        G = G[G.dist.abs() >= 5]
        G["toward"] = np.sign(G.dist) * (G.X - G.S1550)        # + = moved toward max gamma
        G["closed_frac"] = G.toward / G.dist.abs()
        print(f"## 5. 最后 10 分钟是否往墙条最大 Gamma 走（15:50 的 G1，离现价 ≥ 5 点的天，n = {len(G)}）\n")
        if len(G):
            boot = np.array([np.random.default_rng(i).choice(G.toward.values, len(G)).mean() for i in range(4000)])
            print(f"- 往 G1 方向的移动：均值 {G.toward.mean():+.2f} 点 [{np.percentile(boot, 2.5):+.2f}, {np.percentile(boot, 97.5):+.2f}]，"
                  f"往 G1 走的天 {(G.toward > 0).mean():.0%}")
            print(f"- 走完到 G1 距离的比例：中位 {G.closed_frac.median():+.2f}")
            print(f"- 只取离现价 ≥ 15 点：n = {(G.dist.abs() >= 15).sum()}，均值 {G[G.dist.abs() >= 15].toward.mean():+.2f}")
            print(f"- 覆盖日期 {G.date.min()} → {G.date.max()}（ThetaData 期权数据只到 2026-10-29 的 clean 版）")


if __name__ == "__main__":
    main()
