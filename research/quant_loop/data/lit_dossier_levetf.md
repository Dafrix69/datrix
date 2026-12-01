# 文献证据档案：美股杠杆 ETF 的日内与非常规时段可交易机制

编写日期 2026-11-10。只查了文献、发行人 / 媒体 / 博客材料，没有读或碰任何本地行情数据、账本或仓库里其他文件。

**范围**：2 倍 / 3 倍杠杆 ETF。指数类 TQQQ、SOXL、QLD；单股类 TSLL、NVDL、CONL、MSTU；加密类 BITX、BITU；反向 SOXS、SQQQ。时段：常规日内（09:30–16:00 ET）、盘前（04:00–09:30）、盘后（16:00–20:00）、夜盘（20:00–03:50）。

## 0. 怎么读这份档案

- **标注规则**沿用 `lit_dossier.md` §0、`lit_dossier_korea_open.md` §0：
  - 「已读」= 打开了原文 PDF 并由脚本抽成文本后核对数字；注明读的是 WP 还是发表版。
  - 「网页已读」= 打开了该网页（作者页、摘要页、博客、报道）并核对。
  - 「只看摘要」= 只打开了 RePEc / 出版社摘要页。
  - 「二手」= 只看到第三方转述（CXO、综述、报道）；「检索摘录」= 连转述页也没打开，只看到搜索引擎返回的片段，**一律按未核实对待**。
  - 「没找到」= 找过，没有。「我算」= 本档案作者的算术或推断，不是文献结论。
- **原文抽取**：PDF 文本在 `/private/tmp/claude-501/-Users-dafrix--claude-spares-spare-UfEnYy/8151563b-a526-436d-a0c5-9d607097b096/scratchpad/lev/txt/`（临时目录，重启会丢）。这样抽过的：Baltussen 等 2021、Tuzun 2013、Barbon 等 2021、Zarattini–Aziz–Barbon 2025、Zarattini–Aziz 2023、Boyarchenko–Larsen–Whelan 2022、Lucca–Moench WP、Knuteson 2022、Lenkey 2024、Heston–Korajczyk–Sadka（arXiv 版）、Dai–Kou–Soner–Yang 2022、Bogousslavsky–Muravyev 2020、Hasbrouck 2000 WP、Nair 2024。
- **打不开的**：SSRN 全部（403）、Alpha Architect（403）、IBKR Campus（403）、Benzinga（403）、revfin.org（403）、risk.net、Reading 仓库、mql5 博客与 PDF、Skidmore 的 Kurov PDF（404）、JOIM（要登录）。这些来源上的数字都标了二手或检索摘录。
- **已有档案覆盖、这里只引用不重写的**：
  - 韩国散户、夜盘场所与价差、Eaton–Shkilko–Werner、Berkman 等、Lou–Polk–Skouras、杠杆 ETF 盘外偏离的恒等式：`lit_dossier_korea_open.md`（下称「韩国档案」）。
  - 盘前盘后消息跳动后的延续 / 反转、盘后价差、Barclay–Hendershott、Christensen 等、Barber 等 2022：`lit_dossier_ext_hours_news.md`（下称「盘外消息档案」）。
  - 散户买短期期权亏损（Bryzgalova 等）：`lit_dossier.md` §L5。
- **brief 里要改的三处**：
  1. Barbon–Beckmeyer–Buraschi–Moerke 有两个版本，结论不同：2021 年 HSG WP（已读）说杠杆 ETF 的影响在 2012–2019 各子样本「保持不变」；2022 年 SFI 22-40 版的摘要（检索摘录）说杠杆 ETF 的影响「显著下降」。
  2. Zarattini–Aziz 的 ORB 论文主回测是 QQQ，TQQQ 只是为绕开券商杠杆上限的替代载体；VWAP 论文同理。
  3. Shum 等 2016 测的是尾盘**波动**，不是「大幅再平衡日的次日反转」。次日反转的原始证据在 Tuzun 2013 和 Barbon 等 2021。
- **最重要的一句**：**直接在杠杆 ETF 上、在盘前 / 盘后 / 夜盘检验过收益可预测性的同行评审论文，一篇也没找到**。直接用杠杆 ETF 做载体的只有 Zarattini 系列（作者自己的回测，非同行评审）和 QuantRocket 对 Chan 策略的复现（博客）。其余证据都在指数期货、SPY 或成分股上，搬到杠杆 ETF 要靠「日内复位 ⇒ 同一会话内收益 ≈ L × 标的」这条恒等式（韩国档案 §1.4）。

### 0.1 成本口径（算 R 用）

- 协议规定：正股单边 10 bp（来回 20 bp），另报 25 bp 敏感性。下面的 R 一律按**来回 20 bp** 算，毛效应先乘杠杆倍数 L 再比（我算）。
- 夜盘：韩国档案 §4.1 引 Eaton 等 Table 5/6，BOATS 常交易样本有效价差 28.1 bp（全幅），同股常规时段 16.3 bp；全样本 68.7 bp。夜盘来回成本按有效价差一个全幅计约 28 bp，是下界。
- 盘后 / 盘前：盘外消息档案 §1.3，液态大盘盘后半点差约 0.15–0.30 %。
- **TQQQ、SOXL、TSLL 等在各时段的实际报价价差：没找到任何文献数字。** 常规时段这几只的价差很可能远小于 10 bp（1 美分对几十美元的股价），所以按协议成本算的 R 对常规时段偏保守；盘外则相反。这一条要靠本地 BID_ASK 数据自己量，不能从文献取。
- 做空杠杆 ETF 的借券费：没找到系统数字。Quantpedia 2026 用了 TQQQ / SQQQ 的实际借券费序列但没给数值（只有图）；Kinlay 博客称部分配对年化 8–16 %（检索摘录）。

## 1. 总览表

方向一栏写的是「文献报告的可获利方向」。R = L × 文献毛效应 ÷ 来回 20 bp（夜盘用 28 bp），都是我算的粗估。「直接证据」指有没有人在杠杆 ETF 本身上测过。

