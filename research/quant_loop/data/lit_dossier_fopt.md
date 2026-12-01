# 文献证据档案（F-opt 分册）：指数期权持仓与成交流因子 → 标的日内收益

编写日期 2026-11-16。只查了文献、交易所 / 数据商材料，没有读或碰任何本地行情与期权数据，没有改仓库其他文件，没有做 git。服务对象：`PROTOCOL.md`「补充（2026-11-16）：F-opt 范围」——QQQ 期权的持仓与成交流因子，目标是 TQQQ 的四个固定窗口 W1 09:35→10:30、W2 12:00→14:00、W3 15:30→15:55、W4 09:35→15:55。

## 0. 怎么读这份档案

### 0.1 标注规则（沿用 `lit_dossier_levetf.md` §0）

- 「已读」= 本会话下载了原文 PDF、用 pypdf 抽成文本后核对数字；注明读的是 WP 还是发表版，以及读了哪部分。
- 「网页已读」= 打开了该网页并核对。
- 「只看摘要」= 只打开了 EconPapers / 机构库的摘要页（摘要原文已核对，正文数字没有）。
- 「二手」= 只看到别的论文或报道的转述；「检索摘录」= 只看到搜索引擎返回的片段。**这两类一律按未核实对待。**
- 「没找到」= 找过，没有。「我算」= 本档案作者的算术或推断，不是文献结论。
- 原文抽取文本在 `/private/tmp/claude-501/-Users-dafrix-Developer-ibkr/8151563b-a526-436d-a0c5-9d607097b096/scratchpad/fopt/txt/`（临时目录，重启会丢；要复核须重新下载，链接见 §4）。
- **打不开的**：SSRN（沿用前两份档案的记录，没有再试）、ideas.repec.org（本会话 curl 握手失败，WebFetch 断连；改用 econpapers.repec.org 的同一条目）、nber.org 的 PDF、core.ac.uk（403）、ScienceDirect / OUP / INFORMS 正文（付费）。
- **已有档案覆盖、这里只引用不重写的**：
  - 「前收 → 15:30 收益预测末 30 分钟」的价格证据、杠杆 ETF 再平衡、首半小时预测末半小时、噪声带突破：`lit_dossier_levetf.md` M1、M2、M3、M7、M8。本档案只补 Baltussen 等的 **gamma 交互项**（§2 F1），那一部分 M3 没有写。
  - 0DTE 期权自身的收益、VRP、零售盈亏、到期日结构变迁、Vilkov 的勘误：`lit_dossier_0dte.md`。本档案只用其中 Adams 等 2026 的**标的波动 / 动量**部分，并重新读了原文。

### 0.2 先读这五句

1. **绝大多数文献预测的是波动率或收益自相关的符号，不是方向。** 「负 gamma」在文献里的意思是「当日已经发生的涨跌更容易延续 / 波幅更大」，要变成方向信号必须再乘一个价格信号（当日已走的方向）。F-opt 判据 (4) 要求「胜过只用价格的同类信号」，对应的正是这个交互项；文献里真正报告了交互项的只有 Baltussen 等 Table 8、Barbon 等 2021、Adams 等 Table 6–7 三处。
2. **直接在 QQQ / 纳指 100 上做的同行评审检验：几乎没有。** 只找到两处沾边：Barbon–Buraschi 把 Nasdaq 100 指数放进四指数面板（朴素口径，被解释变量是 |日收益|，没有单独的纳指系数）；Hibbert–Daigler–Dupoyet 2008 报告 Nasdaq 100 的 IV 变化与收益同期负相关。其余全部是 S&P 500（指数、期货、SPX 期权）或个股横截面。
3. **做市商持仓的来源分三种，结论随来源而变**：(i) 朴素假设（call 全由做市商持有多头、put 全由做市商持有空头）——Baltussen、SqueezeMetrics、Barbon–Buraschi 的指数部分、用户手册；(ii) 交易所 open-close 数据直接观测——NPPW、Barbon–Buraschi 的个股部分、Barbon 等 2021、Adams 等、Cboe；(iii) 从逐笔成交签号推断——手册的 EHG 与订单流、Princeton 学位论文。**(i) 与 (ii) 的符号不一致**：按 (ii)，2018–2024 年 SPX 做市商净 gamma 在 88 % 的 10 分钟区间为正，月均值始终为正，0DTE 与非 0DTE 两部分的月均值各自也几乎都为正（Adams 等第 3 节，引其网络附录 Fig. IA2–IA4；附录图本身没看）；0DTE 那一部分的原因是客户净卖近平值跨式（§3.6–3.7），非 0DTE 那一部分原文没有归因到单一来源。按 (i)，put 一律记成做市商空 gamma，净值经常为负（Baltussen 样本里 2930 天为负）。所以朴素口径的「负 gamma 日」不等于实测的做市商负 gamma，这个错位不限于 0DTE。
4. **可交易性的硬约束**：Adams 等原话——"this result does not translate into a feasible trading strategy since the market makers' net gamma is not observable to other investors"。本研究只有 OI 与逐笔成交，能算的是 (i) 和 (iii)，算不出 (ii)。
5. **本研究账本里的相关否定**（评估人打先验时要逐条扣档）：SPX 上「零 gamma 之上 / 之下、GEX 墙、OI 墙、成交量墙、整数关：无样本外增量；摸墙后反弹不成立」（LEDGER「已否定的机制」第一条）；P-0007 前收 0DTE OI 最高档作钉住代理，训练期不如镜像点；P-0008 VIX9D/VIX 与午后走幅无关；P-0032 末 30 分钟顺势在 TQQQ / SOXL 训练期（2023-07 → 2025-11）毛收益为负（k 0 −7.4 bp），反着做毛 +7.4 bp；P-0058 午前动量在测试年成立但阈值增量未被确认（定案 FAIL，未证明）。

### 0.3 符号约定与单位对照（文献 vs 手册）

手册口径取自 `moebius-manual-knowledge.md`（用户裁定因子定义以手册为准）。「朴素」= 上面第 3 句的 (i)。

| 量 | 手册 | 文献 | 差别与后果 |
|---|---|---|---|
| GEX 符号 | call +、put −（做市商多 call、空 put） | Baltussen 等式 (13)–(15)：call +100、put −100，四条假设与 SqueezeMetrics 白皮书逐字相同（已读）；Barbon–Buraschi 指数代理 Γ$Call − Γ$Put（已读） | **一致**（都是朴素口径）。但 Adams 等用实测持仓得到做市商净 gamma 绝大多数时间为正（0DTE 与非 0DTE 都是），Cboe 的 0DTE 实测净额接近零；朴素口径的负值日与实测对不上 |
| GEX 单位 | Γ·OI·100·S²·1 %（每 1 % 变动的美元对冲额） | Baltussen：Γ·OI·100·P ÷ S&P 500 总市值；SqueezeMetrics：Γ·OI·100（每 1 点的股数）；Barbon–Buraschi：对冲者 gamma × S ÷ 21 日平均成交量（1 % 变动引出的对冲量占日均成交的比例）；Barbon 等 2021：相对平均美元成交额；Adams 等：1 % 变动须卖出的股数占流通股的百分比（弹性） | 学术口径**全部按流动性或市值归一化**；手册是美元绝对值。F-opt 协议要求用自身滚动分位，等价于做了时间上的归一化，但没有除以成交量——Barbon–Buraschi 的效应是 gamma × 非流动性的交互，这一点手册口径丢了 |
| GEX 的时点 | 盘中每几秒重算；「快照 > 2 分钟就等」 | Baltussen、Barbon–Buraschi、NPPW 都用 **前一日收盘**（t−1）的持仓；Adams 等用 10 分钟 open-close 快照 | 前一日口径正好是本研究 `oi/`、`greeks_eod/` 能给的；盘中口径只有 (iii) 推断 |
| 成交量口径 GEX | 把 OI 换成当日成交量；「波动率触发位 = 成交量口径 call 墙」 | 没有任何文献用成交量代替 OI 当做市商持仓。Cboe 2023（已读）明确反对：某行权价 10 万张成交里客户买卖各半时，做市商净 gamma 为零；实测 2023-08-15 某一档净额只占毛成交的 3 % | **手册独有，文献方向相反**（毛成交量不代表净敞口） |
| 翻转位 / 零 gamma | 现价之上按区间逻辑、之下按趋势逻辑 | 学术上只有 Barbon–Buraschi Fig.5 画过「gamma 随标的价位的曲线，2018-11-15 在 2762.5 处变号」（已读），没有人把翻转位当价位信号检验过；Baltussen 的 NGE 符号等价于「现价在翻转位哪一侧」 | 作为**状态**（符号）与 F1 / F3 一致；作为**价位**（支撑 / 阻力）没有证据 |
| 墙 / 多头 gamma 位 | call 墙 = 上方最大 +gamma，put 墙 = 下方最大 −gamma；多头 gamma 位吸附，空头 gamma 位加速 | NPP 2005（二手）：对冲者**净买入**期权的股票在到期日向行权价聚集，**净卖出**的反聚集；Golez–Jackwerth（已读）：SPX 期权到期前标的被**推离**行权价（anti-cross-pinning） | 手册「多头 Γ 吸、空头 Γ 推」与 NPP 的机制同向；但文献证据**只在到期日**，且指数上做市商通常净空期权，理论预期是反钉住 |
| DEX | Δ·OI·100·S，call −、put +；净 > +1M 做市商买入对冲（支撑） | 没有文献用 OI 口径的 delta **存量**做信号。Adams 等的 Net Δ 是**新增仓位**引出的对冲（式 (6)），是流量不是存量 | 手册符号有两种读法，**未决**（我算）：(A) 「call −、put +」是乘在带符号 delta 上的系数（put delta 本身为负），则两条腿都为负，等于朴素假设（做市商多 call、空 put，期权 delta 两腿皆正）下做市商**对冲头寸**的 delta，与 GEX 的假设自洽；(B) 是各腿贡献的最终符号，则 call 腿与 GEX 的假设对不上。须对着手册原文确认。无论哪种，文献都没有检验过存量口径 |
| 成交流签号 | 报价规则：≥ ask 买、≤ bid 卖；两腿组合按净价对净中间价 | Princeton 学位论文用 delta 调整的 Lee–Ready；Chordia 等、Cao 等、Pan–Poteshman 用交易所 open-close 的客户买卖分类（不用推断） | 学术上稳的结果都来自交易所分类数据；逐笔推断的只有一篇本科学位论文 |

