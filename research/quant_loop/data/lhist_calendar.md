# lhist 日历:FOMC 声明日 / 半日市 / 休市日(2018-01-01 – 2023-06-30)

编制日期 2026-11-16。本文件只含日历,不含任何行情数据。所有日期均为美东日期。

## §0 来源与核实状态

**怎么核实的。** 本机到 federalreserve.gov 和 nyse.com 的直连与代理都握手失败(curl exit 35),所以每一条都是对着 **Internet Archive (Wayback Machine) 保存的官方页面快照** 核对的,不是对着线上页面。下表列出实际打开的快照(带时间戳)。表中的日期、星期、发布时间都由脚本从这些页面的原文里解析出来并做断言,不是凭记忆填的:

- FOMC:日期取自声明新闻稿的 URL 编号(`monetaryYYYYMMDD`),并断言等于该新闻稿页眉日期;发布时间取自新闻稿页眉的「For release at …」;会议标签取自 [FC] 日历页;非例行/通讯表决的标注取自 [F19] [F20] [FC]。50 份新闻稿全部打开成功。
- 休市日:断言 NYSE 页面当年列里有「星期, 月 日」原文,且 Nasdaq 页面有「月 日, 年 | … | Closed」。
- 半日市:断言 NYSE 页面脚注「Each market will close early at 1:00 p.m. …」里点名该日期,且 Nasdaq 页面有「… | 1:00 p.m.」。

| 代号 | 页面 | 实际打开的快照 |
|---|---|---|
| [F18] | federalreserve.gov FOMC 历史材料 2018 | https://web.archive.org/web/20241226045200/https://www.federalreserve.gov/monetarypolicy/fomchistorical2018.htm |
| [F19] | federalreserve.gov FOMC 历史材料 2019 | https://web.archive.org/web/20260306212732/https://www.federalreserve.gov/monetarypolicy/fomchistorical2019.htm |
| [F20] | federalreserve.gov FOMC 历史材料 2020 | https://web.archive.org/web/20260810195049/https://www.federalreserve.gov/monetarypolicy/fomchistorical2020.htm |
| [FC] | federalreserve.gov FOMC 会议日历页(2023-08-02 快照,含 2018–2023 六年) | https://web.archive.org/web/20230802010205/https://www.federalreserve.gov/monetarypolicy/fomccalendars.htm |
| [N18] | nyse.com Holidays & Trading Hours(20180530 快照) | https://web.archive.org/web/20180530110957/https://www.nyse.com/markets/hours-calendars |
| [N19] | nyse.com Holidays & Trading Hours(20190527 快照) | https://web.archive.org/web/20190527225819/https://www.nyse.com/markets/hours-calendars |
| [N20] | nyse.com Holidays & Trading Hours(20200530 快照) | https://web.archive.org/web/20200530191718/https://www.nyse.com/markets/hours-calendars |
| [N21] | nyse.com Holidays & Trading Hours(20211005 快照) | https://web.archive.org/web/20211005112436/https://www.nyse.com/markets/hours-calendars |
| [N22] | nyse.com Holidays & Trading Hours(20220601 快照) | https://web.archive.org/web/20220601133900/https://www.nyse.com/markets/hours-calendars |
| [N23] | nyse.com Holidays & Trading Hours(20230601 快照) | https://web.archive.org/web/20230601084000/https://www.nyse.com/markets/hours-calendars |
| [Q18] | nasdaqtrader.com Holiday Schedule(20181124 快照) | https://web.archive.org/web/20181124173532/http://www.nasdaqtrader.com/Trader.aspx?id=Calendar |
| [Q19] | nasdaqtrader.com Holiday Schedule(20190601 快照) | https://web.archive.org/web/20190601174453/http://www.nasdaqtrader.com/Trader.aspx?id=Calendar |
| [Q20] | nasdaqtrader.com Holiday Schedule(20200530 快照) | https://web.archive.org/web/20200530191653/http://www.nasdaqtrader.com/Trader.aspx?id=Calendar |
| [Q21] | nasdaqtrader.com Holiday Schedule(20211006 快照) | https://web.archive.org/web/20211006110534/http://www.nasdaqtrader.com/Trader.aspx?id=Calendar |
| [Q22] | nasdaqtrader.com Holiday Schedule(20220808 快照) | https://web.archive.org/web/20220808141638/http://www.nasdaqtrader.com/Trader.aspx?id=Calendar |
| [Q23] | nasdaqtrader.com Holiday Schedule(20230601 快照) | https://web.archive.org/web/20230601083950/http://www.nasdaqtrader.com/Trader.aspx?id=Calendar |
| [ICE] | ICE/NYSE 新闻稿 2018-12-01(2018-12-05 休市) | https://web.archive.org/web/20250108195503/https://ir.theice.com/press/news-details/2018/New-York-Stock-Exchange-to-Honor-President-George-H-W-Bush/default.aspx |
| [BW] | 同一新闻稿的 Business Wire 版本(发布时间 2018-12-01 12:15 EST) | https://web.archive.org/web/20191116013437/https://www.businesswire.com/news/home/20181201005020/en/New-York-Stock-Exchange-Honor-President-George |