| 编号 | 机制（一句话） | 方向 | 原文毛效应 | 发表后 / 样本外复现 | 杠杆 ETF 直接证据 | R 粗估 |
|---|---|---|---|---|---|---|
| M1 | 指数类杠杆 ETF 收盘再平衡推动成分股尾盘 30–60 分钟顺势 | 15:00/15:30 顺当日方向进，收盘出 | 指数动 1 % → 成分股尾盘 5.5–13 bp（Tuzun）；1σ 流量 → 2.87 bp（Barbon）；多空 4.4–4.7 bp / 天 | 有，结论是「统计显著、经济上不显著」，< 0.9 bp（Ivanov–Lenkey）；Barbon 2022 版称已下降 | 载体是成分股，不是 ETF 本身 | 0.1–0.7（×3 后） |
| M2 | 尾盘再平衡冲击在次日开盘回吐 | 收盘逆当日方向进，次日开盘出 | 杠杆 ETF 冲击的约 1/3 在次日开盘回吐（Barbon）；Tuzun 回吐系数与冲击同量级 | 有（Tuzun、Bai 等、Brøgger、Barbon 方向一致） | 无 | < 0.5 |
| M3 | 全市场日内动量：前收到 15:30 的收益预测末 30 分钟（gamma 对冲） | 15:30 顺当日方向，收盘出 | 股指期货组合 6.86 %/年，SR 1.73，约 2.7 bp / 天；未扣成本 | 本身是对 Gao 等的跨资产样本外扩展（到 2020-05）；之后没找到 | 只用杠杆 ETF 规模作解释变量 | 0.4（×3） |
| M4 | 单股杠杆 ETF 收盘再平衡冲击正股收盘价 | 尾盘顺正股当日方向 | 无数字 | 无学术研究；只有韩国监管层 2026 年对本土产品的处置（检索摘录） | 无 | 算不出 |
| M5 | 收盘集合竞价价格偏离，盘后半小时回吐一半、隔夜回吐完 | 盘后逆竞价偏离方向 | 平均绝对偏离 8.1 bp；1 % 的股票日 > 63 bp | 发表版 2023 *JFM*；独立复现没找到 | 无（个股） | 0.4 |
| M6 | VIX / 商品杠杆 ETP 的可预测再平衡流 | 抢跑 | VIX 期货 5.9 bp，约半点差的 40 %；抢跑策略扣成本后亏 | 有，方向一致、不可获利 | 是 VIX ETP，不是股票杠杆 ETF | < 1 |
| M7 | 首半小时（含隔夜）收益预测末半小时 | 15:30 顺首半小时方向 | SPY 毛 6.3 %/年，约 2.5 bp / 天；R² 约 1.6–2 % | 有：Baltussen（样本到 2020）、Li 等 16 国、CXO 2012–14 小样本；都说幅度太小 | 无 | 0.1（SPY）；0.4（×3） |
| M8 | 噪声带突破的日内趋势跟随（SPY） | 突破带后顺势，VWAP 追踪止损 | 净 19.6 %/年，SR 1.33；日均 12 bp（波动目标、最高 4 倍杠杆后） | 无独立正式复现；一个 TradingView 复现称 Sharpe 明显偏低（检索摘录） | 论文测 SPY；作者另文用 TQQQ | 取决于成本假设，见正文 |
| M9 | 5 分钟开盘区间突破（QQQ / TQQQ） | 09:35 顺第一根 5 分钟 K 线方向，收盘出 | QQQ 31 %/年、SR 1.12；TQQQ 总收益 1,485 %、alpha 47 %/年；假设零滑点 | 一个五指数 CFD 复现称「毛可复现、净为零」（检索摘录） | **有**（TQQQ） | 零滑点下才成立 |
| M10 | VWAP 上方做多、下方做空（QQQ / TQQQ） | 顺 VWAP | QQQ 671 %、SR 2.1；TQQQ 8,242 %（2018–2023-09） | 没找到 | **有**（TQQQ） | 同上，成本假设未公开 |
| M11 | 杠杆 ETF 当日涨跌超阈值后尾盘追随（Chan） | 14:00–14:45 顺势买杠杆 ETF，收盘出 | 0.60 %/笔毛（SSO/SDS，±2 %，2006–2011，多数利润来自 2008 年末） | QuantRocket：2 % 阈值到 2016 年中有效，之后走平；6 % 阈值 2017 年起走平 | **有**（SSO、SDS、DRN、14 只 3 倍） | 3（按原文）；发表后约 0 |
| M12 | 股指收益集中在隔夜，日内约为零 | 收盘买、开盘卖 | ES 2004–2020：隔夜 4.6 %/年，日内 4.2 %/年（并不悬殊） | 负面：NightShares 两只 ETF 2022-06 至 2023-07 跑输基准后清盘；CXO 称差距近 5–10 年走弱 | 无（NSPL 是 1×/1.5× 隔夜产品） | < 0.2 |
| M13 | 美东 02:00–03:00 的 ES 正漂移 | 02:00 买、03:00 卖 | 1.48 bp / 天，3.7 %/年，SR 1.1 | Bondarenko–Muravyev 独立发现同一现象；扣买卖价差后 SR −0.5 | 无 | 0.16（夜盘 ×3） |
| M14 | 前一日收盘卖压大 → 隔夜反弹（BtD） | 收盘卖压为负的日子，夜里做多 | 收盘失衡 −6.55 % → +1.15 bp；VIX 30 时 6.1 bp；扣成本 SR 1.1 | 没找到 | 无 | 0.1–0.7（夜盘 ×3） |
| M15 | 隔夜收益高的资产日内回吐（CO–OC 反转） | 开盘卖隔夜涨得多的 | 美股个股 1.68 %/天毛，换手 100 %/天；期货「弱得多」，无数字 | CXO：2011–2017 在 S&P 500 成分股里已消失，只剩小盘 | 无 | 算不出（ETF 无数字） |
| M16 | 盘前 / 盘后收益预测次日常规时段 | 有消息顺势；无消息逆势（弱） | 无数字（只有方向） | 见盘外消息档案 §2A（多数指向延续或有效） | 无 | 算不出 |
| M17 | 宏观数据公布前约 30 分钟的知情漂移 | 无法事前知道方向 | 公布前漂移占总调整约 40 % | — | 无 | 不可交易 |
| M18 | 开盘跳空回补 / 延续 | — | 无数字 | 没找到同行评审证据 | 无 | 算不出 |
| M19 | 盘后时段无条件价格变动部分回吐 | 逆盘后变动 | ETF：16:00–20:00 变动基本不回吐；个股约 −10 % | 见两份已有档案 | 无 | < 1 |
| M20 | 标的盘后财报时，单股杠杆 ETF 盘后偏离 L × 正股 | 套偏离 | 无数字 | 没找到任何研究 | 无 | 算不出 |
| M21 | 盘外杠杆 ETF 相对 L × 标的 的溢价 / 折价回归 | 套偏离 | 无数字 | 没找到任何研究 | 无 | 算不出 |
| M22 | 单股杠杆 ETF 每日跟踪缺口（涨日少涨、跌日多跌） | 做空 / 回避持有 | TSLL 约 4 bp / 天（约 10 %/年）；MSTU 涨日 −17 bp、跌日 −14 bp；2024-11-21 单日偏差约 7 个百分点 | Bessembinder 2025：多头单股基金月均跑输约 0.8 % | **有** | 取决于借券费，无数字 |
| M23 | 周末加密下跌预测周一股票下跌（不对称） | 周末跌 → 周一做空 | 无数字（只有显著性与方向） | 2025 年才发表，没有复现 | 无（纳指、罗素 2000、标普加密指数） | 算不出 |
| M24 | CME 比特币期货周末缺口回补 | 逆缺口 | 「77 %」「80 次里 79 次」等，全是非学术来源 | 没找到学术研究 | 无 | 算不出 |
| M25 | 美股休市时 BTC 的变动在加密杠杆 ETF 开盘 / 盘前定价不足或过度 | — | 无数字 | 没找到任何研究 | 无 | 算不出 |
| M26 | 半小时收益在整日滞后处延续（日内周期性） | 同一半小时做多昨日赢家 | 多空十分位 3.01 bp / 半小时；开盘半小时 > 11 bp | 没找到 2010 年后的复现 | 无（个股横截面） | 0.9（原文自己的口径） |
| M27 | FOMC 公告前 24 小时漂移 | 公告前一日 14:00 买，公告前卖 | 1994–2011：49 bp / 次，SR > 1.1 | **已消失**：2015 年后基本为零（Kurov–Wolfe–Gilbert 2021） | 无 | 原文 > 5（×3）；发表后约 0 |
| M28 | 周内效应：杠杆 ETF 周一滑点更大；日内动量周三最强 | 周一做空杠杆 ETF 对；周三加大日内动量 | 周一滑点比其余日高 23–33 %；日内动量周三 18 bp 对周一 9 bp | 没找到 | **有**（12 只杠杆 ETF 的滑点） | < 1 |
| M29 | 同时做空一对多 / 空杠杆 ETF 吃波动衰减 | 空 TQQQ + 空 SQQQ | 毛 4–7 %/年（2007–2011）；TQQQ/SQQQ 2015–2026 毛 3.92 %/年 | 有，且衰减：扣借券费 2.09 %/年；提前 10 分钟下单为负 | **有** | 约 2（TQQQ/SQQQ）；SOXL/SOXS 无数字 |
| M30 | 大涨大跌日之后的次日反转 | 逆前一日方向 | 无独立数字；见 M2、M14 | 见 M2、M14 | 无 | < 1 |
| M31 | 期货领先 ETF；龙头股领先行业杠杆 ETF | 用 NQ / NVDA 的变动抢 TQQQ / SOXL | 价格发现多数在 E-mini（1 秒级）；NVDA→SOXL 无数字 | 没找到分钟级证据 | 无 | 算不出 |
| M32 | 散户在杠杆 ETF 上追涨，是对手盘 | 逆散户流 | 散户占杠杆基金成交约 90 %（发行人白皮书）；买入随前期收益上升 | 两项独立研究方向一致 | **有**（成交构成）；收益后果无数字 | 算不出 |

## 2. 逐条详述

### 机制族 1：收盘前再平衡流

**M1. 指数类杠杆 ETF 收盘再平衡 → 成分股尾盘顺势。**

- (a) **机制**：日内复位的基金收盘时要把敞口调回 L 倍，调仓量 ∝ L(L−1) × 当日收益 × AUM，方向永远和当日收益相同，反向基金也一样（Cheng & Madhavan 2009）。付钱的是基金持有人（调仓成交在不利价格）。没被套掉的理由按 Lenkey 2024 的读法是：价格冲击只是流动性提供者的合理报酬，本来就不大。
- (b) **原始文献**
  - Cheng & Madhavan，"The Dynamics of Leveraged and Inverse Exchange-Traded Funds"，*JOIM* 7(4)，2009。JOIM 页面要登录，没看到摘要；内容经 Tuzun 2013 和 Lenkey 2024（均已读）转述。**二手**。
  - Tuzun，"Are Leveraged and Inverse ETFs the New Portfolio Insurers?"，FEDS 2013-48（已读，2013-07-16 稿）。样本按 Lenkey 综述 Table 为 2006-06 至 2011-12，58 只美股杠杆 ETF。
    - 摘要：大盘涨 1 % 引出相当于 10.4 亿美元股票的再平衡流。
    - 指数涨 1 % 时，尾盘（15:00–16:00）价格反应：大盘股 6.9 bp、中盘 5.5 bp、小盘 12.7 bp、科技股 6.3 bp、金融股 13 bp（p.15）。
  - Barbon, Beckmeyer, Buraschi & Moerke，"The Role of Leveraged ETFs and Option Market Imbalances on End-of-Day Price Dynamics"，HSG WP 2021/14，2021-09（已读）。样本 2012-01 至 2019-12，平均 72 只杠杆 ETF、24 个基准指数，被解释变量是成分股 15:30–16:00 收益。
    - 杠杆 ETF 流量与做市商 gamma 同向买入的日子，联合流量 1σ → 尾盘 +2.87 bp；同向卖出 −2.87 bp。尾盘平均收益只有 0.24 bp。
    - 按杠杆 ETF 流量排序的多空十分位（Table 8）：等权 11.82 %/年、SR 4.65、胜率 60.8 %；市值加权 5.78 %/年、SR 2.51。联合信号等权 11.00 %/年，脚注 17 给出 4.36 bp / 天。
    - 等权是市值加权的两倍，作者解读为小盘股受影响更大。
    - 文中没有扣交易成本。
  - Shum, Hejazi, Haryanto & Rodier，"Intraday Share Price Volatility and Leveraged ETF Rebalancing"，*Review of Finance* 20(6):2379–2409，2016。发表版只看到检索摘录的摘要；WP（2012-10）经 CXO 2012-11-19 转述（网页已读）。**二手**。
    - 样本 2006-06 至 2011-07，346 只 S&P 500 大盘股。估算的再平衡量平均解释约 1/3 的尾盘波动；15:30 前指数已涨跌 ≥ 3 % 的日子超过 50 %。