## 1. 总览表

「预测对象」写清是方向、自相关符号还是波动。「方向」写文献报告的符号。「直接证据」= 有没有 QQQ / 纳指 100 上的检验。「与手册」= 一致 / 手册未表态 / 无证据（手册有说法、文献没有检验）/ **相反**。R 的粗估见 §3.4。

| 编号 | 因子（一句话定义） | 预测对象与窗口 | 方向 | 原文效应 | 发表后 / 样本外复现 | QQQ / 纳指直接证据 | 与手册 |
|---|---|---|---|---|---|---|---|
| F1 | 前一日朴素净 GEX 的符号 | 末 30 分钟对「前收 → 15:30」的回归斜率（自相关符号）→ W3 | 负 GEX 才有尾盘顺势；正 GEX 没有 | β 6.63（t 4.78，R² 3.58 %）对 0.82（t 1.03）；交互项 −123（t −3.42） | 样本到 2020-05；之后没找到。本账本 P-0032 训练期毛收益为负 | 无（S&P 500 期货） | 一致 |
| F2 | 前一日净 GEX 的大小（按流动性归一化） | 当日 |收益| / 波幅 → 不对应任何方向窗口 | GEX 越高波动越小 | 指数 1σ → |日收益| 低 > 20 bp；个股 5–25 bp；NPPW 36.8 bp（均值 310） | 有：三组数据方向一致（NPPW、Barbon–Buraschi、Adams） | **部分**：纳指 100 在 Barbon–Buraschi 四指数面板内，无单独系数 | 一致 |
| F3 | 前一日净 GEX → 日内收益自相关 | 5 / 10 / 20 / 30 / 60 分钟收益的自相关系数 → W2、W4 的「延续 / 反转」 | 负 GEX 正自相关 | 1σ → 自相关低 1.5–2 个百分点 | Adams 用不同数据得到同向结果（F4） | 无（个股面板） | 一致 |
| F4 | 盘中实测做市商净 gamma（10 分钟 open-close） | 其后 10 分钟 – 2 小时的动量收益、订单流反转、已实现波动 → W2 | 净 gamma 高 → 反转；低 → 小幅顺势 | 最低四分位顺势约 +0.7 bp（1–2 小时）；最高四分位 −1…−2 bp；差 −1…−3 bp | WP，未发表；与 F3 独立数据同向 | 无（SPX / E-mini） | 一致，但**不可公开观测** |
| F5 | 做市商 gamma 失衡 × 杠杆 ETF 再平衡同向 | 成分股 15:30–16:00 收益 → W3 | 同向买 → 涨，同向卖 → 跌 | 联合 1σ → ±2.87 bp；尾盘均值 0.24 bp | 见 `lit_dossier_levetf.md` M1（后续研究称经济上不显著） | 无（成分股） | 手册未表态 |
| F6 | 现价相对 gamma 翻转位（价位） | 支撑 / 阻力、区间 / 趋势切换 | — | 无数字 | 没找到任何检验；本账本 SPX 上已否定 | 无 | **无证据** |
| F7 | 到期日近平值大 OI 行权价 | 到期日收盘价向行权价聚集 → 到期日的 W3 | 对冲者净多期权 → 聚集；净空 → 反聚集 | S&P 期货：每个到期日至少 1.15 亿美元名义（1998 年后 2.4 亿），末 30 分钟占 0.59 亿 | 有：周度期权（Zhang 等 2015）；模型（Avellaneda 等） | 无 | 一致（机制），但只限到期日 |
| F8 | call 墙 / put 墙 / 最大 gamma 行权价（非到期日） | 支撑、阻力、磁吸 | — | 无数字 | **没找到任何学术检验**；本账本 SPX 上已否定 | 无 | **无证据** |
| F9 | 最大痛点 | 到期周向痛点漂移 | 向痛点 | 个股周频多空约 0.4 %/周（检索摘录，未核实） | 没找到；指数上没有 | 无 | 无证据（指数）；手册自己限定「只在到期当日 / 前一日」 |
| F10 | 当日有 0DTE 到期 / 0DTE 净 gamma | 10 分钟已实现波动、动量 | 有 0DTE → 波动更**低**、动量更弱 | 波动低 61 bp（年化，约均值的 7 %）；0DTE 净 gamma 1σ → 下一个 10 分钟低约 23 bp | 相反证据：Brogaard 等（检索摘录）称 0DTE 成交量 1σ → 日波动高近 14 % | 无 | 手册未表态；与「0DTE 放大波动」的常见实务说法**相反** |
| F11 | 0DTE（或 7 天内）成交占比 | 当日波动 | 有争议 | 见 F10；Cboe：做市商 0DTE 净 gamma 只占 S&P 期货日成交的 0.04–0.17 %（2023）、至多 0.2 %（2025） | 两个方向都有 | 无 | 手册未表态 |
| F12 | 0DTE 带方向的净 delta 流（逐笔签号） | ES 期货其后 1–120 分钟收益（方向）→ W1、W2 | 顺流 | 1σ 净 delta 流 → 1 分钟约 0.48 个 ES 点，2 小时内不回吐；较长期限的近零 | 无（本科学位论文，2024 上半年，6 个月） | 无 | 一致（Δ 流 = 方向） |
| F13 | 开盘后头 10 分钟的期权订单不平衡 | 指数与指数期货当日余下时间的收益（方向）→ W1、W4 | 顺不平衡 | 摘要称择时策略扣成本后显著获利；无数字 | 没找到；韩国市场（市场与样本期未在摘要中核实） | 无 | 一致 |
| F14 | 指数 put 净买入（周频，ISE 客户分类） | 下一周 S&P 500 收益 | put 买得多 → 收益**高** | 无数字（只读摘要） | 没找到 | 无 | 与手册「put 单可能是对冲」一致；与「put 流 = 看空」的朴素读法相反 |
| F15 | 聚合的个股 call 订单不平衡（ACIB） | 下一周 / 月市场超额收益 | call 买得多 → 收益**低** | 1σ → 下周 −0.329 %（t −2.37）、下月 −1.358 %（t −2.81） | 样本外 R² 0.756 %；刚被 JFQA 接受，无复现 | 无（全市场） | **相反**（手册把主动买 call 读作看多；周 / 月频上是反向情绪指标） |
| F16 | 个股带方向期权成交（开仓买方 put/call 比；期权引致的股票订单不平衡） | 个股次日 / 次周收益（横截面） | 低 put/call 比跑赢 | 次日 > 40 bp、次周 > 1 %（Pan–Poteshman） | 有（Hu 2014；Ge–Lin–Pearson 2016） | 无；且指数期权上原作者称没有知情交易证据（检索摘录） | 不适用于指数 |
| F17 | 期权净买压 | IV 水平与偏度（不是标的方向） | 买压推高 IV | 无数字（只读摘要） | 有（Gârleanu 等 2009） | 无 | 一致（手册也只拿它判断贵贱） |
| F18 | Charm：对冲 delta 的时间衰减 | 到期日末 30 分钟的钉住 / 反钉住；到期周收益 | 取决于对冲者净多还是净空 | Golez：末 30 分钟 0.59 亿美元名义；Stivers–Sun：到期周收益偏高（无数字） | 有（到期日）；非到期日没有 | 无 | 机制一致；手册把 charm 当**每天**尾盘漂移用，文献只支持到期日，SqueezeMetrics 自己说 charm「小到没有实用价值」 |
| F19 | Vanna：IV 变动引出的 delta 对冲 | 标的流动性 / 方向 | IV 降 + 正 vanna → 做市商买 | 无数字 | **只有实务说法**（SqueezeMetrics 白皮书，无样本外检验） | 无 | 无证据 |
| F20 | IV 的日内变化 | 标的日内收益 | 同期负相关；领先关系没有证据 | 无数字（只读摘要） | Muravyev 等 2013：期权报价不含股价的增量信息 | **有**（Nasdaq 100，同期关系，不可交易） | 手册未表态 |
| F21 | 波动率价差 / 偏度（OTM put IV − ATM call IV） | 次日、次周指数收益 | 价差大 → 收益低 | 无数字（只读摘要） | 没找到指数上的复现；个股横截面有 Xing 等 2010（10.9 %/年） | 无 | 手册未表态（只说陡 put 翼 = 防御） |
| F22 | VIX 期限结构 | 下一**季度** S&P 500 收益 | — | 调整 R² 5.2 %（季度） | 本账本 P-0008：VIX9D/VIX 与午后走幅无关 | 无 | 手册只把它列为动能模型的一项输入 |
| F23 | DEX（OI 口径 delta 存量） | 支撑 / 压力 | — | 无数字 | **只有实务说法** | 无 | 无证据；手册符号有两种读法，未决（§0.3） |
| F24 | put / call 量比 | 其后 10 / 20 / 30 日 S&P 期货收益 | 反向指标 | 无数字（只读摘要） | 样本 1989–1999，之后没找到 | 无 | 手册未表态 |
| F25 | 期权做市商库存 / 期权订单不平衡 | **期权跨式**的日内收益（不是标的）：开盘与收盘半小时延续、盘中反转 | — | 开盘半小时多空 73 bp / 天，收盘半小时 37 bp | WP，无复现 | 无（个股期权） | 不适用于标的 |

