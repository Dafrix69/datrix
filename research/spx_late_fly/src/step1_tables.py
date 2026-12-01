"""Step 1 tables from data/entry.parquet + data/centres.parquet (entry prices only, no outcomes).

    ../spx_fly/.venv/bin/python -I src/step1_tables.py > reports/step1_tables.md
"""
import os

import numpy as np
import pandas as pd


def md(df, index=True):
    df = df.reset_index() if index else df
    cols = [str(x) for x in df.columns]
    out = ["| " + " | ".join(cols) + " |", "|" + "---|" * len(cols)]
    out += ["| " + " | ".join(str(v) for v in r) + " |" for r in df.itertuples(index=False)]
    return "\n".join(out)

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
e = pd.read_parquet(os.path.join(ROOT, "data", "entry.parquet"))
c = pd.read_parquet(os.path.join(ROOT, "data", "centres.parquet"))
c["year"] = c.date.str[:4]

print("## 1. 样本\n")
print(f"日数 {c.date.nunique()}；入场时刻 × 日 {len(c)}；无快照 {int(c.get('skip', pd.Series(dtype=str)).notna().sum())}\n")

print("## 2. 中心的位置（|中心 − 现价|，点；以及占隐含移动 I 的倍数）\n")
rows = []
for entry, name in [(t, n) for t in ["15:30", "15:40", "15:50"] for n in ["G1", "G2", "G3", "G4", "ATM", "R25"]]:
    g = c[c.entry == entry]
    d = (g[name] - g.S).abs()
    r = d / g.I
    rows.append({"入场": entry, "中心": name, "缺失": int(g[name].isna().sum()), "距离中位": round(d.median(), 1),
                 "距离 p90": round(d.quantile(0.9), 1), "距离/I 中位": round(r.median(), 2), "距离/I p90": round(r.quantile(0.9), 2),
                 "I 中位": round(g.I.median(), 2)})
print(md(pd.DataFrame(rows), index=False))

print("\n## 3. 中心重合率（同日同时刻，与 G1 相同的比例）\n")
rows = []
for entry, g in c.groupby("entry"):
    row = {"入场": entry}
    for n in ["G2", "G3", "G4", "ATM", "R25"]:
        ok = g.G1.notna() & g[n].notna()
        row[f"=G1 {n}"] = f"{(g.G1[ok] == g[n][ok]).mean():.0%}"
    rows.append(row)
print(md(pd.DataFrame(rows), index=False))

print("\n## 4. G1 中心的入场成本（中间价，点 / 组）与有效率，按固定翅宽\n")
for entry in ["15:30", "15:40", "15:50"]:
    g = e[(e.centre == "G1") & (e.entry == entry) & (e.rule == "w")]
    t = g.groupby("w").apply(lambda x: pd.Series({
        "有效率": f"{x.valid.mean():.0%}",
        "中位": round(x.mid_pts.median(), 2), "p25": round(x.mid_pts.quantile(.25), 2), "p75": round(x.mid_pts.quantile(.75), 2),
        "k0.5 半点差和 中位": round(x.half_spread_pts.median(), 2),
        "成本∈[1.5,2.5] 占比": f"{x.mid_pts.between(1.5, 2.5).mean():.0%}"}))
    print(f"**{entry}**\n")
    print(md(t))
    print()

print("## 5. G1 中心，翅宽 = round5(m × I)，入场成本（中间价）\n")
for entry in ["15:30", "15:40", "15:50"]:
    g = e[(e.centre == "G1") & (e.entry == entry) & (e.rule == "m")]
    t = g.groupby("param").apply(lambda x: pd.Series({
        "有效率": f"{x.valid.mean():.0%}", "翅宽中位": x.w.median(), "翅宽分布": x.w.value_counts().sort_index().to_dict(),
        "中位": round(x.mid_pts.median(), 2), "p25": round(x.mid_pts.quantile(.25), 2), "p75": round(x.mid_pts.quantile(.75), 2),
        "成本∈[1.5,2.5] 占比": f"{x.mid_pts.between(1.5, 2.5).mean():.0%}"}))
    print(f"**{entry}**\n")
    print(md(t))
    print()

print("## 6. 15:30，三种中心在同一翅宽规则下的入场成本中位（中间价）\n")
g = e[(e.entry == "15:30") & e.centre.isin(["G1", "ATM", "R25"])]
t = g.pivot_table(index=["rule", "param"], columns="centre", values="mid_pts", aggfunc="median").round(2)
print(md(t))

print("\n## 7. 无效的原因（G1，15:30，所有翅宽）\n")
g = e[(e.centre == "G1") & (e.entry == "15:30")]
print(md(g.why.replace("", "valid").value_counts().to_frame("行数")))

print("\n## 8. 隐含移动 I（15:30）按年\n")
print(md(c[c.entry == "15:30"].groupby("year").I.describe(percentiles=[.25, .5, .75]).round(2)))

print("\n## 9. 成本落在 1.5–2.5 点的天数占比（中间价），按中心 × 固定翅宽，15:30\n")
g = e[(e.entry == "15:30") & (e.rule == "w")]
t = g.assign(inband=g.mid_pts.between(1.5, 2.5)).pivot_table(index="w", columns="centre", values="inband", aggfunc="mean")
print(md((t * 100).round(0).astype("Int64").astype(str) + " %"))
t = g.pivot_table(index="w", columns="centre", values="mid_pts", aggfunc="median").round(2)
print("\n中位成本：\n")
print(md(t))

print("\n## 10. 成本按中心离现价的距离（15:30，中心不限，固定翅宽，中间价中位 / 落在 1.5–2.5 的占比）\n")
g = e[(e.entry == "15:30") & (e.rule == "w")].copy()
g["d"] = g.dist.abs()
g["dbin"] = pd.cut(g.d, [-0.1, 2.5, 7.5, 12.5, 17.5, 25, 1000], labels=["0-2.5", "2.5-7.5", "7.5-12.5", "12.5-17.5", "17.5-25", ">25"])
t = g.groupby(["dbin", "w"], observed=True).mid_pts.agg(["count", "median", lambda x: f"{x.between(1.5, 2.5).mean():.0%}"]).round(2)
t.columns = ["行数", "中位", "在 1.5–2.5"]
print(md(t.reset_index().pivot(index="dbin", columns="w", values="中位")))
print("\n落在 1.5–2.5 的占比：\n")
print(md(t.reset_index().pivot(index="dbin", columns="w", values="在 1.5–2.5")))

print("\n## 11. G1 与两个对照都不同的天（H2 的有效样本）\n")
rows = []
for entry, h in c.groupby("entry"):
    rows.append({"入场": entry, "G1≠ATM 且 G1≠R25": f"{((h.G1 != h.ATM) & (h.G1 != h.R25)).mean():.0%}",
                 "G1≠ATM": f"{(h.G1 != h.ATM).mean():.0%}", "G1≠R25": f"{(h.G1 != h.R25).mean():.0%}"})
print(md(pd.DataFrame(rows), index=False))

print("\n## 12. k 0.5 入场摩擦（含开仓费）占中间价成本的比例，G1，按翅宽\n")
g = e[(e.centre == "G1") & (e.rule == "w") & e.valid].copy()
g["fric"] = (g["cost_k0.5"] - g.mid_pts * 100) / (g.mid_pts * 100)
g = g[g.mid_pts > 0]
print(md(g.pivot_table(index="w", columns="entry", values="fric", aggfunc="median").map(lambda v: f"{v:.0%}")))