- (c) **发表后 / 样本外**（全部经 Lenkey 2024 综述转述，综述已读；原文未打开）
  - Ivanov & Lenkey，*JFM* 41:36–56，2018。样本 2006-06 至 2014-05，72 只。考虑申赎资金流后，再平衡对尾盘收益的贡献 < 1.8 %，即 < 0.9 bp；260 万个观测下统计显著但经济上不显著。
  - Bai, Bond & Hatch 2015：63 只房地产股，100 万美元再平衡量 → 12.9 bp；Lenkey 指其有联立偏误。
  - Lenkey 2024 的结论（摘要原文）："concerns raised by policymakers and others are not supported by the overall empirical evidence"；p.835："There is no documented evidence that predictable LETF rebalancing trades present an opportunity to earn significant abnormal returns."
  - Barbon 等的两个版本互相矛盾，见 §0。2021 版（已读）："it remained constant for leveraged ETF rebalancing"；2022 版摘要称显著下降（检索摘录，未核实）。
  - 英格兰银行 Bank Underground 2023-08-31（网页已读）：作者估算 2022-09-13 杠杆与反向 ETF 再平衡卖出略高于 200 亿美元，约占当日 S&P 500 成交股数的 3.8 %；野村同日估算 155 亿美元；2020-03-16 约 9.4 %。只是量级估算，不是价格冲击的检验。
- (d) **成本比**：Barbon 的 4.4–4.7 bp / 天是成分股多空十分位，每天换手两次，要付两边四次半点差；作者没有扣成本。Shum 等的策略在最大再平衡日也没有显著跑赢只看日内收益的同类策略（Lenkey p.835）。
- (e) **载体**：证据都在成分股上。若改成直接买卖 TQQQ / SOXL，尾盘毛效应是 L × 指数层面的效应，而指数层面的效应就是 M3。
- (f) Tuzun：https://www.federalreserve.gov/pubs/feds/2013/201348/201348pap.pdf ；Barbon 2021：https://www.alexandria.unisg.ch/server/api/core/bitstreams/5a99db31-0d37-4f86-9502-8cb0f3bff4fe/content ；Lenkey 2024：https://www.aimspress.com/article/doi/10.3934/QFE.2024031 ；CXO：https://www.cxoadvisory.com/volatility-effects/front-running-leveraged-etfs-at-the-end-of-the-day ；Bank Underground：https://bankunderground.co.uk/2023/08/31/leveraged-and-inverse-etfs-the-exotic-side-of-exchange-traded-funds/

**M2. 尾盘再平衡冲击在次日开盘回吐。**

- (a) 冲击若是无信息的价格压力，流动性提供者隔夜把价格带回去；付钱的仍是杠杆 ETF 持有人，收钱的是在收盘接货的一方。
- (b) Tuzun 2013 §C.2（已读）：次日（收盘 → 次日 15:00）收益对前一日杠杆 ETF 流量的系数全为负，−0.35（小盘）到 −4.24（科技），与当日冲击系数「similar in magnitude」；2010–2011 子样本同号。Barbon 等 2021（已读）："more than 80% of the impact of market makers and a third of the impact of leveraged ETFs is reversed at the next open"。
- (c) Brøgger 2021（*JBF* 133，经 Lenkey 转述）：VIX 杠杆 ETP 的冲击在次日开盘前就完全回吐。Bogousslavsky–Muravyev（M5）对收盘竞价的结论同向。
- (d) 可回吐的量 = 冲击的 1/3 到全部，而冲击本身 ≤ 几个 bp（M1），所以每笔毛效应在 1–5 bp 量级；隔夜持仓还要承担整夜的方向风险。
- (e) 无杠杆 ETF 直接证据。
- (f) 同 M1。

**M3. 全市场日内动量：前收到 15:30 的收益预测末 30 分钟。**

- (a) 做空 gamma 的一方（期权做市商、杠杆 ETF）要顺着价格方向对冲，集中在收盘前；付钱的是这些对冲者。
- (b) Baltussen, Da, Lammers & Martens，"Hedging demand and market intraday momentum"，*JFE* 142(1):377–403，2021（发表版，已读）。60 多个期货，1974-12 至 2020-05。
  - Table 6 Panel A，股指期货等权组合，末 30 分钟按 r_ROD 符号做多 / 做空：6.86 %/年，波动 3.96 %，SR 1.73，胜率 0.55。按首半小时信号（Gao 等的做法）：4.21 %/年，SR 1.07。
  - 资产类别层面 SR 0.87–1.73。次日起反转（Table 11、Fig.5），外汇不显著。
  - 杠杆 ETF 在这里只是解释变量：杠杆 ETF 市场份额越大的市场，日内动量 t 值越高（§4.2、Table 9、Fig.4）。
- (c) 这篇本身就是 Gao 等 2018 的跨资产扩展。2020 年之后的独立复现：没找到。Zarattini–Aziz–Barbon 2025（M8）在 SPY 上到 2024 年初仍有效，但作者之一与 Barbon 等同源，且规则不同。
- (d) 原文 p.386："we do not consider transaction costs … the strategy as presented might not be exploitable to many investors after accounting for transaction costs"；只说 S&P 500 期货在一个最小价位的成本下净 SR 为正，没给数。
- (e) 没在杠杆 ETF 上测。**我算**：6.86 % ÷ 252 ≈ 2.7 bp / 天；用 3 倍 ETF 约 8 bp，来回 20 bp 下 R ≈ 0.4。若 TQQQ 常规时段实际来回成本在 2–4 bp（未核实，见 §0.1），R ≈ 2–4。
- (f) https://www3.nd.edu/~zda/intramom.pdf

**M4. 单股杠杆 ETF 的收盘再平衡冲击正股收盘价。**

- (a) 机制同 M1，但流量全打在一只股票上。TSLL 的韩国持仓约占四成（韩国档案 §2.2）。
- (b)–(c) **没找到任何学术研究量过 TSLL、NVDL、MSTU 等对正股尾盘的冲击。** 相邻材料：
  - Barbon 等 2021 的引言用了 TSLA 2012-12-13 一天的例子（指数类杠杆 ETF，不是单股产品）。
  - 韩国金融监管层 2026 年称管理人多在 15:20–15:30 调仓、会放大涨跌，八家管理人同意分散调仓时点（检索摘录，未核实；说的是韩国本土三星电子、SK 海力士产品）。
  - Direxion / Vanda / The Compound 白皮书（Reuters via The Star 2026-02-24，网页已读）：单股杠杆 ETF 2025 年占全美交易所成交的 8 %，共 355 只。发行人自己参与撰写。
- (d)–(e) 无数字。这是本档案里「规模最大、证据最空」的一条：流量可以按 AUM 和当日收益事前算出来，但价格冲击没人量过。
- (f) https://www.thestar.com.my/tech/tech-news/2026/02/24/us-retail-investors-fuel-surge-in-leveraged-etf-trading-study-shows

**M5. 收盘集合竞价偏离在盘后与隔夜回吐。**

- (a) 指数基金和 ETF 把成交挤到收盘竞价，竞价价偏离收盘前报价中点；交易所垄断竞价、流动性提供不足。
- (b) Bogousslavsky & Muravyev，"Who Trades at the Close?"，WP 2020-12-03（已读）；发表于 *JFM* 66，2023（检索摘录）。
  - 竞价占 2018 年日成交量 7.5 %（2010 年 3.1 %）。
  - 平均绝对偏离 8.1 bp；1 % 的股票日 > 0.63 %。
  - 大盘股隔夜完全回吐，扣半点差后仍完全回吐；有足够盘后流动性的股票，1/3 到 1/2 的回吐发生在收盘后半小时内。
- (c) 独立复现没找到。
- (d) 8.1 bp 对盘后半点差 15–30 bp（盘外消息档案 §1.3），R < 1；只有偏离 > 63 bp 的 1 % 尾部够付成本。
- (e) 个股证据。杠杆 ETF 自己的收盘竞价偏离没人量过。
- (f) https://www.aeaweb.org/conference/2021/preliminary/paper/H9T4hef7