## 2. 逐条详述

### 因子族 1：做市商净 gamma

**F1. 前一日朴素净 GEX 的符号 → 尾盘动量有没有。**

- (a) **机制**：空 gamma 的对冲者要顺着价格方向交易，集中在收盘前；多 gamma 的反过来，抵消别人的顺势流。付钱的是空 gamma 的对冲者（成交在不利价格）。没被套掉：效应只有几个 bp，原文自己说扣成本后未必可做（`lit_dossier_levetf.md` M3 (d)）。
- (b) **原始文献**：Baltussen, Da, Lammers & Martens，"Hedging demand and market intraday momentum"，*JFE* 142(1):377–403，2021（发表版，已读，本会话重新下载）。gamma 部分只做了 **S&P 500 期货**，样本 1996-01 → 2020-05，其中 2930 天 NGE 为负、3158 天为正。
  - Table 7：r_LH 对 r_ROD 回归，系数 ×100。NGE_{t−1} ≥ 0：β 0.82（t 1.03），R² 0.05 %。NGE_{t−1} < 0：β 6.63（t 4.78），R² 3.58 %。
  - Table 8：全样本 β 5.08（t 4.72）；加入 I(NGE ≤ 0) × r_ROD 后主项 1.41（t 1.72）、交互项 5.05（t 3.04）；连续交互 NGE × r_ROD −123.04（t −3.42）；差分设定 ΔNGE × r_ROD −119.79（t −4.06），用来排除共同时间趋势。
  - 原文：未报告的检验显示，换成「隔夜 + 首半小时」或「首半小时到末半小时之间」的收益作信号、或只用 put 算 NGE，结论相同。
- (c) **复现与衰减**：这部分没有发表后的独立复现。脚注 7：1996–2017 用 OptionMetrics，2018 → 2020-05 用 SqueezeMetrics 的数，作者称两者 2002–2017 几乎一致。Adams 等（F4）用实测持仓在 2018–2024 得到同向结果，但频率与变量都不同。**反面**：本账本 P-0032（TQQQ + SOXL，2023-07 → 2025-11）无条件尾盘顺势毛收益 −7.4 bp，反着做 +7.4 bp；那段没有按 GEX 分组。
- (d) **可操作定义**：NGE = Σ call Γ·OI·100·P − Σ put Γ·OI·100·P，全部到期日全部行权价，除以 S&P 500 总市值；用 **t−1** 的值（表头写 NGE_{t−1}）。脚注 8 自己申报：只含挂牌期权，假设做市商空全部 put、多全部 call，没有 OTC 与真实终端持仓。与手册差别：手册乘 S²·1 %、不归一化、盘中刷新；符号相同。
- (e) **预测对象**：自相关的符号（r_LH 对 r_ROD 的斜率），**不是方向**。交互项是相对「只用价格的尾盘动量」的增量，正对应 F-opt 判据 (4)。窗口 = W3。
- (f) https://www3.nd.edu/~zda/intramom.pdf

**F2. 净 GEX 的大小 → 当日波幅。**

- (a) 同 F1；这里只说波动。
- (b) **原始文献**
  - Ni, Pearson, Poteshman & White，"Does Option Trading Have a Pervasive Impact on Underlying Stock Prices?"，*RFS* 34(4):1952–1986，2021（只看摘要）。读到全文的是 **2006-07-31 的早期稿**（Pearson–Poteshman–White，标注 Preliminary，已读）：CBOE 个股期权 1990–2001，用交易所 open-close 数据直接算做市商净 gamma。日均 |收益| 310 bp；做市商净 gamma 1σ 的冲击 ↔ |收益| 变动 36.8 bp（−0.000543 × 6.6772）；低净 gamma 组比高组平均 |收益| 高 100 bp。**发表版的数字没核对。**
  - Barbon & Buraschi，"Gamma Fragility"，HSG SoF WP 2020/05，2021-03-18 稿（已读）。个股部分：Nasdaq 系三家交易所（ISE、GEMX、PHLX）的 open-close，2010-01 → 2020-05（三家合计占美股期权美元成交的 10–20 %），2700 只个股；对冲者库存 = 经纪商 / 做市商库存 − 客户库存。Γ^IB = 对冲者 gamma × S ÷ 21 日平均成交量。
    - 个股：Γ^IB 1σ ↔ |日收益| 低 5–25 bp（样本均值 180 bp）。
    - **四个指数**（S&P 500、道指、**Nasdaq 100**、Russell 2000）：交易所数据不含指数期权，改用朴素代理 Γ^IB_1 = [Γ$Call − Γ$Put] / ADV × 100。系数 −5.5 … −14.8，t −3.3 … −4.4；1σ ↔ |日收益| 低「more than 20 basis points (about 20% of a standard deviation)」。四指数合在一个面板里，没有纳指单独的系数。
    - 非流动性交互项 −8.88：非流动性股票 Γ^IB 低 1σ → 波动高近 9 bp。高低价差（日内跳跃代理）：Γ^IB 低 1σ → 价差高约 16 bp。
  - SqueezeMetrics，"Gamma Exposure (GEX)"白皮书，2017-12（已读，**非学术**）：GEX 最高四分位之后 SPX 1 日标准差 0.55 %，次高四分位 0.85 %。样本期、检验方法未给。
- (c) **复现**：三组不同数据、不同年代方向一致；Adams 等用到期日的外生变动做了因果识别（F10）。模拟研究：Buis, Pieterse-Bloem, Verschoor & Zwinkels，"Gamma positioning and market quality"，*JEDC* 164，2024（只看摘要）——是**零智能模拟模型**，不是实证：正 gamma 降低波动、压力情形下维持流动性，负 gamma 相反；对冲者越多价格发现越差，与符号无关。
- (d) 见 §0.3。NPPW 与 Barbon–Buraschi 个股部分用实测持仓；指数部分与 SqueezeMetrics 用朴素口径。
- (e) **只预测波动，不预测方向。** 对 F-opt 的用处是当条件变量（哪种日子做顺势、哪种日子不做），本身不构成 W1–W4 的方向因子。
- (f) NPPW 2006 稿：https://ou.edu/dam/price/Finance/CFS/paper/pdf/pearsonPoteshmanWhite.pdf ；RFS 摘要：https://econpapers.repec.org/RePEc:oup:rfinst:v:34:y:2021:i:4:p:1952-1986. ；Gamma Fragility：http://www.abarbon.com/assets/Barbon_Buraschi_2021_Gamma_Fragility.pdf ；SqueezeMetrics：https://squeezemetrics.com/monitor/download/pdf/white_paper.pdf ；Buis 等摘要：https://econpapers.repec.org/RePEc:eee:dyncon:v:164:y:2024:i:c:s0165188924000721

**F3. 净 GEX → 日内收益自相关的符号。**

- (a) 同 F1，把「尾盘」推广到全天各频率。
- (b) Barbon & Buraschi（同上，已读）假设 H03：「Equity serial autocorrelation is positive (negative) when dealers are short (long) gamma」。对每个股票日算 h 分钟不重叠收益的自相关 ρ^h（h = 5、10、20、30、60），回归在 Γ^IB_{t−1} 上。各频率系数都为负且显著，5 分钟与 60 分钟最大；Γ^IB 高 1σ ↔ 自相关低 1.5–2 个百分点（Table VI，表本身在文末，没逐格核对）。背景数字：5 分钟自相关 |ρ| > 0.2 的股票日占 22 %。
- (c) 独立证据：Adams 等（F4）。没有发表后复现；这篇本身仍是 WP。
- (d) 个股、实测持仓、前一日。指数上没有做自相关检验。
- (e) 自相关符号。映射到 W2：「负 gamma 日上午方向在午间延续」是这条的直接推论，但文献没有检验过「上午 → 午间」这一对时段；P-0058 的价格版在本研究测试年成立而阈值未确认。
- (f) 同 F2。

**F4. 盘中实测做市商净 gamma → 其后 1–2 小时的动量、订单流、波动。**

