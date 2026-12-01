"""Step 2 statistics (SPEC §7). Reads data/trades.parquet, prints markdown.

    ../spx_fly/.venv/bin/python -I src/step2_stats.py > reports/step2_tables.md
"""
import os

import numpy as np
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
T = pd.read_parquet(os.path.join(ROOT, "data", "trades.parquet"))
T["d"] = pd.to_datetime(T.date)
T["week"] = T.d.dt.strftime("%G-%V")
T["year"] = T.d.dt.year
RNG = np.random.default_rng(20261125)
NB = 10_000
M = 3


def md(df, index=True):
    df = df.reset_index() if index else df
    out = ["| " + " | ".join(map(str, df.columns)) + " |", "|" + "---|" * len(df.columns)]
    out += ["| " + " | ".join(str(v) for v in r) + " |" for r in df.itertuples(index=False)]
    return "\n".join(out)


def stationary_boot(values, weeks, mean_block=4, nb=NB):
    """Stationary bootstrap over ISO-week blocks; returns bootstrap means of the per-day mean."""
    wk = pd.Series(values).groupby(np.asarray(weeks))
    sums, cnts = wk.sum().values, wk.count().values
    n = len(sums)
    p = 1.0 / mean_block
    out = np.empty(nb)
    for b in range(nb):
        idx = np.empty(n, dtype=int)
        idx[0] = RNG.integers(n)
        jump = RNG.random(n) < p
        starts = RNG.integers(n, size=n)
        for i in range(1, n):
            idx[i] = starts[i] if jump[i] else (idx[i - 1] + 1) % n
        out[b] = sums[idx].sum() / cnts[idx].sum()
    return out


def wilson(x, n, z=1.96):
    if n == 0:
        return (np.nan, np.nan)
    ph = x / n
    den = 1 + z * z / n
    c = (ph + z * z / (2 * n)) / den
    h = z * np.sqrt(ph * (1 - ph) / n + z * z / (4 * n * n)) / den
    return c - h, c + h


def summarize(v, weeks, nb=NB):
    v = np.asarray(v, dtype=float)
    bm = stationary_boot(v, weeks, nb=nb)
    lo, hi = np.percentile(bm, [2.5, 97.5])
    blo, bhi = np.percentile(bm, [100 * 0.05 / M / 2, 100 * (1 - 0.05 / M / 2)])
    win = (v > 0).sum()
    wl, wh = wilson(win, len(v))
    return {"n": len(v), "均值": round(v.mean(), 1), "95%": f"[{lo:.1f}, {hi:.1f}]", "Bonf": f"[{blo:.1f}, {bhi:.1f}]",
            "P(≤0)": round((bm <= 0).mean(), 3), "胜率": f"{win / len(v):.1%} [{wl:.0%}, {wh:.0%}]",
            "中位": round(np.median(v), 1)}


def cell(centre, entry="15:30", k=0.5):
    return T[(T.centre == centre) & (T.entry == entry) & (T.k == k)].set_index("date")


print("# 第 2 步表（15 宽，出场 = 价值 ≥ 3 × 成本，否则持到结算；美元 / 1 组）\n")

# ---- primary
print("## 1. 主格：15:30、中心 G1（Datrix 墙条最大 Gamma）、k 0.5\n")
g = cell("G1")
rows = []
for col, name in (("pnl_x3", "主规则：价值 3 倍或结算"), ("pnl_hold", "持到结算"), ("pnl_x4", "利润 3 倍（价值 4 倍）或结算")):
    rows.append({"出场": name, **summarize(g[col].values, g.week.values)})
print(md(pd.DataFrame(rows), index=False))
print(f"\n3 倍出场触发的天：{(g.exit_x3 != '').sum()} / {len(g)}；入场中间价中位 {g.mid_pts.median():.2f} 点（15 宽最大价值 15 点，"
      f"成本 ≥ 5 点时 3 倍不可能达到：这样的天占 {(g.cost >= 500).mean():.0%}）\n")