**M6. VIX / 商品杠杆 ETP 的可预测再平衡流（旁证）。**

- Brøgger，"The market impact of predictable flows: Evidence from leveraged VIX products"，*JBF* 133，2021。经 Lenkey 2024 转述：再平衡把 VIX 期货价格推动 5.9 bp，约为半点差的 40 %；15:30 进、16:15 出的抢跑策略不计成本年化 402 %，按半点差计成本为 −59 %；流量越大越可预测，冲击系数越小。
- Todorov，"When passive funds affect prices: evidence from volatility and commodity ETFs"，*Review of Finance* 28(3):831–863，2024。**检索摘录**：杠杆再平衡对 ETF 相关的价格成分影响最大；早期版本称逆再平衡交易 SR > 2。未核实。
- 含义：可预测的流不等于可获利的流。

### 机制族 2：日内动量

**M7. 首半小时收益预测末半小时。**

- (a) Gao 等给的解释是不频繁再平衡和晚到的知情交易；Baltussen 等改成 gamma 对冲。谁付钱没有定论。
- (b) Gao, Han, Li & Zhou，"Market intraday momentum"，*JFE* 129(2):394–414，2018。**只看摘要**（EconPapers）：SPY 1993–2013，首半小时（从前收起算）预测末半小时；波动大、成交大、衰退和宏观数据日更强；另外 10 只最活跃的 ETF 也成立。
  - 数字来自 CXO 2014-06-11 对 2014-05 WP 的转述（**二手**；WP 样本 SPY 1999-01 至 2012-12）：样本内 R² 约 0.02，样本外最高 0.018；末半小时择时毛 6.3 %/年，对照一直持有末半小时 −0.5 %/年；QQQ 方向相同但更弱。
- (c)
  - Baltussen 等 2021（已读）：确认 r_ONFH 有效，但 r_ROD 更强（SR 1.07 对 1.73）。
  - Li, Sakkas & Urquhart，*JFM* 57，2022：16 个发达市场都成立。**检索摘录**。
  - CXO 自己用 2012-08 至 2014-05 的 SPY（441 天）：相关 0.12、R² 0.014；极端首半小时之后的末半小时平均收益「太小，扣掉交易摩擦后多数投资者无法利用」。
  - 专门检验 2013 年以后 SPY 是否衰减的研究：没找到。
- (d) Gao 等不扣成本。2.5 bp / 天（我算）对 SPY 来回成本，R 很低。
- (e) 没有杠杆 ETF 证据。QQQ 更弱这一点对 TQQQ 不利。
- (f) https://econpapers.repec.org/RePEc:eee:jfinec:v:129:y:2018:i:2:p:394-414 ；https://cxoadvisory.com/calendar-effects/first-and-last-half-hours-of-trading-linked

**M8. 噪声带突破的日内趋势跟随（SPY）。**

- (b) Zarattini, Aziz & Barbon，"Beat the Market: An Effective Intraday Momentum Strategy for S&P500 ETF (SPY)"，SFI WP 24-97，2024-05-10 初版、2025-02-03 版（已读）。非同行评审；两位作者经营交易培训与自营业务。
  - 样本 2007-05 至 2024 年初。价格在整点 / 半点突破按过去日内波动算出的噪声带则顺势进场，收盘平仓。
  - 基础版：6.2 %/年、SR 0.61，最差单日 −10.33 %。加 VWAP 追踪止损：9.7 %/年。再加波动目标仓位（杠杆上限 4 倍）：总收益 1,985 %、19.6 %/年、波动 14.3 %、SR 1.33。
  - Table 6：2,620 个交易日，日均 12 bp（t 5.34），胜率 43 %。
  - 成本：佣金 0.0035 美元 / 股，滑点 0.001 美元 / 股。**我算**：SPY 按 450 美元计，单边约 0.1 bp。
  - VIX 越高越好（VIX > 40 时 SR 约 3.5）；用 5 日 RSI 代理 gamma，RSI 越高策略越差（β −3.25，p 0.001）。
- (c) 没找到正式的独立复现。一份 TradingView 开源复现称收益接近但 Sharpe 明显偏低（**检索摘录**，未核实）。这篇获 Quantpedia Awards 2025 第四名，那是评奖，不是评审。
- (d) 滑点假设是全篇的关键。每股 0.001 美元约等于 SPY 最小价位的 1/10。按协议单边 10 bp，日均 12 bp（已含最高 4 倍杠杆）不够付一次来回。
- (e) 主回测是 SPY。杠杆 ETF 只在同一作者的 M9、M10 里出现。
- (f) https://alexandria.unisg.ch/server/api/core/bitstreams/a99aba00-f967-49b3-aceb-f544dc386e0b/content ；https://concretumgroup.com/beat-the-market-an-effective-intraday-momentum-strategy-for-sp500-etf-spy/

**M9. 5 分钟开盘区间突破（QQQ / TQQQ）。**

- (b) Zarattini & Aziz，"Can Day Trading Really Be Profitable?"，SSRN 4416622，2023-04-10（已读，wealth-lab 上的副本）。非同行评审。
  - 2016-01-01 至 2023-02-17。第一根 5 分钟 K 线收阳做多、收阴做空，止损在该 K 线另一端，目标 10R，否则收盘平仓；每笔风险 1 % 本金，杠杆上限 4 倍。
  - QQQ：25,000 美元 → 192,806 美元，总收益 675 %（同期持有 QQQ 169 %）；年化 31 %、SR 1.12、alpha 33 %/年（p 0.0025）、beta 不显著；1,795 笔，51 % 多 49 % 空。
  - TQQQ：总收益 1,485 %（摘要写 1,484 %），alpha 47 %/年（p 0.0013），SR 1.18。
  - 成本：佣金 0.0005 美元 / 股，**「We assumed no slippage in fills」**。
- (c) 一篇 mql5 博客在五个指数 CFD 上复现，标题是「gross reproduced, net zero」（**检索摘录**，页面打不开，未核实）。作者后续论文（Zarattini–Barbon–Aziz 2024，7,000 多只「stocks in play」）没打开。Zarattini 等 2025 的 Table 6 说明里提到 ORB 在周一更好。
- (d) **我算**：31 %/年 ÷ 约 252 笔 ≈ 12 bp 账户权益 / 笔，名义敞口最高 4 倍，所以占名义约 3 bp 起。零滑点加 0.0005 美元佣金下才成立；按协议来回 20 bp，R < 1。
- (e) **直接用 TQQQ**，但只是作者自己的回测。
- (f) https://concretumgroup.com/can-day-trading-really-be-profitable/ ；https://wealth-lab.com/api/discussion/download/pdf/6590-ORB-Strategy-pdf

**M10. VWAP 趋势（QQQ / TQQQ）。**

- (b) Zarattini & Aziz，"Volume Weighted Average Price (VWAP) The Holy Grail for Day Trading Systems"，2023-11（**网页已读**，Concretum 摘要页；PDF 没读）。2018-01-02 至 2023-09-28，价格在 VWAP 上方做多、下方做空。QQQ：25,000 → 192,656 美元（671 %），SR 2.1，最大回撤 9.4 %。TQQQ：8,242 %，「average annual return of roughly 116%」。页面只说「net of commissions」，没给费率和滑点。
- (c) 没找到复现。(d) 成本假设未公开。(e) 直接用 TQQQ。
- (f) https://concretumgroup.com/volume-weighted-average-price-vwap-the-holy-grail-for-day-trading-systems/

**M11. 杠杆 ETF 当日涨跌超阈值后的尾盘追随。**

- (a) 同 M1：当天涨跌越大，收盘要调的仓越多。
- (b) Shum 等 2012 WP（经 CXO，二手）：14:45 时市场涨 ≥ 2 % 买 SSO、跌 ≥ 2 % 买 SDS，收盘卖。128 笔，平均毛 0.60 %/笔，34 % 亏损；多数累计收益来自 2008 年末约两个半月；盈亏平衡摩擦约 0.6 %。Chan 2013《Algorithmic Trading》第 7 章用 DRN，样本内 2011–2012（经 QuantRocket 转述）。
- (c) QuantRocket 博客（网页已读，日期未注明，数据到 2017 年之后）：DRN 在 Chan 的样本内有效，之后几年扣成本后不赚钱；14 只杠杆 ETF、2 % 阈值「profitable through mid-2016 but declines thereafter」；6 % 阈值 2008–2016 年化 31 %、SR 1.95，「flattens out beginning in 2017」。
- (d) 0.60 %/笔毛对来回 20 bp，R ≈ 3，但那是 2006–2011、且利润集中在 2008 年；发表后的样本里约为 0。
- (e) **直接证据，且是本档案里唯一一条有发表后样本外结果的杠杆 ETF 日内策略——结果是衰减到零。**
- (f) https://www.quantrocket.com/blog/leveraged-etf-intraday-momentum/

### 机制族 3：隔夜对日内

**M12. 股指收益集中在隔夜。**