- (a) 做市商多 gamma 时逆着价格交易，相当于提供流动性；付钱 / 收钱的关系见 `lit_dossier_0dte.md` M5（客户净卖 0DTE 跨式）。
- (b) Adams, Dim, Eraker, Fontaine, Ornthanalai & Vilkov，"Do S&P 500 Options Increase Market Volatility? Evidence from 0DTEs"，2026-07-15 稿（已读，本会话重新下载；合并了 Dim–Eraker–Vilkov 与 Adams–Fontaine–Ornthanalai 两份稿子）。Cboe Open-Close Volume Summary（10 分钟快照，C1 交易所 SPX 期权）+ CME E-mini 逐笔，2018-01 → 2024-12。
  - §4.4、Table 7：动量收益 = R_{t,t+n} − R_{t−n−1,t−1}，按做市商 Net Γ 四分位。最低四分位各期限均为正，1–2 小时约 +0.7 bp；第三四分位起转负；最高四分位约 −1 … −2 bp，1、2 小时显著；首末四分位之差 −1 … −3 bp（30 分钟 – 2 小时），显著。
  - §4.3、Table 6：10 分钟收益 −14 bp（1σ）之后，下一个 10 分钟买单超过卖单约占成交量的 0.8 %；净 gamma 从 0 升到 55 bp 时升到近 1.2 %（+40 %）。反应持续约 30 分钟显著，一小时内衰减到零。
  - §4.2：0DTE 净 gamma 高 1 个日内标准差 → 下一个 10 分钟已实现波动低约 22–23 bp（年化），约一小时后不显著。
  - 做市商净 gamma 在 88 % 的 10 分钟区间为正；月均值始终为正。0DTE 的贡献 2022 年前 0.23 %、之后 0.54 %；非 0DTE 0.64 % → 0.87 %。
- (c) WP，无复现。作者自己说这部分「not causal」，是预测关系。
- (d) Net Γ = 1 % 涨幅下做市商须卖出的股数占 S&P 500 流通股的百分比（式 (5)），实测持仓。**原文明确：不可公开观测，不构成可行策略。**
- (e) 预测的是小时级动量收益的符号与大小、订单流、波动。最接近 W2。量级：每笔 1–3 bp（标的）。
- (f) https://www.jean-sebastienfontaine.com/papers/0dte-options-volatility.pdf

**F5. 做市商 gamma 失衡 × 杠杆 ETF 再平衡同向 → 尾盘。**

- 已在 `lit_dossier_levetf.md` M1 详述，这里只补 gamma 一侧。Barbon, Beckmeyer, Buraschi & Moerke，HSG WP 2021/14（已读，本会话重新下载）：做市商库存用 Cboe C1、GEMX、ISE、NOBO、PHLX 五家的 open-close 数据逐日累计（式 (1)–(2)），gamma 失衡相对平均美元成交额；2012-01 → 2019-12，被解释变量是成分股 15:30–16:00 收益。
  - 联合样本里 Γ^HP 低 1σ → 尾盘收益增加无条件均值的 2.11 倍；杠杆 ETF 流量高 1σ → 4.03 倍；杠杆 ETF 的平均影响约为 gamma 的 4 倍。
  - 同向买入（BB）系数 41.41（t 5.18），同向卖出（SS）−44.044（t −3.747）；联合 1σ → ±2.87 bp；尾盘均值 0.24 bp。
  - 「more than 80% of the impact of market makers … is reversed at the next open」（M2 已引）。
- 预测对象是**方向**（带价格交互），窗口 W3。载体是成分股，不是指数或 ETF。
- https://www.alexandria.unisg.ch/server/api/core/bitstreams/5a99db31-0d37-4f86-9502-8cb0f3bff4fe/content

### 因子族 2：翻转位、墙、钉住

**F6. Gamma 翻转位作为价位。**

- (a) 手册的说法：翻转位之上按区间、之下按趋势，支撑打折。
- (b)–(c) **没有找到任何学术检验把翻转位当支撑 / 阻力或切换点来测。** 唯一的学术出处是 Barbon–Buraschi Fig.5 的示意（2018-11-15 标普 2730.27，聚合 Γ^IB 为负，涨到 2762.5 即 +2.3 % 处变号）。作为「符号」它等价于 F1 / F3；作为「价位」没有证据。检索到的全是数据商页面（SpotGamma、FlashAlpha 等），未采信。
- (d) 手册姊妹篇 05 自己写「Flip = 边界，不是支撑阻力」；用户裁定以主手册为准。
- (e) 本账本：SPX 上「零 gamma 之上 / 之下」无样本外增量。
- (f) 同 F2 的 Gamma Fragility 链接。

**F7. 到期日钉住。**

- (a) **机制**：对冲者净**多**期权时，随到期临近 delta 的时间衰减让他们在行权价上方卖、下方买，把价格推向行权价；净**空**时相反（Avellaneda–Lipkin 2003 的模型，经 NPPW 2006 稿 p.4–5 与 Golez–Jackwerth 转述）。另一条是自营交易者操纵。付钱的是到期日在行权价附近交易的其他人。
- (b) **原始文献**
  - Ni, Pearson & Poteshman，"Stock price clustering on option expiration dates"，*JFE* 78(1):49–87，2005。**没读到原文也没读到摘要**（EconPapers 条目无摘要），内容经 NPPW 2006 稿、Golez–Jackwerth、Avellaneda 等转述：可期权股票到期日收盘价向行权价聚集；对冲者净买入期权的聚集、净卖出的反聚集。**二手，效应大小未核实。**
  - Golez & Jackwerth，"Pinning in the S&P 500 futures"，*JFE* 106(3):566–585，2012（KOPS 存档的发表版排版，已读摘要、引言与量级段落）。1992-11 → 2009-11，S&P 500 **期货期权**的序列到期日。
    - 期货在序列期权到期日被拉向平值行权价（pinning）；而在 SPX **指数期权**到期前被推离经持有成本调整的平值行权价（anti-cross-pinning）。
    - 量级下界：每个到期日至少 1.15 亿美元名义；1998-10 → 2009-11 至少 2.4 亿；其中末 30 分钟分别占 0.59 亿与 1.05 亿。
    - 原文指出做市商在 SPX 期权上通常净空（引 Gârleanu 等），按 Avellaneda–Lipkin 应是**反**钉住；观察到的钉住靠「个人投资者转卖 / 提前行权价内期权」解释。
- (c) **复现**：Zhang, Chen & Cai，"Weekly Options on Stock Pinning"，*J. Business and Economic Studies* 21，2015（已读第 1 页摘要）：月度到期日钉住仍普遍；周度期权只在高成交量、行权价间距大的品种上显著。Avellaneda, Kasyan & Lipkin 2011（已读引言）给出模型。**0DTE 时代指数的逐日钉住：没找到检验。** 本账本 P-0007：SPX 结算价离最近 5 点行权价 0.5 点内的比例 22.4 %（均匀 20 %，约 1.5 个标准误）。
- (d) 文献的「钉住」是收盘价离最近行权价的距离分布，不是「最大 OI 行权价」；条件变量是对冲者净持仓的符号（实测）。
- (e) 预测到期日收盘价的**位置**，不是方向；换成方向 =「15:30 现价在该行权价上方则向下、下方则向上」，只在对冲者净多时成立。只限到期日。QQQ 现在每个交易日都有到期，「到期日」不再稀有，但每日到期下的证据没有。
- (f) Golez–Jackwerth：https://kops.uni-konstanz.de/server/api/core/bitstreams/b9492112-cab3-4217-a7d0-d2c4f5ba7825/content ；Avellaneda 等：https://math.nyu.edu/~avellane/PowerLaw.pdf ；Zhang 等：https://wpunj.edu/Weekly%20Options%20on%20Stock%20Pinning%20upto%20page%208.pdf ；NPP 2005 条目：https://econpapers.repec.org/RePEc:eee:jfinec:v:78:y:2005:i:1:p:49-87

**F8. 墙（call 墙、put 墙、最大 gamma / OI / 成交量行权价）在非到期日作支撑、阻力、磁吸。**

- **没有找到任何同行评审或工作论文在非到期日检验过。** 专门检索的结果全是数据商与交易教育页面（Schaeffer's、LuxAlgo、Nasdaq Options 101 等），其中唯一的学术引用还是 NPP 2005 的到期日结果。一份 Scribd 上的 Nifty 研究称最高 OI 行权价预测次日收盘（检索摘录，来源不明，不采信）。
- NPPW 2006 稿原话可作背景：「The only compelling evidence that stock prices are altered is limited to expiration dates」。
- 本账本：GEX 墙、OI 墙、成交量墙在 SPX 上无样本外增量，摸墙后反弹不成立，蝶中心放墙上胜率 34 %。
- 手册的「成交量口径墙」另有反面证据：见 §0.3 Cboe 2023。

**F9. 最大痛点。**

- 找到的唯一学术稿：Filippou, Garcia-Ares & Zapatero，"No Max Pain, No Max Gain"（SSRN，2022）。**没读到**；二手转述称个股 1996–2021，每月第二个周五按 max pain 排序持有一周，多空约 0.4 %/周，小盘与非流动性股票最强（检索摘录，未核实）。
- 指数、ETF 上：没找到。日内：没找到。手册自己限定只在到期当日或前一日有意义。

### 因子族 3：0DTE

**F10. 0DTE 到期日 / 0DTE 净 gamma → 波动更低、动量更弱。**

- (a) 做市商在到期日的多 gamma 主要来自**更早开的较长期限仓位**滚到到期日（「Stale」0DTE），不是当日新开的 0DTE；当日客户净卖近平值跨式（铁蝶 / 铁鹰的身体）再加一层。
- (b) Adams 等 2026（已读）。识别：2022-05 之前 SPXW 只在周一 / 三 / 五到期，周二 / 四偶尔因月末或假日顺延而有 0DTE。
  - 有 0DTE 到期的日子，10 分钟已实现波动低 61 bp（年化），约为均值的 7 %。
  - 到期日 0DTE 净 gamma 高 27.5 bp；第一小时累计系数 −2.0 → 27.5 × 2.0 = 55 bp，与 61 bp 相近（两种来源互相印证）。
  - 2SLS（Table 4 第 6 列）：系数 −4.04，即做市商净 gamma 高 1 bp ↔ 日内波动低约 4 bp（年化）；到期日做市商总净 gamma 高 15 bp。