**核实状态。**

- §1 FOMC:50 条全部在官方页面(快照)核实,含发布时间。
- §2 半日市:10 条全部在 NYSE 与 Nasdaq 两家页面(快照)核实。
- §3 休市日:52 条。51 条常规假日在 NYSE 与 Nasdaq 两家页面核实。2018-12-05 的 NYSE 一侧由 ICE 官方新闻稿 [ICE] 核实;**Nasdaq 一侧未核实**(只见到二手报道的搜索结果,没有打开 Nasdaq 自己的公告)。
- **局限:** 交易所的假日页是事前公布的日程,不能证明「此外没有别的临时休市」。本区间内我知道的临时休市只有 2018-12-05;「没有其他临时全天休市 / 临时提前收盘」这句话**未核实**(凭记忆)。回测若有行情数据,应以「当天是否有成交」再对一次。
- 2020 年 3 月的几次全市场熔断(盘中暂停后恢复交易)不属于半日市或休市,本文件不收;熔断的具体日期未在本次核对范围内(未核实)。

**需要知道的口径决定(我定的,可改)。**

1. `FOMC` 列表 = 43 次例行会议的声明日 + 2020-03-03 紧急降息(盘中 10:00 发布),共 44 条。全部是利率决议。
2. 2020-03-15(周日 17:00 EDT 发布)不入 `FOMC`;其后第一个交易日 2020-03-16 放在 `FOMC_EMERGENCY_NEXT`。
3. 官方页面上另有 5 条**不是利率决议**的发布,没有放进 `FOMC`,单列两个列表,需要时自行并入:
   - `FOMC_NONRATE_STATEMENT`:页面标为「Statement」的 2019-10-11(购买国库券,盘中 11:00)和 2020-03-23(不设上限购债,盘前 8:00;标题就是「Federal Reserve issues FOMC statement」)。按任务原话「声明在常规交易时段内或当天发布的交易日」,这两天字面上也符合,是否并入 `FOMC` 请定。
   - `FOMC_NOTATION_OTHER`:页面标为「Press Release」或策略声明的通讯表决:2020-03-19、2020-03-31、2020-08-27。
4. 2020 年 3 月第一次紧急会议:历史页 [F20] 写「March 2 (unscheduled) … Statement (Released March 3, 2020)」,日历页 [FC] 写「March 3 (unscheduled)」。会议在 3-02,声明在 3-03,列表用 3-03。
5. 原定 2020-03-17/18 的例行会议被取消([F20] [FC] 均标 cancelled),所以 2020 年只有 7 次例行会议;2020-03-18 不是 FOMC 日。
6. 2018 年全部 8 次、2019、2020 年除上述以外没有其他非例行会议或电话会议发布声明([F18] [F19] [F20] 的标题逐条列过);2021–2023H1 在 [FC] 上没有任何非例行条目。

## §1 FOMC 声明发布日

「时段」按 9:30–16:00 ET 判定。例行会议的日期是会议第二天。会议标签里的星号是日历页原文,含义为「Meeting associated with a Summary of Economic Projections」。备注里的政策内容均取自对应声明原文。