- (b) 个股横截面证据见韩国档案 §1.1（Lou–Polk–Skouras 2019、Berkman 等 2012、Cliff–Cooper–Gulen）。指数层面：
  - Boyarchenko 等 2022（已读，p.28）：ES 2004–2020，收盘到开盘 4.6 %/年，开盘到收盘 4.2 %/年，"approximately equal"。也就是说在期货上、2004 年以后，隔夜和日内并不悬殊。
  - Knuteson，"They Still Haven't Told You"，arXiv 2201.00223，2022（已读）：1990–2021 多国指数隔夜累计远高于日内；作者的解释是大型量化机构操纵，属少数派观点。
- (c) **样本外是负面的。**
  - NightShares 500（NSPY）与 2000（NIWM）：2022-06 上市，2023-07-31 停止交易、08-10 清算。清盘时规模 370 万、140 万美元。上市以来 NSPY −6.9 %（同期 S&P 500 +22 %），NIWM 跌 10 % 以上（罗素 2000 +16 %）。Morningstar 的 Ben Johnson："they don't adequately account for real-world implementation costs"（Bloomberg via WealthManagement 2023-07，网页已读）。
  - CXO 目录页（网页已读）：2022-07 一文称指数 ETF 的隔夜减日内差距在此前 5–10 年走弱；2024-04「Live Test … (Final)」称 NSPY、NIWM 在 2022-06-28 至 2023-07-31 跑输 SPY、IWM。两篇正文付费，只看到目录摘要。
  - 2022 年以后 SPY 隔夜与日内的正式样本外研究：没找到。
- (d) 每天来回一次，隔夜溢价约 2 bp / 天（4.6 % ÷ 252，我算），远低于任何成本假设。
- (e) 无。杠杆 ETF 隔夜另有融资成本，内含在 NAV 里。
- (f) https://www.newyorkfed.org/medialibrary/media/research/staff_reports/sr917.pdf ；https://arxiv.org/abs/2201.00223 ；https://www.wealthmanagement.com/etfs/night-effect-etfs-shut-down-overnight-stock-returns-elusive ；https://www.cxoadvisory.com/guides/intraday-overnight/

**M13. 美东 02:00–03:00 的隔夜漂移。**

- (a) 做市商在美股收盘时吸收了卖盘库存，要等欧洲开盘才有新的对手方，中间要求补偿（Grossman–Miller）。付钱的是前一日收盘急着卖的人。
- (b) Boyarchenko, Larsen & Whelan，"The Overnight Drift"，NY Fed Staff Report 917，2020-02，2022-08 修订（已读；后发表于 *RFS*，发表版没读）。ES 逐笔，1998–2020。
  - 02:00–03:00：1.48 bp / 天，3.7 %/年；23 年里 20 年为正。相邻的 24–01、01–02 各 0.46、0.43 bp。
  - 美欧夏令时不同步的几周，效应移到 04:00–05:00。
  - Table IX：不计成本 SR 1.1；**计买卖价差后 SR −0.5**。扩到 01:30–03:30：1.3 → 0.3。原文："With transaction costs, the OD is not profitable in practice."
  - 顺带一条：09:00–10:00 的收益在衰退期（2000–2003、2007–2009）大幅为负，其余时间持平。
- (c) Bondarenko & Muravyev，"Market Return Around the Clock: A Puzzle"，*JFQA* 58(3):939–967，2023。**检索摘录**：ES 2006–2018，欧洲开盘前后约 4 小时（二手说法是 23:30–03:30 ET）占了全部平均收益。两组作者独立得到同一现象，但窗口定义不同。2020 年以后的样本外：没找到。
- (d) 作者自己已经给出答案：付价差则为负。
- (e) 无。**我算**：×3 后 4.4 bp，对夜盘来回约 28 bp，R ≈ 0.16。这个窗口落在 IBKR 夜盘（20:00–03:50 ET）内，可以下单，但只在挂单被动成交时才可能为正。
- (f) https://www.newyorkfed.org/medialibrary/media/research/staff_reports/sr917.pdf ；https://www.cambridge.org/core/journals/journal-of-financial-and-quantitative-analysis/article/abs/market-return-around-the-clock-a-puzzle/089E33AC0B4D3B9A02CBA31EDF6505B3

**M14. 收盘卖压之后的隔夜反弹（M13 的条件版）。**

- (b) 同上论文（已读）。收盘前带符号成交量失衡（RSV）下降一个标准差（6.55 %）→ 隔夜 +1.15 bp；与 VIX 交互后，VIX 在 90 分位（30 %）时 6.1 bp，在 10 分位（12 %）时接近 0。**不对称**：下跌后的反弹稳健，上涨后的回落弱得多。只在收盘 RSV < 0 的日子做多的「BtD」策略：不计成本 SR 1.8，计成本后仍有 1.1，2004–2020 一美元变 1.9 美元。
- (c) 没找到复现。(d) 6.1 bp × 3 ≈ 18 bp 对夜盘 28 bp，R ≈ 0.7；VIX 正常时 R ≈ 0.1。作者的净 SR 1.1 用的是 ES 一个最小价位的价差，搬不到 ETF 夜盘。
- (e) 无。

**M15. 隔夜—日内反转。**

- (b) Della Corte, Kosowski & Wang，"Market Closure and Short-Term Reversal"，WP 2015-11。**二手**（CXO 2016-04-13，网页已读）：美股个股 1993–2014，买隔夜跌得多的、卖隔夜涨得多的，持有开盘到收盘，日均毛 1.68 %、毛 SR 24.16；换手约 100 %/天；利润集中在开盘后第一分钟，晚一分钟建仓就大幅缩水；期货「一致但弱得多」，没给数。
- Akbas, Boehmer, Jiang & Koch，*JFE* 145(3):850–875，2022（**只看摘要**）：一个月内「隔夜涨、白天回吐」的次数越多，之后横截面收益越高。月度信号，不是日内策略。
- (c) CXO 目录页（2018-11 条目）：2011–2017 隔夜—日内反转在 S&P 500 成分股里消失，只剩小盘。
- (e) 没有 ETF 或杠杆 ETF 的数字。韩国档案 §4.1：Eaton 等的 ETF 样本夜盘和盘前变动**基本不回吐**（20:00–24:00 为 +1.79 %，04:00–09:30 为 +4.20 %），与这条相反。
- (f) https://www.cxoadvisory.com/technical-trading/overnightintraday-return-reversal-trading/ ；https://econpapers.repec.org/RePEc:eee:jfinec:v:145:y:2022:i:3:p:850-875

### 机制族 4：盘前

**M16. 盘前 / 盘后收益对次日常规时段的预测。**

- (b) Levi, Livnat, Zhang & Zhang，"Are Extended Hours Prices Predictive of Subsequent Stock Returns?"，WP 2016-07。**二手**（CXO 2016-08-03，网页已读）：美股 2006–2014。有消息（财报、评级变动、SEC 文件）的股票，延长时段收益与次日常规时段收益显著正相关；无消息的股票弱负相关（流动性交易）。CXO 页面没给系数，也没有策略收益。
- (c) 盘外消息档案 §2A 的 A5–A9 方向一致（有消息则延续或有效）。Barclay–Hendershott 2003：收盘到开盘的价格发现 74 % 在盘前，盘前无偏回归斜率 0.8–0.9（同档案 A1）。
- (e) 指数类杠杆 ETF 的盘前变动主要跟 NQ / ES 走，属于「无公司消息」一类；Eaton 等的 ETF 样本盘前变动不回吐（见 M15）。单股杠杆 ETF 则跟正股的消息走。没有直接证据。
- (f) https://www.cxoadvisory.com/technical-trading/extended-hours-performance-as-stock-return-predictor/

**M17. 08:30 宏观数据。**

- Kurov, Sancetta, Strasser & Wolfe，"Price Drift before U.S. Macroeconomic News"，*JFQA* 54(1):449–479，2019。**检索摘录**：20 个能动市场的公告里 9 个在公布前约 30 分钟就开始朝正确方向漂移，占总调整约 40 %。方向事前不可知，对外部人不可交易。
- 公布**之后**盘前反应延续还是反转：没找到针对 ETF 的研究。Boyarchenko 等顺带报告 08:30–10:00 的 ES 平均收益为负（CXO 目录页转述为 −3.9 %/年，1998–2018），原文说 09:00–10:00 的负收益集中在衰退期。

**M18. 开盘跳空回补 / 延续。**

- 没找到同行评审数字（盘外消息档案 §B7 结论相同）。这次检索到的仍是博客和教育站，不引用。

### 机制族 5：盘后

**M19. 盘后无条件变动的回吐。**

- 见韩国档案 §4.1 与盘外消息档案 A1、A8：个股 16:00–20:00 的变动到次日收盘回吐约 10 %（Eaton 等，2024-01 至 05）；主要为 ETF 的 132 只证券的盘后数字韩国档案没有摘录（只摘了夜盘和盘前两段）。M5 的收盘竞价回吐是盘后头半小时里唯一有数字的可预测成分。
- 杠杆 ETF：没有直接证据。

