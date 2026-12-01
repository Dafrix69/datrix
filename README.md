# Datrix

面向 Interactive Brokers 的**交易纪律固化器**:把交易员事先定下的规矩变成代码去执行——开仓前必须有计划,持仓必须有出场,亏到线就停,事后逐条对账。它不找机会、不出信号、不做研究。现行规矩清单见 [纪律条目表](docs/discipline.md)。

大模型只负责把"买入 AAPL 100 股 limit 230,理由:回调到位"这样的中英混合指令翻译成结构化订单;限额、方向、账户、价差结构、时段、重复单与保护规则的校验全部由代码完成,通过校验的订单直接发到券商,实盘账户也一样。围绕开仓与持仓纪律,内置交易纪律守护、持仓追踪自动平仓、财报止盈、执行对账与只增交易记录。

[![ci](https://github.com/Dafrix69/IBKR-Assistant/actions/workflows/ci.yml/badge.svg)](https://github.com/Dafrix69/IBKR-Assistant/actions/workflows/ci.yml)

[![license: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)

> **分支**:`qt` 是主线,只有 Qt 6 / C++ 版(`native/`,见 [native/README.md](native/README.md))。Electron 版与 TypeScript 引擎已从这条线删掉;
> 它们留在 `main`(已发布的 0.5.x)与 `archive/electron-final-2026-10-22`(删之前最后一份本地改动),不再开发。

> 本仓库是软件实现,不构成任何投资建议。「发送」会立刻把订单发到券商,解析错误会真金白银成交,请先在模拟账户跑够回归再考虑实盘。

**使用者**从 [用户手册](docs/user-guide/README.md) 看起;每一版改了什么在 [更新记录](CHANGELOG.md);
发现安全问题请按 [SECURITY.md](SECURITY.md) 私下报告。

![交易指令](docs/screenshots/trade.png)

## 功能

每个功能的设计与规则在 [docs/features](docs/features/README.md),纪律条目总览在 [纪律条目表](docs/discipline.md)。

**交易纪律守护** 开仓前录入交易意图(止损价必填、单笔最坏亏损不超过净值 2%),程序发的股票开仓单没有意图直接拒绝,TWS 手动开的股票没补录意图 60 秒后自动在券商侧挂默认止损;止损只许收紧、不许放松;期权组合按意图自动盯出场;支持心跳、手机推送(Telegram / Pushover)与每日纪律报告。见 [交易纪律守护](docs/features/guard.md)。

**交易指令** 一句话下单:正股、期权、垂直价差、蝴蝶、铁鹰、条件单。SPX 蝴蝶行话(`1.8 挂15蝴蝶 15CM`)在本地解析,约 2 毫秒;其余交给大模型(Anthropic Claude 或任意 OpenAI 兼容端点),结构化输出之后由代码复校验。可以勾选多个账户,每个账户各发一份、各自校验。见 [交易指令](docs/features/instruction.md)、[双账户发单](docs/features/dual-account.md)。

**校验与熔断** 限额、方向、价差结构、账户、交易时段、重复单全部由代码逐条复算;通过校验的订单直接发到券商,没有「仅解析」模式、没有确认框,实盘账户也不单独拦。能拦住发单的是限额、保护规则和手动熔断(撤掉全部挂单、不再发新单,解除之前一直有效)。被拦下的单说明是谁拒的(模型、校验、引擎、券商)、为什么。真实账号不进提示词。

**保护规则 · 执行对账 · 风险预算** 接连止损、回撤过大、日内亏损到线、同一标的刚平仓时暂停新单,只挡新单、不挡平仓,到点自己解除,默认全关。重启或重连之后,引擎把券商侧的在途单与成交对回本地记录,两边都查不到的标「去向不明」,不替你作废。一单占账户权益太多时在意图阶段拒绝、发单阶段提醒。见 [保护规则](docs/features/protections.md)、[执行对账](docs/features/reconcile.md)、[单笔风险预算](docs/features/risk-budget.md)。

| 订单看板 | 交易记录 |
|---|---|
| ![订单看板](docs/screenshots/board.png) | ![交易记录](docs/screenshots/records.png) |

**订单看板 / 交易记录** 排队中的条件单、已提交订单、通知流;记录是只增的 SQLite(触发器禁止改删),状态、成交、佣金、盈亏按事件追加,可导出 JSON。

![持仓追踪](docs/screenshots/tracker.png)

**持仓追踪与财报止盈** 对持仓设止盈、止损、跟踪止损、利润回撤(可按浮盈分档、尾盘收紧),或只填标的目标价("SPX 到 7740 就走"),由引擎按各腿的波动率每秒换算成持仓该值的价;期权与组合还能填标的止损价("SPX 跌到 7700 就走"),只看标的现价。本机触发后按各腿买卖价平仓并逐秒追价,需要软件保持运行。标的止损也可选择 IBKR 原生条件单,由券商在常规时段按官方标的行情激活平仓,接受后关机仍有效;组合须填写平仓净价限价。止盈与条件止损使用同一 OCA 组。正股过财报可设按财报前收盘百分比止盈,覆盖盘后 / 夜盘 / 盘前。见 [持仓追踪](docs/features/tracker.md)、[财报止盈](docs/features/earnings-tp.md)、[到期日空头腿的指派提醒](docs/features/assignment-alert.md)。

**规则的输入(冻结展示)** 只为纪律规则与出场判定提供输入:期权墙 / GEX(追踪关键价位与入场助手读取)、SPX 日内剧本(预期波动区间与 B2 / B3 / R 状态)、蝴蝶测算与入场助手(按平值跨式建议翼宽、标出研究里不该开的情形)、重要事件日程(CPI / 非农 / FOMC 公布前提醒与应对)、价位提醒(期权墙 / 均线 / 整数关口 / 反复碰均线)、盘前清单(当日美东勾选核对)、顶栏宏观行情带与休市日历。见 [期权墙与价位提醒](docs/features/optionwall-alerts.md)、[SPX 日内剧本](docs/features/playbook.md)、[蝴蝶测算](docs/features/fly-plan.md)、[蝶式入场助手](docs/features/fly-entry-assist.md)、[重要事件](docs/features/events.md)、[盘前清单](docs/features/pretrade-checklist.md)。

**数据与安全** 交易库每天与升级之前自动备份,可以从界面恢复;配置或库坏了时给出恢复的路;没同意条款不能发单;发单超时报「结果未知」;日志落盘前脱敏,可以导出诊断信息;首次启动先看风险揭示与条款。见 [数据与配置的保险](docs/features/durability.md)、[日志脱敏与诊断信息](docs/features/diagnostics.md)、[条款同意](docs/features/consent.md)。

**底座与界面** TWS 连接检测与自动重连、账户与大模型配置、系统凭证库、新版本检查。界面是 Liquid Glass 风格,深浅色默认跟随系统,涨跌配色与玻璃透明度在「设置」里调。

## 它怎么工作

```
Datrix(Qt 6 / QML 界面)──stdio JSON-RPC──▶ 交易引擎 ibkr-engine(C++ 子进程)──▶ TWS / IB Gateway(127.0.0.1)
   发起方只有界面自己                         ├─ 解析:本地速记 → 大模型                ├─ 富途 OpenD(桥待真机联调)
   发单前先过条款同意                          ├─ 校验层 → 下单层                       └─ 公开数据源(指数、宏观)
                                              └─ append-only SQLite + 熔断文件
```

- 引擎与界面之间没有监听端口,只有 stdio。RPC 分三条道:本地读写即来即答,行情类读请求并发,下单类请求严格顺序。
- 没同意条款之前,发单、授权自动平仓、打开 Discord 跟单由界面进程拒绝。
- API Key 与富途解锁密码存系统凭证库(macOS Keychain / Windows 凭据管理器),不落配置文件。
- 引擎行为由 `native/spec/baseline/` 里的录制基线(96 步 RPC 回放)与 `native/tests/` 的 QtTest 钉着,全部离线。

## 安装

[Releases](https://github.com/Dafrix69/IBKR-Assistant/releases) 里现有的安装包是 Electron 版(0.5.x,`main` 分支)。Qt 版还没有安装包,
现在从源码编(见下一节)。

**运行前提**

1. IBKR 的 TWS 或 IB Gateway 已登录并打开 API(默认模拟账户端口 7497,实盘 7496)。建议先只用模拟账户。
2. 一个大模型 API Key:Anthropic,或任意 OpenAI 兼容端点。
3. 首次启动先读风险揭示与条款;之后按「交易指令」页上的就绪清单走:在「接入 → 大模型」填 Key,在「接入 → 账户」填上自己的账号,
   在「接入 → TWS」检测连接,在「设置」核对限额与开关。逐步的图文见 [用户手册 · 安装与首次配置](docs/user-guide/01-安装与首次配置.md)。

同一 IBKR 用户名在别处登录时,行情会跟着那边走,本机会拿不到 K 线;先在别处登出。

## 从源码运行

```bash
git clone https://github.com/Dafrix69/IBKR-Assistant.git datrix && cd datrix
brew install qtbase qtdeclarative qtwebsockets qtsvg qttools cmake ninja
cd native && cmake --preset mac-debug && cmake --build --preset mac-debug && ctest --preset mac-debug
```

编出来的应用在 `~/Library/Caches/IBKR-Assistant/native-build/mac-debug/app/` 下;它默认拉同一次编出来的 C++ 引擎,
配置用 `~/Library/Application Support/Datrix/settings.json`(第一次从仓库里的 `config/settings.json` 拷过去)。
出安装包:`native/tools/package_mac.sh`,见 [打包](docs/features/packaging.md)。VS Code 里怎么改、编、调,以及只看界面不连券商的几种开法,见 [native/README.md](native/README.md);
改代码的规矩在根目录的 [CLAUDE.md](CLAUDE.md)。

命令行也能用同一个引擎:`ibkr-engine selftest | validate | records | import-fills …`。

## 配置

`~/Library/Application Support/Datrix/settings.json`(第一次从仓库的 `config/settings.json`、旧目录里的或 `settings.example.json` 拷来,含账户映射,永不进仓库):

| 段 | 说明 |
|---|---|
| `limits` | 单笔名义金额、期权张数、市价单股数、最小置信度、价差滑点、重复单窗口 |
| `policies` | 触发价复核、休市市价单策略 |
| `protections` | 保护规则:止损护栏、回撤护栏、同标的冷却、日内亏损上限。默认全关,只挡新单、永不挡平仓,到点自己解除 |
| `risk_budget` | 单笔风险预算:按账户填权益,期权最坏亏损 / 股票名义金额占比超线时在订单上提醒,不拦单。默认关 |
| `connections` / `accounts` | TWS 端口与 client id;账户别名 → 真实账号,`is_paper` 标明纸面还是实盘(界面和双账户发单里按它标注)。账户可以在「接入 → 账户」里配;连接只能手改 |
| `market_holidays` / `early_close_days` / `market_calendar` | 临时休市写在这里;规则算得出来的假日由内置日历补上(`config_only` 退回只认配置) |
| `symbol_aliases` / `index_symbols` | 「苹果 → AAPL」这类别名;SPX 的交易所与交易类 |
| `prompt_version` | 提示词版本,`prompts/` 下按版本号只增不改,一行回滚;`latest` = 跟着软件带的最新一版走 |

每一段配置背后的规则写在对应的功能文档里,目录见 [docs/features](docs/features/README.md)。

出问题要现场:界面进程与引擎 stderr 都写进一份滚动日志 `main.log`(单份 4 MB;macOS 在 `~/Library/Logs/Datrix/`,Windows 在 `userData/logs/`),落盘前抹掉账号、密钥与用户名。路径在「关于」页;「关于 → 支持 → 导出诊断信息…」把它连同版本、引擎状态、脱敏后的配置收成一份可以直接发出去的文件。

## 仓库布局

| 目录 | 内容 |
|---|---|
| `native/` | Qt 6 / C++ 版:`engine/` 交易引擎、`shell/` 界面进程里不画界面的那一半、`app/` QML 界面、`spec/` 引擎与界面的契约类型和录制基线、`tests/` QtTest、`tools/` |
| `prompts/` | 提示词资产,按版本号只增不改 |
| `config/` | `settings.example.json` |
| `docs/` | `user-guide/` 用户手册、`legal/` 条款文本、`features/` 功能文档、`journal/` 事故记录、`briefs/` 与 `reports/` 历史文档、`screenshots/`、`release-checklist.md` |

## 状态

以下是 Electron 版时核对过的情况;C++ 引擎是照它逐模块搬的,**还没有在真机 TWS 上跑过**,真机上的每一条都要重新核对。

- IBKR 通道在模拟账户上真机核对过:连接、下单、状态与成交回报、佣金、撤单、熔断;托管蝴蝶止盈单的秒级原地改价、重启认领、成交落闩。
- 追价平仓(让价节奏、非托管平仓单改价、部分成交后改总量)目前只有离线测试,尚未在真机上核对。
- 执行对账(重启 / 重连后认领在途单)与保护规则(止损护栏、回撤护栏、同标的冷却、日内亏损上限)目前只有离线测试,尚未在真机上核对。
- 执行损耗、单笔风险预算、信号记录(2026-09-26 加的)目前只有离线测试;信号成绩单要攒够信号才有结论。
- 2026-09-27 做过一轮钱路径审计(下单校验、速记解析、持仓追踪与追价、托管单、回报落库、执行对账、保护规则、桌面端),
  修掉 30 多处会让一张单变成另一张单、或让持仓失去保护的问题,每处都有先红后绿的离线回归测试;
  改动后的规则写在各自的功能文档里(持仓追踪「熔断与已有的保护」「立即平仓」两节、交易指令、保护规则、执行对账、双账户)。
  这些改动同样只有离线测试,在模拟账户上核对过托管 / 立即平仓 / 熔断之后再上实盘。
- 2026-09-28 做了一轮商用准备(钱路径上几处只在异常时刻才暴露的漏洞、数据的备份与恢复、日志脱敏与诊断信息、
  条款确认、从界面配置账户、打包加固),做了什么、还差什么、哪些要你来定,见
  [docs/reports/commercial-readiness-2026-09-28.md](docs/reports/commercial-readiness-2026-09-28.md)。
  这些改动同样只有离线测试;打包相关的(Electron 41、熔断丝、签名版权限、安装器)要实际打一次包才验证得了。
- 富途 OpenD 通道:进程检测与端口探测可用;握手诊断、连接与下单在适配桥完成真机核对之前不可用;接口库 `futu-api` 不随安装包发出去。
- 安装包没有开发者证书:Windows 未签名,macOS 是 ad-hoc 签名。Developer ID 签名与公证的路已经接好
  (`dist:mac:signed`、CI 的 Secrets),证书到手之前发出去的仍是 ad-hoc 包。

## 许可证

[MIT](LICENSE)。可以自由使用、修改、再分发(包括商用),保留版权与许可声明即可。软件按"原样"提供,不附带任何担保;
用它下单产生的盈亏与风险由使用者自己承担。应用首次启动时展示的风险揭示、使用条款与隐私说明在 [docs/legal](docs/legal)
(草稿,未经律师审阅)。

依赖各自沿用原来的许可证,不因本项目改变:Qt 6(LGPL-3.0,动态链接)、SQLite(公有领域,`native/third_party/sqlite3`)。