- (c) **反面**
  - Brogaard, Han & Won（SSRN 4426358）：**没读到**。Bloomberg 转述称用过去十年 5 分钟数据，0DTE 成交量高 1σ ↔ S&P 500 日波动高近 14 %（检索摘录，未核实）。
  - Princeton 学位论文「0DTE Options and Intraday Volatility」（2026，只看摘要）：0DTE 交易与日内波动有关，但「the evidence does not support the canonical Gamma-induced hedging feedback channel as the primary mechanism」——gamma 对冲通道对日内方差预测没有增量，其他期权风险敞口更强。
  - 「Risky Intraday Order Flow and Option Liquidity」（H. Doshi 主页 2025-05-23 稿，已读摘要与引言，作者栏未显示）：期权流动性提供者管理库存「rely more on trade matching than on delta-hedging」——对「对冲流推动标的」这条通道整体是减分。
  - Cboe（F11）：做市商 0DTE 净敞口本来就很小。
- (d) 实测持仓。朴素 GEX 在这里符号会错（§0.2 第 3 句）。
- (e) 波动与动量强度，不是方向。
- (f) Adams 等同 F4；Princeton：https://theses-dissertations.princeton.edu/entities/publication/61115cd1-cb09-4a8b-9230-ff488fc2a386 ；Doshi 等：https://bauer.uh.edu/hdoshi/docs/DPS_May_2025.pdf

**F11. 0DTE 成交占比。**

- Cboe，Mandy Xu，"Much Ado About 0DTEs"，2023-09-07（网页与 PDF 已读，**交易所自己的材料**）：0DTE 占 SPX 期权成交 2016 年 5 % → 2022 年加周二 / 四后超过 40 % → 2023-08 约 50 %。2023-08-15 做市商 0DTE 净 gamma 全天 1.7–6.7 亿美元，占 S&P 期货日成交（约 4000 亿）的 0.04–0.17 %；某一档净额只占毛成交的 3 %；结论「no discernible market impact」。98 % 的 SPX 0DTE 成交是电子的，外部只能估计方向。
- Cboe，"0DTEs Decoded"，2025（网页已读，只有帖子摘要）：客户流「extremely balanced」，做市商净 gamma 对冲「at best, just 0.2% of the SPX daily liquidity」；只有 4 % 的 0DTE 成交是裸卖。Cboe 自己申报只看 SPX 0DTE，不含其他到期与 E-mini / SPY。
- 更早的份额数字见 `lit_dossier_0dte.md` §1.1。
- **含义**：成交占比作为方向因子没有任何文献支持；作为波动因子两个方向都有人报告。F-opt 协议已经要求用滚动分位处理它的强趋势。
- https://www.cboe.com/insights/posts/volatility-insights-evaluating-the-market-impact-of-spx-0-dte-options ；https://spotgamma.com/wp-content/uploads/2023/09/cboeqqq.pdf （同一篇的 PDF）；https://www.cboe.com/insights/posts/0-dt-es-decoded-positioning-trends-and-market-impact

**F12. 0DTE 带方向的净 delta 流 → 期货分钟级收益。**

- (a) 两条通道：信息（0DTE 买方先知道方向）与做市商近同步对冲。没被套掉的理由原文没有给。
- (b) William Pan，Princeton ORFE 本科学位论文，2026-04（只看摘要，**不是同行评审**）。SPX 逐笔 + Cboe 分钟报价，**2024-01 → 2024-06**（6 个月）；按 5 档到期期限算分钟级净带方向 delta，回归 ES 期货其后 1–120 分钟收益；签号用 delta 调整的 Lee–Ready 加 tick 规则。
  - 0DTE：1σ 净 delta 流 ↔ 1 分钟约 0.48 个 ES 点，2 小时内不回吐；几乎全部冲击在第一分钟到位。
  - 较长期限：近零。
  - 反向安慰剂：前瞻预测力大于反向因果的动量效应。
- (c) 无复现；样本只有半年、单边牛市。
- (d) 逐笔签号推断，口径最接近手册的「累计 Δ 流 / Δ 订单流」和本研究的 `trade_quote_w7`。本账本 P-0017 的教训适用：签号与参照必须来自独立报价。
- (e) **方向**，分钟级。「冲击第一分钟到位、之后不回吐」意味着在信号形成之后再进场（F-opt 的「下一根」成交）吃不到同步冲击，只剩「不回吐」这一半——即没有反转，但也没有文献证明还有延续。
- (f) https://theses-dissertations.princeton.edu/entities/publication/4a62bed4-0ad0-4c2d-87d4-72114ea4ff60

### 因子族 4：带方向的期权成交流

**F13. 开盘后头 10 分钟的期权订单不平衡 → 当日余下收益。**

- (a) **机制**：摘要给的是知情交易——机构在开盘后先用期权表达方向，指数与期货当日余下时间才消化；付钱的是当日余下时间站在对面的人。为什么没被套掉：摘要未给。
- (b) Kang, Kang & Lee，"Who and what drives informed options trading after the market opens?"，*Journal of Futures Markets* 42(3):338–364，2022（只看摘要）。市场是韩国 KOSPI 200 期权——这一点与样本期**摘要里没有写**，来自检索结果与同一作者组的其他论文，按未核实对待。摘要原文：「Although intraday momentum is insignificant, option order imbalances in the first 10 min of trading significantly predict the returns of stock index and index futures for the remainder of the day. Simple market timing strategies result in significant profits even after transaction costs are incurred.」不确定性高时更强；主要由机构而非日内交易者驱动。
- (c) 没找到复现，也没找到美国市场的对应研究。同一作者组更早的 Kang & Park 2008（*JFM* 11(1)，KOSPI 200 净买压）只查到书目。
- (d) 摘要区分了机构与日内交易者，说明数据带投资者类别（具体数据来源未核实）。美国公开数据只能用报价规则推断，且 SPXW 约 35 % 是多腿（本研究实测，见 memory）。
- (e) **方向**；窗口正好是 W1 入场前形成、覆盖 W1 与 W4。**这是整份档案里唯一直接对上「开盘期权流 → 当日标的方向」的同行评审证据，但在韩国。**
- (f) https://econpapers.repec.org/RePEc:wly:jfutmk:v:42:y:2022:i:3:p:338-364

**F14. 指数 put 净买入（周频）→ 下周指数收益为正。**

- (a) **机制**：作者在三种解释（情绪、做市商利用期权市场信息、零售的保护性策略）里取最后一种——零售在风险溢价高的时候买 put 保护，之后市场兑现较高的预期收益；是风险补偿而不是信息，所以谈不上被套掉。付钱的是买保护的一方。
- (b) Chordia, Kurov, Muravyev & Subrahmanyam，"Index Option Trading Activity and Market Returns"，*Management Science* 67(3):1758–1778，2021（只看摘要；EconPapers 该条目页标题栏显示成了另一篇的题目，摘要与卷期页码对得上）。ISE 的指数期权订单流。摘要原文：「Weekly index put order flow on the International Securities Exchange positively and robustly predicts weekly S&P 500 index returns. This result obtains mainly for net put buying and is stronger in high VIX periods and in periods following macroeconomic announcements.」三种解释里作者取「零售的期权保护策略」。
- 相邻：Chen, Joslin & Ni，*RFS* 32(1)，2019（只看摘要）：公众对深度价外指数 put 的净买入量反映中介约束，约束收紧 ↔ 期权更贵、风险溢价更高。期限是周到月。
- (e) 方向，**周频**，符号与「买 put = 看空」相反。日内版本：没找到。
- (f) https://econpapers.repec.org/RePEc:inm:ormnsc:v:67:y:2021:i:3:p:1758-1778 ；https://econpapers.repec.org/RePEc:oup:rfinst:v:32:y:2019:i:1:p:228-265.

**F15. 聚合的 call 订单不平衡 → 市场收益为负。**

- (a) **机制**：聚合之后个股信息相互抵消，剩下的是小单量交易者的情绪；情绪高时买 call 过多，其后市场收益偏低。付钱的是追涨的小单买方。为什么没被套掉：摘要只说在高情绪期最强，没有给套利限制的说明。
- (b) Cao, Li, Zhan & Zhou，"Betting Against the Crowd: Option Trading and Market Risk Premium"，JFQA 接受稿，2026-01（已读摘要与 Table 2 正文）。Cboe open-close，2005–2020，个股期权的 call 订单不平衡按市值加权聚合成 ACIB。
  - ACIB 高 1σ → 下周市场超额收益 −0.329 %（t −2.37），下月 −1.358 %（t −2.81）。
  - 样本外 R² 0.756 %。由小单量交易者驱动，高情绪期更强。
  - 个股层面同一变量是**正向**预测（知情交易）；聚合后变成反向情绪指标。
- (c) 刚接受，无复现。
- (e) 方向，周 / 月频。日内：原文说日频结果在网络附录（没读）。
- (f) https://jfqa.org/wp-content/uploads/2026/03/26295_Bet_Against_the_Crowd.pdf

**F16. 个股带方向期权成交（日频横截面）。**