**M20. 标的盘后财报时单股杠杆 ETF 的盘后定价。**

- **没找到任何研究**量过 NVDL 对 NVDA、TSLL 对 TSLA、CONL 对 COIN、MSTU 对 MSTR 在财报盘后的偏离。
- 相关事实：财报盘后价格主要靠报价调整、正面消息后 bid 滞后（盘外消息档案 A6）；盘后没有申赎，只有做市商按 L × 正股盘后价报价。偏离可以用同一时刻的两边报价直接量（韩国档案 §1.4 的恒等式）。
- E1 说得出一半：付钱的是在盘后用市价单追单股杠杆 ETF 的散户；但偏离是否大于两条腿的价差，没有任何数字。

### 机制族 6：盘外溢价 / 折价与跟踪误差

**M21. 盘外相对 L × 标的 的偏离与回归。**

- 没找到。结论与韩国档案 §1.4 相同：发行人只有定性说明，没有任何对 TQQQ、SOXL、TSLL 等在盘前 / 盘后 / 夜盘偏离的度量。Bogousslavsky–Muravyev 顺带指出，日频 ETF「错误定价」有 59 % 只是收盘价口径造成的（改用收盘报价中点后消失），做偏离研究要用同时刻报价中点。

**M22. 单股杠杆 ETF 的每日跟踪缺口。**

- (a) 付钱的是持有人；钱付给互换对手方（融资利差）和再平衡成交的对手。结构性成本，不需要谁犯错。
- (b)
  - Ptak（Morningstar），"Leveraged single stock ETFs don't work as advertised"，Firstlinks 2025-12-03（网页已读）。最大的 10 只单股杠杆 ETF，上市至 2025-10-24。
    - 除一只外，全部在平均上涨日少于目标倍数、在平均下跌日多于目标倍数。
    - TSLL：日均落后目标约 4 bp（日费率约 0.25 bp），折合每年近 10 %；全部互换融资成本 8.66 %。
    - MSTU（2024-09-17 上市）：上涨日均 −17 bp，下跌日均 −14 bp，累计缺口近 6 亿美元。MSTX：−17 / −16 bp，融资成本近期超过 20 %/年。
    - 10 只合计缺口约 33 亿美元，潜在收益 134 亿、实际 101 亿。
  - Bessembinder，"Levered Single-Stock ETFs"，SSRN 5369417，2025-07。**二手**（The Idea Farm 摘要页，网页已读）：多头单股杠杆基金月均跑输简单基准约 0.8 %。Alpha Architect 转述的无摩擦再平衡拖累（3 倍 0.28 %/月、−2 倍 0.49 %/月）只在检索摘录里看到，未核实。
  - MSTU / MSTX 2024-11 的跟踪失败：*FT* 报道经多家转载，**检索摘录**。11-21 MSTR 跌 16 %，MSTU 跌 25.3 %，比 2 倍目标少跌约 7 个百分点；11-25 MSTU 跌 11.3 %（目标 8.7 %），MSTX 跌 13.4 %（比目标多 4.7 个百分点）。原因是主经纪商的总收益互换额度不够，基金改用期权。未核实。
  - 指数类：Dai, Kou, Soner & Yang，"Leveraged Exchange-Traded Funds with Market Closure and Frictions"，*Management Science*，2022（已读）。12 只杠杆 ETF 2006–2020 的日滑点，周一比其余日高 23–33 %（见 M28）。
- (c) Ptak 与 Bessembinder 互相独立，方向一致。
- (d) 做空这些 ETF 吃跟踪缺口要付借券费，没找到数字；互换融资成本 8.66–20 %/年说明标的本身就难借。
- (e) **直接证据**。但这是日频的持有成本，不是日内或盘外的择时信号。对日内交易者的含义：单股杠杆 ETF 的「公允价」不是 L × 正股，而是 L × 正股减去一个每天 4–17 bp、且在大波动日可以到几个百分点的缺口。做 M20、M21 时要先扣掉。
- (f) https://www.firstlinks.com.au/leveraged-single-stock-etfs-dont-work-as-advertised ；https://theideafarm.com/wealth-management/levered-single-stock-etfs/ ；https://par.nsf.gov/servlets/purl/10519312

### 机制族 7：加密联动

**M23. 周末加密下跌预测周一股票下跌。**

- (b) Mourey, Shahrour & Şoiman，"A crypto-stock weekend effect"，*Finance Research Letters* 86，108661，2025（**只看摘要**，HAL / EconPapers）。20 个最大的加密货币；贝叶斯加卡尔曼滤波。**不对称**：周末为负显著预测周一股票下跌，周末为正没有预测力。纳指、罗素 2000、标普行业指数、标普加密指数上都成立；2022-05 LUNA 崩盘之后明显增强。摘要没给系数。
- (c) 2025 年才发表，没有复现。Binance Research 2025-03 称加密永续合约 89 % 的时候预判对周一开盘方向、中位数已反映 57 % 的幅度（**检索摘录**，行业报告，未核实）。
- (d) 关键问题文献没回答：周一下跌是发生在周日 18:00 ET 期货开盘那一跳（不可交易），还是发生在周一常规时段（可交易）。
- (e) 没在 BITX、BITU、CONL、MSTU 上测。

**M24. CME 比特币期货周末缺口回补。**

- 没找到学术研究。检索到的只有交易教育站和博客的说法（约 77 %、约 95 %、CoinDesk 转述的「80 个里只有 1 个没补」），都没有样本定义和对照基准，全部是检索摘录，不引用其数字。
- 2024 年后的结构变化（我注，未核实）：CME 加密期货交易时间延长后，周末缺口本身在变少。

**M25. 美股休市时 BTC 的变动在加密杠杆 ETF 开盘 / 盘前的定价。**

- 没找到任何研究。BITX、BITU 跟的是比特币期货或现货 ETF 的日收益，夜盘和盘前有 BTC 现货的连续报价作锚，偏离同样可以直接量（M21）。CONL、MSTU 跟的是 COIN、MSTR，多一层「正股对 BTC」的 beta，这层关系不稳定。

### 机制族 8：日内周期性与日历

**M26. 半小时收益在整日滞后处延续。**

- (a) 机构按固定时点分批执行、资金流有日内节律。
- (b) Heston, Korajczyk & Sadka，"Intraday Patterns in the Cross-Section of Stock Returns"，*JF* 65(4):1369–1407，2010（已读 arXiv 1005.3535 版）。NYSE 个股，2001-01 至 2005-12，13 个半小时区间。
  - 某半小时的赢家十分位减输家十分位，次日同一半小时再赚 3.01 bp；延续到 40 个交易日。
  - 开盘半小时的次日同刻价差 > 11 bp，收盘半小时 > 8 bp。
  - 作者自己的成本比较：S&P 500 股票 2008-05 的报价半点差 1.7 bp，「the average return predictability is of the same order of magnitude as twice the quoted half-spread」。作者把它定位成「择时已有的交易」，不是独立策略。
- (c) Baltussen 等 2021 说日内动量与这条不同、控制后仍在。2010 年以后的直接复现：没找到。
- (e) 横截面个股证据，搬不到单只杠杆 ETF 的时间序列上。

**M27. FOMC 公告前漂移。**

- (b) Lucca & Moench，"The Pre-FOMC Announcement Drift"，NY Fed Staff Report 512（已读 WP；发表于 *JF* 70(1)，2015）。1994-09 至 2011-03：公告前 24 小时 S&P 500 平均 +49 bp，不回吐，SR > 1.1；1980–1993 为 20 bp。
- (c) **已消失。** Kurov, Wolfe & Gilbert，"The disappearing pre-FOMC announcement drift"，*Finance Research Letters* 40，2021（**只看摘要**，IDEAS）：把样本延到 2019-12，漂移先是只出现在有记者会的公告前，「essentially disappeared after 2015」，有无记者会都一样；作者归因于不确定性下降。2020 年以后：没找到。
- 这是本档案里发表后衰减最清楚的一例：从 49 bp 到约 0。

**M28. 周内效应。**

- 杠杆 ETF 的周一滑点：Dai 等 2022（已读，Table 4）：12 只杠杆 ETF 2006–2020，周一平均滑点在五天里最高，比其余日均值高 23–33 %。原因是周末闭市更长，基金无法再平衡。**我注**：这是基金相对目标的缺口，受益者是基金的对手方，外部人只能通过做空杠杆 ETF 对（M29）间接拿到。
- 日内动量按星期：Zarattini 等 2025 Table 6（已读）：周三 18 bp（t 3.42）、周五 13 bp、周四 12 bp、周一和周二各 9 bp。作者自己承认有数据挖掘风险。
- 午间反转、周一效应在杠杆 ETF 或指数 ETF 日内层面的同行评审证据：没找到。

### 机制族 9：波动衰减

**M29. 同时做空一对多 / 空杠杆 ETF。**