| 日期 | 星期 | 会议(日历页原文) | 类型 | 声明发布时间(美东,页眉原文) | 时段 | 归入列表 | 备注 | 来源(实际打开的快照) |
|---|---|---|---|---|---|---|---|---|
| 2018-01-31 | 周三 | January 30-31, 2018 | 例行 | 2:00 p.m. EST | 盘中 | `FOMC` |  | [monetary20180131a](https://web.archive.org/web/20241217024911/https://www.federalreserve.gov/newsevents/pressreleases/monetary20180131a.htm) |
| 2018-03-21 | 周三 | March 20-21*, 2018 | 例行 | 2:00 p.m. EDT | 盘中 | `FOMC` |  | [monetary20180321a](https://web.archive.org/web/20250101201105/https://www.federalreserve.gov/newsevents/pressreleases/monetary20180321a.htm) |
| 2018-05-02 | 周三 | May 1-2, 2018 | 例行 | 2:00 p.m. EDT | 盘中 | `FOMC` |  | [monetary20180502a](https://web.archive.org/web/20250118073840/https://www.federalreserve.gov/newsevents/pressreleases/monetary20180502a.htm) |
| 2018-06-13 | 周三 | June 12-13*, 2018 | 例行 | 2:00 p.m. EDT | 盘中 | `FOMC` |  | [monetary20180613a](https://web.archive.org/web/20241216014024/https://www.federalreserve.gov/newsevents/pressreleases/monetary20180613a.htm) |
| 2018-08-01 | 周三 | Jul/Aug 31-1, 2018 | 例行 | 2:00 p.m. EDT | 盘中 | `FOMC` |  | [monetary20180801a](https://web.archive.org/web/20241216014024/https://www.federalreserve.gov/newsevents/pressreleases/monetary20180801a.htm) |
| 2018-09-26 | 周三 | September 25-26*, 2018 | 例行 | 2:00 p.m. EDT | 盘中 | `FOMC` |  | [monetary20180926a](https://web.archive.org/web/20250118073116/https://www.federalreserve.gov/newsevents/pressreleases/monetary20180926a.htm) |
| 2018-11-08 | 周四 | November 7-8, 2018 | 例行 | 2:00 p.m. EST | 盘中 | `FOMC` |  | [monetary20181108a](https://web.archive.org/web/20250118073025/https://www.federalreserve.gov/newsevents/pressreleases/monetary20181108a.htm) |
| 2018-12-19 | 周三 | December 18-19*, 2018 | 例行 | 2:00 p.m. EST | 盘中 | `FOMC` |  | [monetary20181219a](https://web.archive.org/web/20241231034327/https://www.federalreserve.gov/newsevents/pressreleases/monetary20181219a.htm) |
| 2019-01-30 | 周三 | January 29-30, 2019 | 例行 | 2:00 p.m. EST | 盘中 | `FOMC` |  | [monetary20190130a](https://web.archive.org/web/20241231040033/https://www.federalreserve.gov/newsevents/pressreleases/monetary20190130a.htm) |
| 2019-03-20 | 周三 | March 19-20*, 2019 | 例行 | 2:00 p.m. EDT | 盘中 | `FOMC` |  | [monetary20190320a](https://web.archive.org/web/20241230144858/https://www.federalreserve.gov/newsevents/pressreleases/monetary20190320a.htm) |
| 2019-05-01 | 周三 | April/May 30-1, 2019 | 例行 | 2:00 p.m. EDT | 盘中 | `FOMC` |  | [monetary20190501a](https://web.archive.org/web/20241230113853/https://www.federalreserve.gov/newsevents/pressreleases/monetary20190501a.htm) |
| 2019-06-19 | 周三 | June 18-19*, 2019 | 例行 | 2:00 p.m. EDT | 盘中 | `FOMC` |  | [monetary20190619a](https://web.archive.org/web/20241230191336/https://www.federalreserve.gov/newsevents/pressreleases/monetary20190619a.htm) |
| 2019-07-31 | 周三 | July 30-31, 2019 | 例行 | 2:00 p.m. EDT | 盘中 | `FOMC` |  | [monetary20190731a](https://web.archive.org/web/20241230173030/https://www.federalreserve.gov/newsevents/pressreleases/monetary20190731a.htm) |
| 2019-09-18 | 周三 | September 17-18*, 2019 | 例行 | 2:00 p.m. EDT | 盘中 | `FOMC` |  | [monetary20190918a](https://web.archive.org/web/20241230173146/https://www.federalreserve.gov/newsevents/pressreleases/monetary20190918a.htm) |
| 2019-10-11 | 周五 | October 4 (unscheduled), 2019 | 非例行(10-04 unscheduled) | 11:00 a.m. EDT | 盘中 | `FOMC_NONRATE_STATEMENT` | 不是利率决议:宣布购买国库券并延长回购操作,利率区间不变;会后一周的周五盘中发布 | [monetary20191011a](https://web.archive.org/web/20241230173110/https://www.federalreserve.gov/newsevents/pressreleases/monetary20191011a.htm) |
| 2019-10-30 | 周三 | October 29-30, 2019 | 例行 | 2:00 p.m. EDT | 盘中 | `FOMC` |  | [monetary20191030a](https://web.archive.org/web/20241230173132/https://www.federalreserve.gov/newsevents/pressreleases/monetary20191030a.htm) |
| 2019-12-11 | 周三 | December 10-11*, 2019 | 例行 | 2:00 p.m. EST | 盘中 | `FOMC` |  | [monetary20191211a](https://web.archive.org/web/20241230173201/https://www.federalreserve.gov/newsevents/pressreleases/monetary20191211a.htm) |
| 2020-01-29 | 周三 | January 28-29, 2020 | 例行 | 2:00 p.m. EST | 盘中 | `FOMC` |  | [monetary20200129a](https://web.archive.org/web/20241230173131/https://www.federalreserve.gov/newsevents/pressreleases/monetary20200129a.htm) |
| 2020-03-03 | 周二 | March 3 (unscheduled), 2020 | 非例行/紧急 | 10:00 a.m. EST | 盘中 | `FOMC` | 紧急降息 50bp 至 1.00–1.25%;历史页记会议为 3-02,声明 3-03(周二)盘中发布 | [monetary20200303a](https://web.archive.org/web/20241230173139/https://www.federalreserve.gov/newsevents/pressreleases/monetary20200303a.htm) |
| 2020-03-15 | 周日 | March 15 (unscheduled), 2020 | 非例行/紧急 | 5:00 p.m. EDT | 休市日(周日) | 不入 `FOMC`;次一交易日入 `FOMC_EMERGENCY_NEXT` | 紧急降息 100bp 至 0–0.25% 并启动购债;周日傍晚发布,当天休市 | [monetary20200315a](https://web.archive.org/web/20241231033516/https://www.federalreserve.gov/newsevents/pressreleases/monetary20200315a.htm) |
| 2020-03-19 | 周四 | March 19 (notation vote), 2020 | 通讯表决(notation vote) | 9:00 a.m. EDT | 盘前 | `FOMC_NOTATION_OTHER` | 页面标为 Press Release 而非 Statement:与多国央行设立临时美元互换额度;非利率决议;盘前 | [monetary20200319b](https://web.archive.org/web/20241230173201/https://www.federalreserve.gov/newsevents/pressreleases/monetary20200319b.htm) |
| 2020-03-23 | 周一 | March 23 (notation vote), 2020 | 通讯表决(notation vote) | 8:00 a.m. EDT | 盘前 | `FOMC_NONRATE_STATEMENT` | 标题为「FOMC statement」但不是利率决议:宣布按需购买国债与 MBS(不设上限);周一盘前 | [monetary20200323a](https://web.archive.org/web/20241230173125/https://www.federalreserve.gov/newsevents/pressreleases/monetary20200323a.htm) |
| 2020-03-31 | 周二 | March 31 (notation vote), 2020 | 通讯表决(notation vote) | 8:30 a.m. EDT | 盘前 | `FOMC_NOTATION_OTHER` | 页面标为 Press Release:设立临时 FIMA 回购便利;非利率决议;盘前 | [monetary20200331a](https://web.archive.org/web/20241230173144/https://www.federalreserve.gov/newsevents/pressreleases/monetary20200331a.htm) |
| 2020-04-29 | 周三 | April 28-29, 2020 | 例行 | 2:00 p.m. EDT | 盘中 | `FOMC` |  | [monetary20200429a](https://web.archive.org/web/20241231023200/https://www.federalreserve.gov/newsevents/pressreleases/monetary20200429a.htm) |
| 2020-06-10 | 周三 | June 9-10*, 2020 | 例行 | 2:00 p.m. EDT | 盘中 | `FOMC` |  | [monetary20200610a](https://web.archive.org/web/20241230173246/https://www.federalreserve.gov/newsevents/pressreleases/monetary20200610a.htm) |
| 2020-07-29 | 周三 | July 28-29, 2020 | 例行 | 2:00 p.m. EDT | 盘中 | `FOMC` |  | [monetary20200729a](https://web.archive.org/web/20250101182445/https://www.federalreserve.gov/newsevents/pressreleases/monetary20200729a.htm) |
| 2020-08-27 | 周四 | August 27 (notation vote), 2020 | 通讯表决(notation vote) | 9:10 a.m. EDT | 盘前 | `FOMC_NOTATION_OTHER` | 修订《长期目标与货币政策策略声明》(平均通胀目标);非利率决议;盘前(开盘前 20 分钟) | [monetary20200827a](https://web.archive.org/web/20241230173225/https://www.federalreserve.gov/newsevents/pressreleases/monetary20200827a.htm) |
| 2020-09-16 | 周三 | September 15-16*, 2020 | 例行 | 2:00 p.m. EDT | 盘中 | `FOMC` |  | [monetary20200916a](https://web.archive.org/web/20241230173449/https://www.federalreserve.gov/newsevents/pressreleases/monetary20200916a.htm) |
| 2020-11-05 | 周四 | November 4-5, 2020 | 例行 | 2:00 p.m. EST | 盘中 | `FOMC` |  | [monetary20201105a](https://web.archive.org/web/20241230173154/https://www.federalreserve.gov/newsevents/pressreleases/monetary20201105a.htm) |
| 2020-12-16 | 周三 | December 15-16*, 2020 | 例行 | 2:00 p.m. EST | 盘中 | `FOMC` |  | [monetary20201216a](https://web.archive.org/web/20241230132246/https://www.federalreserve.gov/newsevents/pressreleases/monetary20201216a.htm) |
| 2021-01-27 | 周三 | January 26-27, 2021 | 例行 | 2:00 p.m. EST | 盘中 | `FOMC` |  | [monetary20210127a](https://web.archive.org/web/20241230173151/https://www.federalreserve.gov/newsevents/pressreleases/monetary20210127a.htm) |
| 2021-03-17 | 周三 | March 16-17*, 2021 | 例行 | 2:00 p.m. EDT | 盘中 | `FOMC` |  | [monetary20210317a](https://web.archive.org/web/20241230191443/https://www.federalreserve.gov/newsevents/pressreleases/monetary20210317a.htm) |
| 2021-04-28 | 周三 | April 27-28, 2021 | 例行 | 2:00 p.m. EDT | 盘中 | `FOMC` |  | [monetary20210428a](https://web.archive.org/web/20241230173139/https://www.federalreserve.gov/newsevents/pressreleases/monetary20210428a.htm) |
| 2021-06-16 | 周三 | June 15-16*, 2021 | 例行 | 2:00 p.m. EDT | 盘中 | `FOMC` |  | [monetary20210616a](https://web.archive.org/web/20241231094908/https://www.federalreserve.gov/newsevents/pressreleases/monetary20210616a.htm) |
| 2021-07-28 | 周三 | July 27-28, 2021 | 例行 | 2:00 p.m. EDT | 盘中 | `FOMC` |  | [monetary20210728a](https://web.archive.org/web/20241231035632/https://www.federalreserve.gov/newsevents/pressreleases/monetary20210728a.htm) |
| 2021-09-22 | 周三 | September 21-22*, 2021 | 例行 | 2:00 p.m. EDT | 盘中 | `FOMC` |  | [monetary20210922a](https://web.archive.org/web/20241231045351/https://www.federalreserve.gov/newsevents/pressreleases/monetary20210922a.htm) |
| 2021-11-03 | 周三 | November 2-3, 2021 | 例行 | 2:00 p.m. EDT | 盘中 | `FOMC` |  | [monetary20211103a](https://web.archive.org/web/20241230202434/https://www.federalreserve.gov/newsevents/pressreleases/monetary20211103a.htm) |
| 2021-12-15 | 周三 | December 14-15*, 2021 | 例行 | 2:00 p.m. EST | 盘中 | `FOMC` |  | [monetary20211215a](https://web.archive.org/web/20241230201000/https://www.federalreserve.gov/newsevents/pressreleases/monetary20211215a.htm) |
| 2022-01-26 | 周三 | January 25-26, 2022 | 例行 | 2:00 p.m. EST | 盘中 | `FOMC` |  | [monetary20220126a](https://web.archive.org/web/20241230172347/https://www.federalreserve.gov/newsevents/pressreleases/monetary20220126a.htm) |
| 2022-03-16 | 周三 | March 15-16*, 2022 | 例行 | 2:00 p.m. EDT | 盘中 | `FOMC` |  | [monetary20220316a](https://web.archive.org/web/20241230174051/https://www.federalreserve.gov/newsevents/pressreleases/monetary20220316a.htm) |
| 2022-05-04 | 周三 | May 3-4, 2022 | 例行 | 2:00 p.m. EDT | 盘中 | `FOMC` |  | [monetary20220504a](https://web.archive.org/web/20241231041622/https://www.federalreserve.gov/newsevents/pressreleases/monetary20220504a.htm) |
| 2022-06-15 | 周三 | June 14-15*, 2022 | 例行 | 2:00 p.m. EDT | 盘中 | `FOMC` |  | [monetary20220615a](https://web.archive.org/web/20241230230524/https://www.federalreserve.gov/newsevents/pressreleases/monetary20220615a.htm) |
| 2022-07-27 | 周三 | July 26-27, 2022 | 例行 | 2:00 p.m. EDT | 盘中 | `FOMC` |  | [monetary20220727a](https://web.archive.org/web/20250101132215/https://www.federalreserve.gov/newsevents/pressreleases/monetary20220727a.htm) |
| 2022-09-21 | 周三 | September 20-21*, 2022 | 例行 | 2:00 p.m. EDT | 盘中 | `FOMC` |  | [monetary20220921a](https://web.archive.org/web/20241230172851/https://www.federalreserve.gov/newsevents/pressreleases/monetary20220921a.htm) |
| 2022-11-02 | 周三 | November 1-2, 2022 | 例行 | 2:00 p.m. EDT | 盘中 | `FOMC` |  | [monetary20221102a](https://web.archive.org/web/20250101114224/https://www.federalreserve.gov/newsevents/pressreleases/monetary20221102a.htm) |
| 2022-12-14 | 周三 | December 13-14*, 2022 | 例行 | 2:00 p.m. EST | 盘中 | `FOMC` |  | [monetary20221214a](https://web.archive.org/web/20241230142321/https://www.federalreserve.gov/newsevents/pressreleases/monetary20221214a.htm) |
| 2023-02-01 | 周三 | Jan/Feb 31-1, 2023 | 例行 | 2:00 p.m. EST | 盘中 | `FOMC` |  | [monetary20230201a](https://web.archive.org/web/20250101095037/https://www.federalreserve.gov/newsevents/pressreleases/monetary20230201a.htm) |
| 2023-03-22 | 周三 | March 21-22*, 2023 | 例行 | 2:00 p.m. EDT | 盘中 | `FOMC` |  | [monetary20230322a](https://web.archive.org/web/20241230141617/https://www.federalreserve.gov/newsevents/pressreleases/monetary20230322a.htm) |
| 2023-05-03 | 周三 | May 2-3, 2023 | 例行 | 2:00 p.m. EDT | 盘中 | `FOMC` |  | [monetary20230503a](https://web.archive.org/web/20241230141618/https://www.federalreserve.gov/newsevents/pressreleases/monetary20230503a.htm) |
| 2023-06-14 | 周三 | June 13-14*, 2023 | 例行 | 2:00 p.m. EDT | 盘中 | `FOMC` |  | [monetary20230614a](https://web.archive.org/web/20241230142122/https://www.federalreserve.gov/newsevents/pressreleases/monetary20230614a.htm) |

小计:例行 43 条(2018: 8,2019: 8,2020: 7,2021: 8,2022: 8,2023H1: 4);非例行/紧急利率决议 2 条(2020-03-03、2020-03-15);非利率决议的声明或新闻稿 5 条。合计 50 条。

## §2 提前收盘日(13:00 ET 收盘)

| 日期 | 星期 | 说明 | 收盘时间 | NYSE 来源 | Nasdaq 来源 |
|---|---|---|---|---|---|
| 2018-07-03 | 周二 | 独立日前一天 | 13:00 ET(期权 13:15) | [N18] 脚注「close early at 1:00 p.m. … Tuesday, July 3, 2018」 | [Q18] 1:00 p.m. |
| 2018-11-23 | 周五 | 感恩节次日 | 13:00 ET(期权 13:15) | [N18] 脚注「close early at 1:00 p.m. … Friday, November 23, 2018」 | [Q18] 1:00 p.m. |
| 2018-12-24 | 周一 | 圣诞前夜 | 13:00 ET(期权 13:15) | [N18] 脚注「close early at 1:00 p.m. … Monday, December 24, 2018」 | [Q18] 1:00 p.m. |
| 2019-07-03 | 周三 | 独立日前一天 | 13:00 ET(期权 13:15) | [N19] 脚注「close early at 1:00 p.m. … Wednesday, July 3, 2019」 | [Q19] 1:00 p.m. |
| 2019-11-29 | 周五 | 感恩节次日 | 13:00 ET(期权 13:15) | [N19] 脚注「close early at 1:00 p.m. … Friday, November 29, 2019」 | [Q19] 1:00 p.m. |
| 2019-12-24 | 周二 | 圣诞前夜 | 13:00 ET(期权 13:15) | [N19] 脚注「close early at 1:00 p.m. … Tuesday, December 24, 2019」 | [Q19] 1:00 p.m. |
| 2020-11-27 | 周五 | 感恩节次日 | 13:00 ET(期权 13:15) | [N20] 脚注「close early at 1:00 p.m. … Friday, November 27, 2020」 | [Q20] 1:00 p.m. |
| 2020-12-24 | 周四 | 圣诞前夜 | 13:00 ET(期权 13:15) | [N20] 脚注「close early at 1:00 p.m. … Thursday, December 24, 2020」 | [Q20] 1:00 p.m. |
| 2021-11-26 | 周五 | 感恩节次日 | 13:00 ET(期权 13:15) | [N21] 脚注「close early at 1:00 p.m. … Friday, November 26, 2021」 | [Q21] 1:00 p.m. |
| 2022-11-25 | 周五 | 感恩节次日 | 13:00 ET(期权 13:15) | [N22] 脚注「close early at 1:00 p.m. … Friday, November 25, 2022」 | [Q22] 1:00 p.m. |

共 10 条。**没有**半日市的几处(已在两家页面上确认该日期未被点名):

- 2020-07-02(周四):7-03 周五补休独立日,前一天全天交易。
- 2021-07-02(周五):7-05 周一补休,前一个交易日全天交易。
- 2021-12-23(周四):12-24 周五补休圣诞,前一天全天交易;2021 年没有圣诞前夜半日。
- 2022 年:7-04 是周一,7-01(周五)全天交易;12-26 周一补休圣诞,12-23(周五)全天交易。2022 年只有感恩节次日一个半日。
- 2023-07-03(周一)是半日市([N23] [Q23]),但在本文件范围(截至 2023-06-30)之外,未列入。

## §3 全天休市日

| 日期 | 星期 | 假日 | NYSE 来源 | Nasdaq 来源 |
|---|---|---|---|---|
| 2018-01-01 | 周一 | New Year's Day | [N18]「Monday, January 1」 | [Q18] Closed |
| 2018-01-15 | 周一 | Martin Luther King, Jr. Day | [N18]「Monday, January 15」 | [Q18] Closed |
| 2018-02-19 | 周一 | Washington's Birthday | [N18]「Monday, February 19」 | [Q18] Closed |
| 2018-03-30 | 周五 | Good Friday | [N18]「Friday, March 30」 | [Q18] Closed |
| 2018-05-28 | 周一 | Memorial Day | [N18]「Monday, May 28」 | [Q18] Closed |
| 2018-07-04 | 周三 | Independence Day | [N18]「Wednesday, July 4」 | [Q18] Closed |
| 2018-09-03 | 周一 | Labor Day | [N18]「Monday, September 3」 | [Q18] Closed |
| 2018-11-22 | 周四 | Thanksgiving Day | [N18]「Thursday, November 22」 | [Q18] Closed |
| 2018-12-05 | 周三 | National Day of Mourning (George H.W. Bush) — 特殊休市 | [ICE 新闻稿 2018-12-01](https://web.archive.org/web/20250108195503/https://ir.theice.com/press/news-details/2018/New-York-Stock-Exchange-to-Honor-President-George-H-W-Bush/default.aspx)(原文:NYSE Group markets「will be closed on Wednesday, December 5, 2018」) | 未核实(Nasdaq 日历快照 [Q18] 早于公告、之后的快照已翻到 2019;仅见二手报道) |
| 2018-12-25 | 周二 | Christmas | [N18]「Tuesday, December 25」 | [Q18] Closed |
| 2019-01-01 | 周二 | New Year's Day | [N19]「Tuesday, January 1」 | [Q19] Closed |
| 2019-01-21 | 周一 | Martin Luther King, Jr. Day | [N19]「Monday, January 21」 | [Q19] Closed |
| 2019-02-18 | 周一 | Washington's Birthday | [N19]「Monday, February 18」 | [Q19] Closed |
| 2019-04-19 | 周五 | Good Friday | [N19]「Friday, April 19」 | [Q19] Closed |
| 2019-05-27 | 周一 | Memorial Day | [N19]「Monday, May 27」 | [Q19] Closed |
| 2019-07-04 | 周四 | Independence Day | [N19]「Thursday, July 4」 | [Q19] Closed |
| 2019-09-02 | 周一 | Labor Day | [N19]「Monday, September 2」 | [Q19] Closed |
| 2019-11-28 | 周四 | Thanksgiving Day | [N19]「Thursday, November 28」 | [Q19] Closed |
| 2019-12-25 | 周三 | Christmas | [N19]「Wednesday, December 25」 | [Q19] Closed |
| 2020-01-01 | 周三 | New Year's Day | [N20]「Wednesday, January 1」 | [Q20] Closed |
| 2020-01-20 | 周一 | Martin Luther King, Jr. Day | [N20]「Monday, January 20」 | [Q20] Closed |
| 2020-02-17 | 周一 | Washington's Birthday | [N20]「Monday, February 17」 | [Q20] Closed |
| 2020-04-10 | 周五 | Good Friday | [N20]「Friday, April 10」 | [Q20] Closed |
| 2020-05-25 | 周一 | Memorial Day | [N20]「Monday, May 25」 | [Q20] Closed |
| 2020-07-03 | 周五 | Independence Day (observed) | [N20]「Friday, July 3」 | [Q20] Closed |
| 2020-09-07 | 周一 | Labor Day | [N20]「Monday, September 7」 | [Q20] Closed |
| 2020-11-26 | 周四 | Thanksgiving Day | [N20]「Thursday, November 26」 | [Q20] Closed |
| 2020-12-25 | 周五 | Christmas Day | [N20]「Friday, December 25」 | [Q20] Closed |
| 2021-01-01 | 周五 | New Year's Day | [N21]「Friday, January 1」 | [Q21] Closed |
| 2021-01-18 | 周一 | Martin Luther King, Jr. Day | [N21]「Monday, January 18」 | [Q21] Closed |
| 2021-02-15 | 周一 | Washington's Birthday | [N21]「Monday, February 15」 | [Q21] Closed |
| 2021-04-02 | 周五 | Good Friday | [N21]「Friday, April 2」 | [Q21] Closed |
| 2021-05-31 | 周一 | Memorial Day | [N21]「Monday, May 31」 | [Q21] Closed |
| 2021-07-05 | 周一 | Independence Day (observed) | [N21]「Monday, July 5」 | [Q21] Closed |
| 2021-09-06 | 周一 | Labor Day | [N21]「Monday, September 6」 | [Q21] Closed |
| 2021-11-25 | 周四 | Thanksgiving Day | [N21]「Thursday, November 25」 | [Q21] Closed |
| 2021-12-24 | 周五 | Christmas Day (observed) | [N21]「Friday, December 24」 | [Q21] Closed |
| 2022-01-17 | 周一 | Martin Luther King, Jr. Day | [N22]「Monday, January 17」 | [Q22] Closed |
| 2022-02-21 | 周一 | Washington's Birthday | [N22]「Monday, February 21」 | [Q22] Closed |
| 2022-04-15 | 周五 | Good Friday | [N22]「Friday, April 15」 | [Q22] Closed |
| 2022-05-30 | 周一 | Memorial Day | [N22]「Monday, May 30」 | [Q22] Closed |
| 2022-06-20 | 周一 | Juneteenth (observed) | [N22]「Monday, June 20」 | [Q22] Closed |
| 2022-07-04 | 周一 | Independence Day | [N22]「Monday, July 4」 | [Q22] Closed |
| 2022-09-05 | 周一 | Labor Day | [N22]「Monday, September 5」 | [Q22] Closed |
| 2022-11-24 | 周四 | Thanksgiving Day | [N22]「Thursday, November 24」 | [Q22] Closed |
| 2022-12-26 | 周一 | Christmas Day (observed) | [N22]「Monday, December 26」 | [Q22] Closed |
| 2023-01-02 | 周一 | New Year's Day (observed) | [N23]「Monday, January 2」 | [Q23] Closed |
| 2023-01-16 | 周一 | Martin Luther King, Jr. Day | [N23]「Monday, January 16」 | [Q23] Closed |
| 2023-02-20 | 周一 | Washington's Birthday | [N23]「Monday, February 20」 | [Q23] Closed |
| 2023-04-07 | 周五 | Good Friday | [N23]「Friday, April 7」 | [Q23] Closed |
| 2023-05-29 | 周一 | Memorial Day | [N23]「Monday, May 29」 | [Q23] Closed |
| 2023-06-19 | 周一 | Juneteenth | [N23]「Monday, June 19」 | [Q23] Closed |

共 52 条(2018: 10,2019: 9,2020: 9,2021: 9,2022: 9,2023H1: 6)。说明:

- 2022 年没有元旦休市:1 月 1 日是周六,按 NYSE Rule 7.2 不补休([N22] 表格为「—」并有脚注;[Q22] 无此行)。2021-12-31(周五)在两家日程上都没有列为休市或提前收盘(据此推断为正常交易日)。
- 2021 年没有六月节休市([N21] 2021 列为「—」;[Q21] 无此行);首次休市是 2022-06-20。
- 2018-12-05 见 §0 核实状态。

## §4 机器可读块

```python
# 利率决议声明日:43 次例行会议第二天 + 2020-03-03 紧急降息(盘中发布)。44 条。
FOMC = [
    '2018-01-31', '2018-03-21', '2018-05-02', '2018-06-13', '2018-08-01', '2018-09-26',
    '2018-11-08', '2018-12-19', '2019-01-30', '2019-03-20', '2019-05-01', '2019-06-19',
    '2019-07-31', '2019-09-18', '2019-10-30', '2019-12-11', '2020-01-29', '2020-03-03',
    '2020-04-29', '2020-06-10', '2020-07-29', '2020-09-16', '2020-11-05', '2020-12-16',
    '2021-01-27', '2021-03-17', '2021-04-28', '2021-06-16', '2021-07-28', '2021-09-22',
    '2021-11-03', '2021-12-15', '2022-01-26', '2022-03-16', '2022-05-04', '2022-06-15',
    '2022-07-27', '2022-09-21', '2022-11-02', '2022-12-14', '2023-02-01', '2023-03-22',
    '2023-05-03', '2023-06-14',
]

# 13:00 ET 提前收盘。10 条。
HALF = [
    '2018-07-03', '2018-11-23', '2018-12-24', '2019-07-03', '2019-11-29', '2019-12-24',
    '2020-11-27', '2020-12-24', '2021-11-26', '2022-11-25',
]

# 全天休市(工作日)。52 条。
HOLI = [
    '2018-01-01', '2018-01-15', '2018-02-19', '2018-03-30', '2018-05-28', '2018-07-04',
    '2018-09-03', '2018-11-22', '2018-12-05', '2018-12-25', '2019-01-01', '2019-01-21',
    '2019-02-18', '2019-04-19', '2019-05-27', '2019-07-04', '2019-09-02', '2019-11-28',
    '2019-12-25', '2020-01-01', '2020-01-20', '2020-02-17', '2020-04-10', '2020-05-25',
    '2020-07-03', '2020-09-07', '2020-11-26', '2020-12-25', '2021-01-01', '2021-01-18',
    '2021-02-15', '2021-04-02', '2021-05-31', '2021-07-05', '2021-09-06', '2021-11-25',
    '2021-12-24', '2022-01-17', '2022-02-21', '2022-04-15', '2022-05-30', '2022-06-20',
    '2022-07-04', '2022-09-05', '2022-11-24', '2022-12-26', '2023-01-02', '2023-01-16',
    '2023-02-20', '2023-04-07', '2023-05-29', '2023-06-19',
]

# 周日 / 休市时发布的紧急声明(2020-03-15 17:00 EDT)之后的第一个交易日。
FOMC_EMERGENCY_NEXT = [
    '2020-03-16',
]

# 以下两个列表不是利率决议,默认不在 FOMC 里,见 §0 口径决定 3。
# 页面标为 Statement 的非利率声明(2019-10-11 盘中 11:00;2020-03-23 盘前 8:00)。
FOMC_NONRATE_STATEMENT = [
    '2019-10-11', '2020-03-23',
]

# 通讯表决的新闻稿 / 策略声明(均为盘前)。
FOMC_NOTATION_OTHER = [
    '2020-03-19', '2020-03-31', '2020-08-27',
]

# 两种口径,二选一:
#   FOMC                     = 只含利率决议(本文件默认)。
#   FOMC_ALL_STATEMENT_DAYS  = 任务原话的字面口径:凡在交易日当天发布了 FOMC 声明的日子
#                              (多出 2019-10-11 与 2020-03-23 两天,均非利率决议)。
FOMC_ALL_STATEMENT_DAYS = sorted(FOMC + FOMC_NONRATE_STATEMENT)
```