- Pan & Poteshman，*RFS* 19(3):871–908，2006（只看摘要）：用**开仓买方**成交构造 put/call 比，低比值股票次日跑赢 > 40 bp、次周 > 1 %；预测力来自**非公开**信息（公开可见的成交量部分没有）。2003 年会议稿称指数期权市场没有知情交易的证据（检索摘录，未核实；NBER 的 PDF 本会话下载失败）。
- Hu，*JFE* 111(3):625–645，2014（只看摘要）：把股票订单不平衡拆成「期权成交引出的」与「与期权无关的」，前者在横截面上显著预测未来收益，后者只有短暂价格冲击。
- Ge, Lin & Pearson，*JFE* 120(3):601–622，2016（只看摘要）：开仓买 call 的预测力最强；合成空头并不比合成多头更有信息；主因是期权的内含杠杆。
- **适用性**：全部是个股、日到周、横截面、用交易所的开平仓分类。搬到指数 ETF 的时间序列没有依据；公开逐笔数据分不出开仓与平仓（手册订单流一章也这么写）。
- https://econpapers.repec.org/RePEc:oup:rfinst:v:19:y:2006:i:3:p:871-908 ；https://econpapers.repec.org/RePEc:eee:jfinec:v:111:y:2014:i:3:p:625-645 ；https://econpapers.repec.org/RePEc:eee:jfinec:v:120:y:2016:i:3:p:601-622

**F17. 净买压 → IV 与偏度。**

- Bollen & Whaley，*JF* 59(2):711–753，2004：**没读到**（EconPapers 页面返回空；经 Baltussen 等转述：机构买指数 put 作组合保险）。二手。
- Gârleanu, Pedersen & Poteshman，*RFS* 22(10):4259–4299，2009（只看摘要）：用实测的做市商与终端用户持仓，需求压力解释指数期权的整体偏贵与偏度。Baltussen 与 Golez–Jackwerth 引它作「终端用户净多指数期权、尤其价外 put」的依据。
- 预测对象是**期权价格**，不是标的方向。

### 因子族 5：Vanna 与 charm

**F18. Charm。**

- 学术证据只在**到期日**：F7 的机制本身就是 delta 对冲的时间衰减（Golez–Jackwerth 摘要原文：「market makers' rebalancing of delta hedges due to the time decay of those hedges」），末 30 分钟占每个到期日 1.15 亿美元名义里的 0.59 亿。
- 到期周：Stivers & Sun，*JBF* 37(11):4226–4240，2013（只看摘要）：S&P 100 成分股在到期周（第三个周五所在周）收益偏高，第四个周五所在周略差；作者提出的两条解释之一是做市商在到期周减少空股票对冲头寸。无数字。
- 相邻（期权而非标的）：Garcia-Ares & Muravyev，"Option returns: a tale of the expiration rollover day"，2025-06-20 稿（已读摘要）：每月第三个周五及其后的周一，备兑卖方滚仓，做市商吸收大额订单不平衡；期权收益在这两天很负。
- **非到期日的每日尾盘 charm 漂移：没找到学术证据。** SqueezeMetrics「The Implied Order Book」（已读，非学术）原话：「charm constitutes too small an effect to have practical utility」。
- 手册的用法（charm 符号 = 收盘前的自然漂移，与 Δ 压力同号则延续）在文献里没有对应检验。

**F19. Vanna。**

- **只有实务说法。** 专门检索的结果全是数据商与博客（SpotGamma、FlashAlpha、Substack 等），没有一篇给出样本外检验；一个数据商页面称高波动日 SPX vanna 对冲流 20–50 亿美元，无出处（检索摘录）。
- SqueezeMetrics「The Implied Order Book」（已读）：定义 VEX 为做市商 delta 对 IV 变动的敏感度，把 GEX + VEX 合成「GEX+」，称 16 年里从提供 20 亿美元流动性到吸走 5 亿美元。作者是卖这套数据的，无检验细节。
- 手册的「IV 降 + 正 vanna → 做市商买（托底）」没有学术证据，也没有反证。

### 因子族 6：IV、偏度、期限结构

**F20. IV 的日内变化与标的收益。**

- (a) **机制**：没有可交易的机制——文献给的是同期关系的行为解释（代表性、情感、外推偏差），没有人说清「IV 先动、标的后动」时谁付钱。
- Hibbert, Daigler & Dupoyet，"A behavioral explanation for the negative asymmetric return–volatility relation"，2008（已读摘要；所读页面只见 Elsevier 版权与 2008-01 上线日期，期刊名 *Journal of Banking & Finance* 来自记忆，未核实）：S&P 500 与 **Nasdaq 100** 指数收益和隐含波动率变化在日频与日内都有很强的**同期**负相关，极端收益时最强。没有报告领先滞后的可交易结果。
- Muravyev, Pearson & Broussard，*JFE* 107(2):259–283，2013（只看摘要）：39 只流动性好的美股及其期权，两个市场对股价有分歧时是期权报价去追股票；「no economically significant price discovery occurs in the option market」。
- 一篇 arXiv 预印本（2112.15108）称分钟级 VIX 经机器学习模型能预测 SPY（检索摘录，未读）。
- **结论**：IV 领先标的日内方向——没有站得住的证据；反面有一篇 JFE。

**F21. 波动率价差 / 偏度 → 次日指数收益。**

- (a) **机制**：摘要的说法是信息从期权市场流向股票市场（知情者先买 put），股票市场消化得慢；付钱的是次日在股票市场上接盘的一方。为什么没被套掉：摘要未给。
- Atilgan, Bali & Demirtas，"Implied Volatility Spreads and Expected Market Returns"，*JBES* 33(1):87–101，2015（只看摘要）：波动率价差与**日频、周频**的总体市场预期收益显著负相关；财报季、消息量大、情绪极端时更强；控制条件波动、VRP、宏观变量后仍在；称扣交易成本后策略跑赢持有 S&P 500。无数字。CXO 的转述说样本 1996–2008、价差 = OTM put IV − ATM call IV、对次日开盘到收盘收益（检索摘录）。
- Xing, Zhang & Zhao，*JFQA* 45(3)，2010（只看摘要）：个股横截面，最陡 smirk 的股票每年跑输 10.9 %，持续至少 6 个月。不是指数时间序列。
- 这是族 6 里唯一有指数、日频、方向性证据的一条；窗口最接近 W4（开盘到收盘）。发表后的复现：没找到。

**F22. VIX 期限结构。**

- (a) **机制**：风险溢价的状态变量（不同期限的条件方差合起来才能分辨状态），是风险补偿，期限是季度；对日内谈不上谁付钱。
- Johnson，"Equity Risk Premia and the VIX Term Structure"，2011-11 求职论文稿（已读摘要；发表版题为 "Risk Premia and the VIX Term Structure"，题目见 CXO 的检索摘录，期刊与年份 *JFQA* 2017 来自记忆，均未核实，发表版没读）：VIX 本身对未来 S&P 500 收益几乎没有预测力，期限结构预测**下一季度**收益，调整 R² 5.2 %。CXO 转述其发表版：斜率预测次日的是方差资产（方差互换、VIX 期货、跨式）的收益，不是指数本身（检索摘录）。
- 日内或次日的指数方向：没找到。本账本 P-0008：前收 VIX9D/VIX 与 SPX 午后走幅无关（Spearman −0.01）。
- 隔夜方差风险溢价：**本会话没有另做检索**，只指向 `lit_dossier_0dte.md` M2（Muravyev–Ni 2020，预测的是期权收益的昼夜符号，不是标的方向）。「隔夜 VRP → 次日标的方向」有没有文献，本档案没有回答。

### 因子族 7：DEX、put/call 比、最大痛点

**F23. DEX（OI 口径的 delta 存量）。**

- **没有找到任何学术研究。** delta 存量本身不引出对冲流（已经对冲过了）；引出流的是存量的**变化**——gamma（价格动）、charm（时间过）、vanna（IV 动）和新开仓。Adams 等的 Net Δ（式 (6)）量的是新开仓那一项，是流量。
- 手册的「净 DEX > +1M 做市商买入对冲」把存量读成了流量；阈值 ±1M 是界面约定。符号的两种读法见 §0.3（未决，不列入「方向相反」）。

**F24. put / call 量比。**

- (a) **机制**：情绪反向——极端恐惧时买入的人拿到补偿；付钱的是恐慌时买 put / 卖出的人。期限 10–30 日，是风险 / 情绪溢价，不是日内流。
- Simon & Wiggins，"S&P futures returns and contrary sentiment indicators"，*Journal of Futures Markets* 21(5):447–462，2001（只看摘要；EconPapers 条目首列作者显示为 Robert I. Webb，署名未核实）：VIX、put–call 比、TRIN 对其后 10 / 20 / 30 日 S&P 期货收益有预测力，都是**反向**指标；1989-01 → 1999-06，后半段样本外模拟有效。
- 之后的复现、日内版本：没找到。OI 口径的 put/call 比：没找到指数上的研究。

**F9 最大痛点**见族 2。

### 因子族 8：做市商库存 / 期权订单不平衡对开盘与午间

**F25. 期权做市商库存 → 期权自身的日内收益。**