- (a) 两只每日复位的基金在震荡市里都往下漂（波动衰减，Avellaneda & Zhang 2010，*SIAM J. Financial Math.*，**未核实**，原文没打开），同时做空两只就是做空已实现方差。付钱的是长期持有人；另一边要付借券费并承担单边趋势市的亏损。
- (b) Jiang & Yan，"Levered ETFs"，2012-03。**二手**（CXO 2012-03-19，网页已读）：2007–2011，2 倍和 3 倍配对，每日再平衡到等权，毛 4–7 %/年；不含再平衡成本和借券费。CXO 的告诫：日均 0.1 % 的摩擦一年复合约 22 %。
- (c)
  - Belobrad & Kalus（Quantpedia），2026-10-23（网页已读）：TQQQ + SQQQ 各空 50 %，2015-07-13 至 2026-08-08，QuantConnect 数据。
    - 无借券费、每日收盘再平衡：3.92 %/年，波动 5.1 %，SR 0.77。
    - 加实际借券费：2.09 %/年，SR 0.41。
    - 收盘前 10 分钟下单：−1.3 %/年，SR −0.57；每 5 天再平衡：0.66–2.87 %/年，随起始日不同而变。
    - 结论原文："should not be interpreted as a stable arbitrage premium"。
  - Tsalikis & Papadopoulos，*Journal of Investment Strategies*：S&P 500 的 ±2、±3 配对，两年、月度持有，扣做空费后利润「highly diminished」。**检索摘录**，未核实。
- (d) TQQQ / SQQQ：毛 3.92 对借券费约 1.83 个百分点（我算，3.92 − 2.09），R ≈ 2.1，执行细节一变就为负。SOXL / SOXS：没找到任何数字。
- (e) 直接证据。**日内版本（只在盘中同时做空、收盘前平掉）：没找到文献。** 按机制推（我算）：波动衰减来自跨日复位，日内同一会话里两只都是 L × 指数的线性函数，日内做空一对在理论上没有衰减可吃，只剩两边的价差成本。
- (f) https://quantpedia.com/shorting-leveraged-etfs-the-role-of-borrowing-costs-and-rebalancing-in-volatility-decay-strategies/ ；https://www.cxoadvisory.com/volatility-effects/returns-of-matched-long-and-short-leveraged-etfs/

### 机制族 10：大涨大跌日之后

**M30. 极端日之后的次日反转。**

- 没有一篇论文单独检验「杠杆 ETF 大幅再平衡日 → 次日反转」。brief 归给 Shum 等的这一条，CXO 的转述页里没有（页面明确没有次日反转内容）。能拼起来的证据：
  - Tuzun、Barbon 等（M2）：回吐与再平衡流量成比例，流量大的日子回吐也大，但没有按极端日单独报数。
  - Boyarchenko 等（M14）：收盘卖压越大、VIX 越高，隔夜反弹越大，上涨后的回落弱得多。
  - Baltussen 等：末 30 分钟动量在之后几天反转。
  - Bank Underground 的两个例子（2020-03-16、2022-09-13）只有流量估算，没有次日收益。
- 方向上只有「大跌日收盘买、夜里或次日开盘卖」有一致的支持，量级见 M2、M14。

### 机制族 11：领先滞后

**M31. 期货领先 ETF；龙头股领先行业杠杆 ETF。**

- (b) Hasbrouck，"Intraday price formation in U.S. equity index markets"，*JF* 58(6):2375–2400，2003（已读 2000 年 NYU WP 的摘要与引言）：S&P 500 和 Nasdaq-100 的价格发现大部分在 E-mini 期货，E-mini 的价格变动一般领先 ETF；估计分辨率最细到 1 秒。
- (c) 分钟级的 NVDA → SOXX / SOXL、QQQ → TQQQ 领先滞后研究：**没找到**。盘外的 NQ → ETF 领先滞后：没找到。
- (d)–(e) Hasbrouck 的领先是秒级，2000 年的数据。分钟级上有没有残留、够不够付价差，没有任何数字。TQQQ 是 QQQ 日收益的机械函数，做市商按 NQ 实时报价，分钟级滞后在常规时段大概率不存在（我的判断）；盘外做市商少，有可能存在，但这就是 M21，没人量过。

### 机制族 12：零售订单流

**M32. 散户在杠杆 ETF 上追涨。**

- (b)
  - Gempesaw, Henry & Xiao，"Retail ETF investing"，*European Financial Management* 30(4):2305–2342，2024（**只看摘要**）。2010–2021 的可成交订单流：散户投向杠杆与反向 ETF 的金额占比比非散户高 12 %；散户 ETF 买入随前期 ETF 收益上升，与散户在个股上的逆势相反；模拟持有三个月内，散户与非散户的 ETF 交易表现相近。
  - Nair，"Retail Trading of Leveraged ETFs"，NYU Stern 本科荣誉论文，2024-05（已读摘要与引言）：内嵌杠杆带来大多为负的 alpha；散户在杠杆 ETF 上不呈现个股上的逆势模式。非同行评审。
  - Direxion / Vanda / The Compound 白皮书（经 Reuters 与 InvestmentNews 2026-02-24，网页已读）：2025-04 至 07，活跃散户占美股总成交约 5.5 %，却占杠杆基金成交约 90 %；单股杠杆 ETF 约占杠杆股票基金成交的一半；2025 年 4 月下跌期间投资者连续 35 个交易日净买入做多杠杆基金，TSLA、NVDA 的杠杆基金在正股跌超 30 % 时仍在吸金。**发行人自己参与撰写。**
  - Egan, MacKay & Yang，"Recovering Investor Expectations from Demand for Index Funds"，*RES* 89(5):2559–2599，2022。**检索摘录**：用杠杆指数基金的选择反推预期，预期是异质、外推、持续的；下跌后平均更悲观，但分歧加大，因为有逆势投资者。
- (c) 学术研究（追涨）与发行人白皮书（下跌中连续买入，即逆势）的说法不一致。可能是指数类与单股类、常态与急跌期的差别，没有研究把这两者对上。
- 散户追高之后的收益后果：见盘外消息档案 B5（Barber 等 2022，Robinhood 买入最多的股票之后 20 日 −4.7 %），那是个股，不是杠杆 ETF。0DTE 的类比见 `lit_dossier.md` §L5。散户在**开盘 / 盘前**追杠杆 ETF 的时点证据：没找到（Direxion 白皮书的报道里没有时段内容）。韩国散户的时段分布见韩国档案 §2–§3。
- (e) 杠杆 ETF 上「谁在交易」有直接证据；「逆着散户做能赚多少」没有任何数字。
- (f) https://www.researchwithrowan.com/en/publications/retail-etf-investing/ ；https://pages.stern.nyu.edu/~sternfin/Rosenwald/Nair_Rosenwald_Fellowship_Paper_May%202024.pdf ；https://www.investmentnews.com/etfs/leveraged-etfs-ride-retail-trading-boom-as-single-stock-bets-redefine-market-stress-playbook/265389

## 3. 反面证据与已知失效清单

1. **杠杆 ETF 再平衡的价格冲击在经济上不显著。** Ivanov–Lenkey 2018：< 0.9 bp；Brøgger 2021：约半点差的 40 %；Lenkey 2024 综述（已读）：没有任何文献记录到围绕杠杆 ETF 再平衡的可获利策略。早期的大数字（Tuzun、Bai 等）用的是 2006–2011 的样本，没考虑申赎资金流抵消再平衡需求，Lenkey 认为高估。（M1、M2、M6）
2. **Chan 式杠杆 ETF 尾盘追随在样本外衰减到零。** QuantRocket：2016 年中或 2017 年起走平；Shum 等自己的策略利润集中在 2008 年末。（M11）
3. **FOMC 前漂移 2015 年后消失。** Kurov–Wolfe–Gilbert 2021。（M27）
4. **隔夜策略 ETF 清盘。** NSPY、NIWM 2022-06 至 2023-07 跑输基准 20–30 个百分点。Boyarchenko 等的期货数据里，2004 年后隔夜（4.6 %）与日内（4.2 %）本来就接近。（M12）
5. **02:00–03:00 漂移扣买卖价差后为负。** 作者自己报告 SR 从 1.1 到 −0.5。（M13）
6. **隔夜—日内反转在大盘股里 2011 年后消失**（CXO 转述）；Eaton 等 2024 年的 ETF 样本夜盘、盘前变动基本不回吐。（M15、M19）
7. **盘外有消息的变动倾向延续，不是反转。** 盘外消息档案 §2A 的结论，M16 的 Levi 等同向。
8. **做空杠杆 ETF 对：借券费吃掉约一半，执行时点一变就为负。** Quantpedia 2026。（M29）
9. **Zarattini 系列的成本假设。** ORB 零滑点、佣金 0.0005 美元 / 股；SPY 策略滑点 0.001 美元 / 股；VWAP 没公开。都不是同行评审，作者有商业利益，独立复现要么没有、要么（检索摘录）说净值为零或 Sharpe 偏低。（M8–M10）
10. **首半小时预测末半小时：幅度太小。** CXO 2014 的小样本复现结论是无法利用；QQQ 比 SPY 更弱。（M7）
11. **日内周期性（HKS）的幅度约等于两倍半点差**，作者自己把它定位成执行择时。（M26）
12. **Barbon 等两个版本对「杠杆 ETF 影响是否随时间下降」说法相反**（§0），在看到 2022 版全文之前不能引用「保持不变」。
13. **完全空白、连原始文献都没有的**：M4（单股杠杆 ETF 对正股收盘的冲击）、M20（财报盘后偏离）、M21（盘外溢价折价）、M24（CME 缺口）、M25（BTC → 加密杠杆 ETF 开盘）、M18（跳空）、M31 的分钟级领先滞后。按协议这些属于「E1 说得出、E2 一篇也没有」，起点不到 15 %。

