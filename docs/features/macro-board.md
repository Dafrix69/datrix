# 顶栏宏观行情带

顶栏下面常驻七格行情。每一格显示标的本身的价:连着 TWS 时读 IBKR 的流式行情,读不到的格子退到公开数据源。
RPC 是 `macro.board`(读道、低优先级),形状在 `contract/macro.ts`。清单写死在 `engine-ts/src/macro.ts` 的 `MACRO_SYMBOLS`,界面不能注入别的代码。

## 七格

| 格 | 公开源代码 | TWS 合约 | 界面标注 |
|---|---|---|---|
| 标普500 | `^GSPC` | `IND:SPX@CBOE` | SPX |
| 纳指100 | `^NDX` | `IND:NDX@NASDAQ` | NDX |
| VIX | `^VIX` | `IND:VIX@CBOE` | VIX |
| 美债10Y | `^TNX` | `IND:TNX@CBOE`,乘 0.1 | TNX |
| 纽约金 | `GC=F` | `CONTFUT:GC@COMEX`(连续期货) | COMEX GC |
| 布油 | `BZ=F` | `CONTFUT:BZ@NYMEX`(布伦特连续期货) | 布伦特 BZ |
| 比特币 | `BTC-USD` | `CRYPTO:BTC`(PAXOS 现货,免订阅) | PAXOS |

**不用 ETF 替身。** SPY / QQQ / GLD / BNO / IBIT 的价位和标的差一个量级,VIXY 有展期损耗,TLT 与收益率反向;
用户看到一个和标的无关的数却没有任何提示,比空着更糟。TNX 在 TWS 与 Cboe 上按 10 倍报价(48.06 = 4.806%),这两条路乘 0.1;Yahoo 直接给百分数,不乘。涨跌幅是比值,都不乘。

## 取数

**TWS 那一路**(`BrokerRouter.streamQuotes`):

- 第一次用到时按前缀解析合约并确认;确认失败缓存为不可用,断开重连之前不再重试。
- 订阅之后,有新订阅等 1.5 秒,否则等 150 毫秒;价取 `last`,没有就取 `marketPrice`,涨跌幅对 `close` 计算。
- 取不到价的格子(没有这档行情权限、指数盘前没有报价)留给公开源。
- 这一路出任何错误,这一轮就当没有流式报价:七格全部退到公开源,`macro.board` 本身不报错。
- 富途没有这些市场,见到带前缀的代码一律跳过,七格都走公开源。

**公开源**:

- Yahoo 的日线接口(`query1.finance.yahoo.com/v8/finance/chart/…?interval=1d&range=5d`),超时 6 秒;价取 `regularMarketPrice`,
  涨跌幅对 `chartPreviousClose`(没有时用 `previousClose`)计算。
- Yahoo 失败时,标普、纳指、VIX、美债 10Y 退到 Cboe 的延迟行情(`cdn.cboe.com/api/global/delayed_quotes/…`),这一格标注 "Cboe"。
- 纽约金、布油、比特币没有备用源,取不到就给空值和一句原因。
- HTTP 错误或返回的不是 JSON,报一句人话。

**缓存。** 这一轮有任何一格拿到流式报价时缓存 10 秒,否则 60 秒;`force` 不用缓存。过期但不超过 10 分钟的格子先给旧值,
后台单飞去取新值;从没取到过、超过 10 分钟或 `force` 的才同步等,逐格依次取。同步取失败时给旧值并标"旧"。
速记解析用的 `publicIndexPrice` 共用这份缓存(键带 `cboe:` 前缀),SPX / NDX / VIX / RUT 先取 Cboe、缓存 30 秒。

## 补充格

七格之外再加三格,**只走公开源**:罗素 2000(`^RUT`,排在纳指后面)、VIX 9 日(`^VIX9D`)与 VIX 1 日(`^VIX1D`,两格排在 VIX 后面)。
三格 VIX 并排放,是为了看短端期限结构:短端高过 30 天那一格,说明市场在为眼前的事件付溢价。只摆数,不判断、不提醒。