- Da, Filippou, Goyenko, Zhang, Zhou & Zhou，"Intraday Option Return Predictability"，2026-10-02 稿（已读摘要与 §1–3 的数字；合并了 Da–Goyenko–Zhang 与 Beckmeyer–Filippou–Zhou–Zhou 两份稿子）。个股期权 delta 中性跨式的半小时收益。
  - 今日某半小时的跨式收益正向预测明日同一半小时：09:35–10:00 多空 73 bp / 天（t 21.96），15:30–16:00 37 bp（t 13.96）；10:00 之后迅速衰减（23、7、3 bp）。
  - 日内几乎每个半小时都反转，−3 … −9 bp / 半小时，末半小时最大（−8.9 bp，t −4.6）。
  - 上午的延续 = 对隔夜波动消息反应迟缓；下午的延续与盘中反转 = 终端需求对做市商的暂时价格压力，能在做市商库存与订单不平衡里看到。
- **预测的是期权（波动）收益，不是标的方向**；作者强调跨式 delta 中性，结果不是从股票继承的。

**W1（开盘一小时）与 W2（午间）上，期权做市商库存或订单不平衡预测美国指数 / ETF 方向的文献：没有找到。** 最接近的三条：F13（韩国，头 10 分钟 → 当日余下）、F12（学位论文，分钟级）、F4（实测净 gamma → 1–2 小时动量强度，不可公开观测）。

## 3. 反面证据、已知失效与「只有实务说法」清单

### 3.1 反面证据

1. **期权市场不领先标的**：Muravyev–Pearson–Broussard 2013——期权报价不含股价的增量信息。Pan–Poteshman——公开可见的期权成交没有预测力，有预测力的是非公开的开仓买方分类。
2. **对冲通道可能不是主因**：Princeton 学位论文（gamma 对冲反馈对日内方差预测无增量）；Doshi 等（期权做市商更多靠成交配对而非 delta 对冲管库存）；Cboe（0DTE 净敞口占期货日成交 0.04–0.2 %）。
3. **0DTE 的方向相反的两组结果**：Adams 等（降低波动，因果识别）对 Brogaard 等（提高波动，未核实）。
4. **聚合流是反向指标**：F14（put 买入 → 涨）、F15（call 买入 → 跌）、F24（put/call 比高 → 涨），都在周到月的期限；与「顺主动流方向」的日内读法符号相反。日内上顺流的证据只有 F12（半年、学位论文）与 F13（韩国）。
5. **杠杆 ETF / gamma 的尾盘效应「统计显著、经济上不显著」**：`lit_dossier_levetf.md` M1 (c)（Ivanov–Lenkey < 0.9 bp；Lenkey 2024 综述）。Barbon 等：做市商冲击的 80 % 以上次日开盘回吐。
6. **指数上理论预期是反钉住**：Golez–Jackwerth——做市商在 SPX 期权上净空，SPX 期权到期前观察到的是把期货推离行权价。
7. **本账本**：见 §0.2 第 5 句。尤其 P-0032：2023-07 → 2025-11 TQQQ / SOXL 无条件尾盘顺势毛收益为负，与 Baltussen 的全样本结果（1996–2020，正）方向相反；按 Adams 的读法（2022 后做市商净 gamma 更高 → 动量更弱乃至反转）两者可以相容，但这是事后解释（我算）。

### 3.2 已知失效与衰减

- Baltussen 的 gamma 结果止于 2020-05，每日到期（2022-05）之后没有人重做。
- 朴素 GEX 的符号假设在 0DTE 占比过半后与实测不符（Adams、Cboe）。SqueezeMetrics 自己在第二份白皮书里改用「DDOI」推断做市商方向，等于承认第一份的固定假设不够。
- Vilkov 的 0DTE 条件化规则扣成本后全部为负（`lit_dossier_0dte.md` §1.3 的勘误）。
- NPPW 发表版与 2006 稿相隔 15 年，稿中数字（36.8 bp）没有对着发表版核过。
- Barbon 等 2021 版与 2022 版结论不同（`lit_dossier_levetf.md` §0）。

### 3.3 只有实务说法（没有任何学术检验）的清单

- 翻转位作为价位（F6）；墙在非到期日作支撑 / 阻力 / 磁吸（F8）；成交量口径 GEX 与「波动率触发位」；GEX Pain；多个到期日同一行权价 = 多日真墙；「墙先动、价后动」。
- Vanna 流（F19）；非到期日的每日 charm 漂移（F18 的后半）；「charm 与 Δ 压力同号则延续」。
- DEX 存量及其 ±1M 阈值（F23）；Δ 压力、流向确认（diff）转负先于反转；GEX 最大变动跨窗口一致 = 有人建仓。
- EHG（按参与者类别加权的有效对冲 gamma）及其 h 权重；「密度 ≠ 压力」「假墙」；燃料—地板四象限。学术上最接近的做法是用交易所 open-close 的参与者分类直接量（NPPW、Barbon、Adams），不靠单量 / 期限 / 价内外去猜。
- 最大痛点用于指数或日内（F9）；0–2 DTE 大单当日变成新墙；神秘 Gamma；AREA 收盘预测。
- 数据商的回测（FlashAlpha 称用前收净 gamma 过滤后 QQQ 0DTE 宽跨 Sharpe 从 0.35 升到 1.38，2022-01 → 2026-10；检索摘录，作者卖数据，不采信）。JPM / BofA「0DTE 之后日内反转更多」的说法只见于 SpotGamma 的转述（检索摘录）。

### 3.4 对 F-opt 四个窗口的映射与成本比（我的判断，不是文献结论）

成本参照（本研究实测，不是文献）：P-0032 训练期 TQQQ + SOXL 尾盘 k 0 与 k 0.5 之差约 5 bp 来回（协议佣金口径）。下面的 R = 3 ×（文献里标的层面的毛效应）÷ 5 bp，都是粗估。

| 窗口 | 有文献支持的因子 | 文献毛效应（标的） | R 粗估 | 说明 |
|---|---|---|---|---|
| W3 尾盘 | F1（负 GEX 日顺当日方向）；F5；到期日的 F7 / F18 | F1：β 6.63 %，当日已走 1 % 时约 6.6 bp；全样本无条件策略约 2.7 bp / 天（M3） | F1 约 2–4（只在负 GEX 日）；F5 < 2 | 文献最强的一格，但 P-0032 的无条件版本在 2023–2025 毛收益为负；须先看训练期里负 GEX 日是否与全体不同 |
| W2 午间 | F3 / F4（负 gamma → 上午方向延续；正 gamma → 反转） | F4：四分位之间 1–3 bp | 0.6–1.8 | F4 的变量不可观测，只能用朴素 GEX 或签号流近似；P-0058 的价格版已在测试年读过 |
| W1 开盘一小时 | F13（头 10 分钟期权不平衡，韩国）；F12（0DTE 净 delta 流） | F13 无数字；F12 0.48 点 / 1σ ≈ 0.9 bp（按 ES ≈ 5,200，我算，水平未核实） | 算不出 / < 1 | 09:35 入场时只有 5 分钟的流，比 F13 的 10 分钟还短；QQQ 的 0DTE 在 2020–2021 不是每天有 |
| W4 全天 | F21（波动率价差 → 次日开盘到收盘）；F13 | 无数字 | 算不出 | F21 用 D−1 收盘的曲面即可算，数据上最容易；只有一篇原始文献 |
| 无方向窗口 | F2、F10、F11（波动）；F14、F15、F24（周 / 月）；F16、F17、F25（个股或期权） | — | — | 只能作条件变量或不适用 |

按 PROTOCOL「补充（2026-11-08）」的档位表，E2 一栏我能提供的事实：**有原始文献且有独立数据同向印证的** = F1（弱：F4 同向但非复现）、F2、F3 / F4、F7；**只有原始文献** = F5、F12、F13、F14、F15、F21；**说不出谁付钱或没有文献** = F6、F8、F9（指数）、F19、F23。没有一条在「发表之后、同一品种、同一频率」被独立复现过；没有一条有 QQQ 上的直接证据。档位由评估人定。

## 4. 引用清单与核实状态

「已读」「网页已读」「只看摘要」的定义见 §0.1。未核实 = 二手或检索摘录。