## 4. 引用清单与核实状态

**已读原文（PDF 抽文本核对）**
- Baltussen, Da, Lammers & Martens 2021，*JFE* 142(1)（发表版）：https://www3.nd.edu/~zda/intramom.pdf
- Tuzun 2013，FEDS 2013-48：https://www.federalreserve.gov/pubs/feds/2013/201348/201348pap.pdf
- Barbon, Beckmeyer, Buraschi & Moerke 2021，HSG WP 2021/14：https://www.alexandria.unisg.ch/server/api/core/bitstreams/5a99db31-0d37-4f86-9502-8cb0f3bff4fe/content
- Lenkey 2024，*Quantitative Finance and Economics* 8(4):815–840：https://www.aimspress.com/article/doi/10.3934/QFE.2024031
- Zarattini, Aziz & Barbon 2025（SFI 24-97）：https://alexandria.unisg.ch/server/api/core/bitstreams/a99aba00-f967-49b3-aceb-f544dc386e0b/content
- Zarattini & Aziz 2023（ORB）：https://wealth-lab.com/api/discussion/download/pdf/6590-ORB-Strategy-pdf （SSRN 4416622 的副本）
- Boyarchenko, Larsen & Whelan 2022（NY Fed SR 917）：https://www.newyorkfed.org/medialibrary/media/research/staff_reports/sr917.pdf
- Lucca & Moench（NY Fed SR 512，WP）：https://www.newyorkfed.org/medialibrary/media/research/staff_reports/sr512.pdf
- Knuteson 2022：https://arxiv.org/abs/2201.00223
- Heston, Korajczyk & Sadka 2010（arXiv 版）：https://arxiv.org/abs/1005.3535
- Dai, Kou, Soner & Yang 2022，*Management Science*：https://par.nsf.gov/servlets/purl/10519312
- Bogousslavsky & Muravyev 2020 WP：https://www.aeaweb.org/conference/2021/preliminary/paper/H9T4hef7
- Hasbrouck 2000 WP（只读摘要与引言）：https://archive.nyu.edu/jspui/bitstream/2451/27374/2/FIN-00-046.pdf
- Nair 2024（只读摘要与引言）：https://pages.stern.nyu.edu/~sternfin/Rosenwald/Nair_Rosenwald_Fellowship_Paper_May%202024.pdf

**网页已读（博客、报道、作者页）**
- QuantRocket（Chan 策略复现）：https://www.quantrocket.com/blog/leveraged-etf-intraday-momentum/
- Quantpedia 2026-10-23：https://quantpedia.com/shorting-leveraged-etfs-the-role-of-borrowing-costs-and-rebalancing-in-volatility-decay-strategies/
- WealthManagement / Bloomberg 2023-07（NightShares）：https://www.wealthmanagement.com/etfs/night-effect-etfs-shut-down-overnight-stock-returns-elusive
- Ptak / Morningstar via Firstlinks 2025-12-03：https://www.firstlinks.com.au/leveraged-single-stock-etfs-dont-work-as-advertised
- Reuters via The Star 2026-02-24：https://www.thestar.com.my/tech/tech-news/2026/02/24/us-retail-investors-fuel-surge-in-leveraged-etf-trading-study-shows
- InvestmentNews 2026-02-24：https://www.investmentnews.com/etfs/leveraged-etfs-ride-retail-trading-boom-as-single-stock-bets-redefine-market-stress-playbook/265389
- Bank Underground 2023-08-31：https://bankunderground.co.uk/2023/08/31/leveraged-and-inverse-etfs-the-exotic-side-of-exchange-traded-funds/
- Concretum 三个摘要页：https://concretumgroup.com/beat-the-market-an-effective-intraday-momentum-strategy-for-sp500-etf-spy/ ；https://concretumgroup.com/can-day-trading-really-be-profitable/ ；https://concretumgroup.com/volume-weighted-average-price-vwap-the-holy-grail-for-day-trading-systems/
- CXO Advisory（各页都是对 WP 的二手转述）：Shum 等 https://www.cxoadvisory.com/volatility-effects/front-running-leveraged-etfs-at-the-end-of-the-day ；Gao 等 https://cxoadvisory.com/calendar-effects/first-and-last-half-hours-of-trading-linked ；Jiang–Yan https://www.cxoadvisory.com/volatility-effects/returns-of-matched-long-and-short-leveraged-etfs/ ；Della Corte 等 https://www.cxoadvisory.com/technical-trading/overnightintraday-return-reversal-trading/ ；Levi 等 https://www.cxoadvisory.com/technical-trading/extended-hours-performance-as-stock-return-predictor/ ；目录页 https://www.cxoadvisory.com/guides/intraday-overnight/
- The Idea Farm（Bessembinder 2025 摘要）：https://theideafarm.com/wealth-management/levered-single-stock-etfs/

**只看摘要页**
- Gao, Han, Li & Zhou 2018，*JFE* 129(2)：https://econpapers.repec.org/RePEc:eee:jfinec:v:129:y:2018:i:2:p:394-414
- Kurov, Wolfe & Gilbert 2021，*FRL* 40：https://ideas.repec.org/a/eee/finlet/v40y2021ics1544612320315956.html
- Akbas, Boehmer, Jiang & Koch 2022，*JFE* 145(3)：https://econpapers.repec.org/RePEc:eee:jfinec:v:145:y:2022:i:3:p:850-875
- Mourey, Shahrour & Şoiman 2025，*FRL* 86：https://econpapers.repec.org/RePEc:hal:journl:hal-05415054
- Gempesaw, Henry & Xiao 2024，*EFM* 30(4)：https://www.researchwithrowan.com/en/publications/retail-etf-investing/

**经已读综述（Lenkey 2024）转述，原文未打开（3 条）**
- Ivanov & Lenkey 2018，*JFM* 41:36–56，DOI 10.1016/j.finmar.2018.09.001
- Brøgger 2021，*JBF* 133，DOI 10.1016/j.jbankfin.2021.106280
- Bai, Bond & Hatch 2015

**未核实：只见检索摘录，或页面打开了但没有内容（16 条）**
1. Cheng & Madhavan 2009，*JOIM* 7(4)（页面要登录）：https://www.joim.com/the-dynamics-of-leveraged-and-inverse-exchange-traded-funds/
2. Shum, Hejazi, Haryanto & Rodier 2016，*Review of Finance* 20(6) 发表版摘要：https://ideas.repec.org/a/oup/revfin/v20y2016i6p2379-2409..html
3. Barbon 等 2022，SFI 22-40 版（「杠杆 ETF 影响显著下降」）：https://papers.ssrn.com/abstract=3925725
4. Bondarenko & Muravyev 2023，*JFQA* 58(3)：见 M13 链接
5. Li, Sakkas & Urquhart 2022，*JFM* 57，DOI 10.1016/j.finmar.2021.100619
6. Todorov 2024，*Review of Finance* 28(3)；BIS WP 952：https://www.bis.org/publ/work952.pdf
7. Kurov, Sancetta, Strasser & Wolfe 2019，*JFQA* 54(1)：https://ideas.repec.org/a/cup/jfinqa/v54y2019i01p449-479_00.html
8. Egan, MacKay & Yang 2022，*RES* 89(5)；NBER WP 26608
9. *FT* 2024-11 关于 MSTU / MSTX 跟踪误差的报道（经 Benzinga、TipRanks、itiger 转载，都打不开）
10. Bessembinder 2025 的分解数字（0.28 %、0.49 %，经 Alpha Architect）：SSRN 5369417
11. Tsalikis & Papadopoulos，*Journal of Investment Strategies*：https://www.risk.net/journal-of-investment-strategies/6983576/can-shorting-leveraged-exchange-traded-fund-pairs-be-a-profitable-trade
12. mql5 博客对 ORB 的五指数复现：https://www.mql5.com/en/blogs/post/776235
13. TradingView 对 Zarattini–Aziz–Barbon 的开源复现（没拿到确切链接）
14. Binance Research 2025-03（加密永续合约预判周一开盘）
15. CME 缺口的各种回补率说法（CoinDesk 转述等）
16. Avellaneda & Zhang 2010，*SIAM J. Financial Math.*；Kinlay 博客的借券费数字 https://jonathankinlay.com/?p=1457

另：韩国单股杠杆产品 15:20–15:30 调仓的监管说法（Korea Herald、경향신문 2026）也只见检索摘录，已在 M4 标注，不计入上面 16 条的学术 / 数据引用。