- **单独一个方法 `macro.extras`**(读道、低优先级,入参同 `macro.board` 的 `force`),清单写死在 `engine/analysis/macro` 的 `extraSymbols`。
  不并进 `MACRO_SYMBOLS`:那七格的取数次序、缓存与流式混合的口径由一份对照原模块录下来的基线逐字符钉着,往清单里加格子等于换掉整份基线。
- **不订 TWS 行情。** 这三条指数在 TWS 上的合约写法没有在真机上核对过;合约确认失败或超时会拖慢七格的首轮流式报价,所以先不接。
  要接的话在纸面账户上确认 `IND:VIX9D@CBOE`、`IND:VIX1D@CBOE`、`IND:RUT@RUSSELL` 取得到价之后再加,那时也要重估行情线路的占用。
- 取数与七格的公开源那一路相同(Yahoo 的日线接口,同一份缓存、同样「旧值先给、后台去取」),**缓存固定一分钟**,连着券商也不加快:
  公开源本身不是秒级的。没有 Cboe 备用源(只验证过 Yahoo 给得出这三条),取不到就给空值和一句原因。
- **不给涨跌幅。** 公开源那一路拿回包里的 `chartPreviousClose` 当基准,而请求的是 5 天的窗口(`range=5d`):那个数是窗口之前那一天的收盘,不是昨收,
  算出来的是「比五个交易日前」的涨跌。补充格没有 TWS 那一路可以盖住它,所以 `change_pct` 一律给空,界面只摆数。
  **七格退到公开源时用的是同一个基准,有同样的偏差**(连着 TWS、有流式报价时不受影响);那七格的口径由基线钉着,这里没有动。
- 三格一起发起再逐个等:公开源不通又没有缓存时,这个方法最多占读道的一个槽位一个时限(6 秒)。
- 同一个键别的路也在用(速记解析取 `^RUT`),缓存里那一格是共享的:补充格拷一份再写自己的名字、`public_only` 与 `after`,不往共享的那一格上写。
- 界面:`after` 是排在哪一格后面(那一格不在时排到最后);这三格没有绿点,小字标「公开源」,提示里写明可能是延迟行情、没有接 TWS。
  界面一分钟问一次,与连没连券商无关;这个方法答不上来(老引擎、这一轮失败)时七格照常,只是没有这三格。
- 不新增外部域名:Yahoo 已经在隐私说明里。

**当前状态**:只有离线测试(假取数器、假引擎)与预览引擎下的截图检查;`macro.extras` 的处理器本身只登记进了方法清单与道表的基线,没有单独的处理器测试;公开源对这三个代码给得出数,是开发时手工查的一次,没有自动化的在线测试。

## 界面(`store/macro.ts`、`shell/MacroStrip.tsx`)

- 应用启动就开始轮询,与当前在哪一页无关:连着券商时 2 秒一次,否则 60 秒一次,同一时刻只有一个请求在途。
- 流式的格子在数值后面画一个绿点;标注非空时显示小字标注(Cboe 救回来的格子只有 "Cboe" 没有绿点);旧值显示「旧」;涨跌用着色文字加三角。
- 本次开机攒到 3 个不同的读数之后多一根迷你走势(最多 90 个点,只在内存里)。
- 七格都没有值时整条收起。

## 代码与测试

`engine-ts/src/macro.ts`、`rpc/handlers/market.ts`、`broker.ts` 的 `streamQuotes`;界面 `store/macro.ts`、`shell/MacroStrip.tsx`。

测试:`unit-side.spec.ts` 的 `macro`(不用 ETF 替身、TNX 换算、流式与公开源混合、单格失败、Cboe 备用、旧值保留、单飞刷新)、
`tst_macro` 的 `extras*`(三格的次序与标记、一分钟缓存与 `force`、不借用也不改写共享缓存里的名字)、`tst_macro_store` 的 `extras*`(并进七格的位置、方法缺席时七格照常)、
`market-rpc.spec.ts` 的 `macro.board`(全流式、券商抛错时退到公开源、没连券商、`force`)、`golden-brokerpure.spec.ts`(合约前缀解析)、
`desktop-consent.spec.ts`(Yahoo 与 Cboe 的域名写进了隐私说明)。