| # | 文献 | 状态 | 链接 |
|---|---|---|---|
| 1 | Baltussen, Da, Lammers & Martens 2021，*JFE* 142(1) | 已读（发表版，§4.1、Table 7–8） | https://www3.nd.edu/~zda/intramom.pdf |
| 2 | Barbon & Buraschi，"Gamma Fragility"，2021-03-18 WP | 已读（正文；文末表格未逐格核对） | http://www.abarbon.com/assets/Barbon_Buraschi_2021_Gamma_Fragility.pdf |
| 3 | Barbon, Beckmeyer, Buraschi & Moerke，HSG WP 2021/14 | 已读（gamma 定义与 Table 7 正文） | https://www.alexandria.unisg.ch/server/api/core/bitstreams/5a99db31-0d37-4f86-9502-8cb0f3bff4fe/content |
| 4 | Adams, Dim, Eraker, Fontaine, Ornthanalai & Vilkov，2026-07-15 WP | 已读（§3.2–3.3、§3.6、§4） | https://www.jean-sebastienfontaine.com/papers/0dte-options-volatility.pdf |
| 5 | Pearson, Poteshman & White，2006-07-31 稿（NPPW 的早期版） | 已读（引言、主结果段） | https://ou.edu/dam/price/Finance/CFS/paper/pdf/pearsonPoteshmanWhite.pdf |
| 6 | Ni, Pearson, Poteshman & White 2021，*RFS* 34(4) | 只看摘要 | https://econpapers.repec.org/RePEc:oup:rfinst:v:34:y:2021:i:4:p:1952-1986. |
| 7 | SqueezeMetrics，"Gamma Exposure (GEX)"，2017-12 | 已读（非学术） | https://squeezemetrics.com/monitor/download/pdf/white_paper.pdf |
| 8 | SqueezeMetrics，"The Implied Order Book" | 已读（非学术） | https://squeezemetrics.com/download/The_Implied_Order_Book.pdf |
| 9 | Buis, Pieterse-Bloem, Verschoor & Zwinkels 2024，*JEDC* 164 | 只看摘要（模拟研究） | https://econpapers.repec.org/RePEc:eee:dyncon:v:164:y:2024:i:c:s0165188924000721 |
| 10 | Golez & Jackwerth 2012，*JFE* 106(3) | 已读（摘要、引言、量级段） | https://kops.uni-konstanz.de/server/api/core/bitstreams/b9492112-cab3-4217-a7d0-d2c4f5ba7825/content |
| 11 | Avellaneda, Kasyan & Lipkin 2011，"Mathematical Models for Stock Pinning" | 已读（引言） | https://math.nyu.edu/~avellane/PowerLaw.pdf |
| 12 | Zhang, Chen & Cai 2015，"Weekly Options on Stock Pinning" | 已读（第 1 页摘要） | https://wpunj.edu/Weekly%20Options%20on%20Stock%20Pinning%20upto%20page%208.pdf |
| 13 | Ni, Pearson & Poteshman 2005，*JFE* 78(1) | **未核实（二手**，经 #5、#10、#11 转述） | https://econpapers.repec.org/RePEc:eee:jfinec:v:78:y:2005:i:1:p:49-87 |
| 14 | Avellaneda & Lipkin 2003 | **未核实（二手**，经 #5、#10） | — |
| 15 | Filippou, Garcia-Ares & Zapatero 2022，"No Max Pain, No Max Gain" | **未核实（检索摘录）** | SSRN 4140487（未打开） |
| 16 | Brogaard, Han & Won，SSRN 4426358 | **未核实（检索摘录**，Bloomberg 转述） | https://doi.org/10.2139/ssrn.4426358 （未打开） |
| 17 | Princeton 学位论文，"0DTE Options and Intraday Volatility"，2026 | 只看摘要（作者未记录） | https://theses-dissertations.princeton.edu/entities/publication/61115cd1-cb09-4a8b-9230-ff488fc2a386 |
| 18 | William Pan，Princeton ORFE 学位论文，2026-04（SPX 净 delta 流 → ES） | 只看摘要 | https://theses-dissertations.princeton.edu/entities/publication/4a62bed4-0ad0-4c2d-87d4-72114ea4ff60 |
| 19 | "Risky Intraday Order Flow and Option Liquidity"，2025-05-23 稿（H. Doshi 主页） | 已读（摘要、引言；作者栏未显示） | https://bauer.uh.edu/hdoshi/docs/DPS_May_2025.pdf |
| 20 | Cboe，Mandy Xu，"Much Ado About 0DTEs"，2023-09-07 | 网页与 PDF 已读 | https://www.cboe.com/insights/posts/volatility-insights-evaluating-the-market-impact-of-spx-0-dte-options |
| 21 | Cboe，"0DTEs Decoded"，2025 | 网页已读（帖子摘要，未读全文报告） | https://www.cboe.com/insights/posts/0-dt-es-decoded-positioning-trends-and-market-impact |
| 22 | Kang, Kang & Lee 2022，*J. Futures Markets* 42(3) | 只看摘要（市场 = KOSPI 200 与样本期未在摘要中核实） | https://econpapers.repec.org/RePEc:wly:jfutmk:v:42:y:2022:i:3:p:338-364 |
| 23 | Kang & Park 2008，*J. Financial Markets* 11(1) | **未核实（只有书目）** | https://econpapers.repec.org/RePEc:eee:finmar:v:11:y:2008:i:1:p:36-56 |
| 24 | Chordia, Kurov, Muravyev & Subrahmanyam 2021，*Management Science* 67(3) | 只看摘要 | https://econpapers.repec.org/RePEc:inm:ormnsc:v:67:y:2021:i:3:p:1758-1778 |
| 25 | Chen, Joslin & Ni 2019，*RFS* 32(1) | 只看摘要 | https://econpapers.repec.org/RePEc:oup:rfinst:v:32:y:2019:i:1:p:228-265. |
| 26 | Cao, Li, Zhan & Zhou 2026，JFQA 接受稿 | 已读（摘要、Table 2 正文） | https://jfqa.org/wp-content/uploads/2026/03/26295_Bet_Against_the_Crowd.pdf |
| 27 | Pan & Poteshman 2006，*RFS* 19(3) | 只看摘要；指数期权那一句**未核实（检索摘录）** | https://econpapers.repec.org/RePEc:oup:rfinst:v:19:y:2006:i:3:p:871-908 |
| 28 | Hu 2014，*JFE* 111(3) | 只看摘要 | https://econpapers.repec.org/RePEc:eee:jfinec:v:111:y:2014:i:3:p:625-645 |
| 29 | Ge, Lin & Pearson 2016，*JFE* 120(3) | 只看摘要 | https://econpapers.repec.org/RePEc:eee:jfinec:v:120:y:2016:i:3:p:601-622 |
| 30 | Bollen & Whaley 2004，*JF* 59(2) | **未核实（二手**，经 #1） | https://econpapers.repec.org/RePEc:bla:jfinan:v:59:y:2004:i:2:p:711-753 （页面空） |
| 31 | Gârleanu, Pedersen & Poteshman 2009，*RFS* 22(10) | 只看摘要 | https://econpapers.repec.org/RePEc:oup:rfinst:v:22:y:2009:i:10:p:4259-4299 |
| 32 | Stivers & Sun 2013，*JBF* 37(11) | 只看摘要 | https://econpapers.repec.org/RePEc:eee:jbfina:v:37:y:2013:i:11:p:4226-4240 |
| 33 | Garcia-Ares & Muravyev，2025-06-20 稿 | 已读（摘要、引言） | https://fmai.memberclicks.net/assets/docs/Derivatives2025/GarciaAres.pdf |
| 34 | Hibbert, Daigler & Dupoyet 2008（期刊名未核实） | 已读（摘要） | https://faculty.fiu.edu/~dupoyetb/return_vola.pdf |
| 35 | Muravyev, Pearson & Broussard 2013，*JFE* 107(2) | 只看摘要 | https://econpapers.repec.org/RePEc:eee:jfinec:v:107:y:2013:i:2:p:259-283 |
| 36 | Atilgan, Bali & Demirtas 2015，*JBES* 33(1) | 只看摘要；样本期与价差定义**未核实（检索摘录**，CXO） | https://econpapers.repec.org/RePEc:taf:jnlbes:v:33:y:2015:i:1:p:87-101 |
| 37 | Xing, Zhang & Zhao 2010，*JFQA* 45(3) | 只看摘要 | https://econpapers.repec.org/RePEc:cup:jfinqa:v:45:y:2010:i:03:p:641-662_00 |
| 38 | Johnson 2011，求职论文稿（发表版未读，期刊与年份未核实） | 已读（摘要） | https://www.bauer.uh.edu/departments/finance/documents/seminars/Johnson_020712.pdf |
| 39 | Simon & Wiggins 2001，*J. Futures Markets* 21(5) | 只看摘要（署名未核实） | https://econpapers.repec.org/RePEc:wly:jfutmk:v:21:y:2001:i:5:p:447-462 |
| 40 | Da, Filippou, Goyenko, Zhang, Zhou & Zhou，2026-10-02 稿 | 已读（摘要、§1–3 数字） | https://www3.nd.edu/~zda/IntraOption.pdf |
| 41 | Barbon 等 2022 SFI 版（称杠杆 ETF 影响下降） | **未核实（检索摘录**，沿用 `lit_dossier_levetf.md`） | — |
| 42 | FlashAlpha 的 QQQ 净 gamma 过滤回测 | **未核实（检索摘录**，数据商，不采信） | — |
| 43 | JPM / BofA「0DTE 后日内反转更多」 | **未核实（检索摘录**，SpotGamma 转述） | — |
| 44 | arXiv 2112.15108（分钟级 VIX 预测 SPY） | **未核实（检索摘录）** | https://arxiv.org/pdf/2112.15108 （未读） |
| 45 | Scribd 上的 Nifty OI 研究 | **未核实（检索摘录**，不采信） | — |

合计 45 条：已读 / 网页已读 18 条（#1–5、#7、#8、#10–12、#19–21、#26、#33、#34、#38、#40），只看摘要 16 条（#6、#9、#17、#18、#22、#24、#25、#27–29、#31、#32、#35–37、#39），**未核实 11 条**（#13–16、#23、#30、#41–45）。另有两处「只看摘要」的条目里各带一句依赖检索摘录的话（#27 关于指数期权、#36 的样本期与价差定义），已在行内标明。任务书点名而没读到原文的：Ni–Pearson–Poteshman 2005、Brogaard–Han–Won、Bollen–Whaley 2004、Pan–Poteshman（只有摘要）、Hu（只有摘要）、Ge–Lin–Pearson（只有摘要）、Chordia 等（只有摘要）；Dim–Eraker–Vilkov 已并入 Adams 等，Beckmeyer–Branger–Gayda 见 `lit_dossier_0dte.md`。