# ---- k levels and entries
print("## 2. 各成本假设与入场时刻（G1，主规则）\n")
rows = []
for entry in ["15:30", "15:40", "15:50"]:
    for k in [0.0, 0.2, 0.5, 1.0]:
        g = cell("G1", entry, k)
        rows.append({"入场": entry, "k": k, **summarize(g.pnl_x3.values, g.week.values, nb=2000)})
print(md(pd.DataFrame(rows), index=False))

# ---- controls
print("\n## 3. 对照：同时刻、同 15 宽、同出场（15:30，k 0.5）\n")
rows = []
for c in ["G1", "ATM", "R25", "G2", "G3", "G4"]:
    g = cell(c)
    rows.append({"中心": c, **summarize(g.pnl_x3.values, g.week.values, nb=2000)})
print(md(pd.DataFrame(rows), index=False))

print("\n### 配对差（G1 − 对照，同日；主比较）\n")
rows = []
g1 = cell("G1")
for c in ["ATM", "R25"]:
    o = cell(c)
    j = g1[["pnl_x3", "week", "center"]].join(o[["pnl_x3", "center"]], rsuffix="_o", how="inner")
    for tag, sub in (("全部天", j), ("中心不同的天", j[j.center != j.center_o])):
        rows.append({"对照": c, "样本": tag, **summarize((sub.pnl_x3 - sub.pnl_x3_o).values, sub.week.values)})
print(md(pd.DataFrame(rows), index=False))

# ---- years / weekday
print("\n## 4. 分年（G1，15:30，k 0.5，主规则）\n")
g = cell("G1")
print(md(g.groupby("year").pnl_x3.agg(["count", "mean", "median", lambda x: f"{(x > 0).mean():.0%}"]).round(1)
         .rename(columns={"count": "天", "mean": "均值", "median": "中位", "<lambda_0>": "胜率"})))
print("\n对照 ATM、R25 分年均值：\n")
print(md(T[(T.entry == "15:30") & (T.k == 0.5) & T.centre.isin(["G1", "ATM", "R25"])]
         .pivot_table(index="year", columns="centre", values="pnl_x3", aggfunc="mean").round(1)))

print("\n星期（G1）：\n")
print(md(g.groupby(g.d.dt.day_name()).pnl_x3.agg(["count", "mean"]).round(1)))

# ---- robustness
print("\n## 5. 去掉最好的 5 天\n")
for c in ["G1", "ATM", "R25"]:
    v = np.sort(cell(c).pnl_x3.values)
    print(f"- {c}: 全部 {v.mean():.1f}，去掉最好 5 天 {v[:-5].mean():.1f}")

# ---- by entry cost and distance
print("\n## 6. 按入场成本分档（15:30，k 0.5，主规则；所有中心合并去重前分开报）\n")
sub = T[(T.entry == "15:30") & (T.k == 0.5) & T.centre.isin(["G1", "ATM", "R25"])].copy()
sub["cost_bin"] = pd.cut(sub.mid_pts, [0, 1.5, 2.5, 4, 6, 9, 15], labels=["<1.5", "1.5–2.5", "2.5–4", "4–6", "6–9", "≥9"])
t = sub.groupby(["centre", "cost_bin"], observed=True).agg(天=("pnl_x3", "count"), 均值=("pnl_x3", "mean"),
                                                         胜率=("pnl_x3", lambda x: f"{(x > 0).mean():.0%}"),
                                                         触发3倍=("exit_x3", lambda x: f"{(x != '').mean():.0%}")).round(1)
print(md(t))

print("\n## 7. 按中心离现价的距离（G1，15:30，k 0.5）\n")
g = cell("G1").copy()
g["dist"] = (g.center - g.S).abs()
g["dbin"] = pd.cut(g.dist, [-0.1, 2.5, 7.5, 12.5, 17.5, 25, 1000], labels=["0–2.5", "2.5–7.5", "7.5–12.5", "12.5–17.5", "17.5–25", ">25"])
print(md(g.groupby("dbin", observed=True).agg(天=("pnl_x3", "count"), 均值=("pnl_x3", "mean"), 成本中位=("mid_pts", "median"),
                                              胜率=("pnl_x3", lambda x: f"{(x > 0).mean():.0%}")).round(1)))
