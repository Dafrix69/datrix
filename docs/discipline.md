# 纪律条目表

**程序只拦得住它自己发的单。** 在 TWS 里手动下的单,Datrix 只能事后补救(挂默认止损、记违规、推送)。
D1、D6–D10 这几条「拒」要真的管住开仓,开仓就得从 Datrix 走。

| # | 规矩 | 现在的级别 | 实现 | 现状 |
|---|---|---|---|---|
| D1 | 开仓前写下意图,止损价必填 | 程序单:拒;手动单:60 秒后挂默认止损 | [guard](features/guard.md) | 默认关,无界面,纸面未验收 |
| D2 | 单笔最坏亏损不超过净值 2% | 意图阶段拒;发单阶段只提醒 | [guard](features/guard.md) / [risk-budget](features/risk-budget.md) | 默认关 |
| D3 | 股票仓位必须有券商侧止损 | 自动挂(GTC STP) | [guard](features/guard.md) + [持仓追踪托管](features/tracker.md) | 默认关 |
| D4 | 止损只许收紧、不许放松 | 改松了下一轮改回去 | [guard](features/guard.md) | 默认关 |
| D5 | 期权组合按计划出场(止盈/止损倍数、到点平、标的止损线) | 自动平 | [guard](features/guard.md) + [持仓追踪](features/tracker.md) | 默认关 |
| D6 | 当日亏到线就不再开新仓 | 拒新单(只对程序单) | [protections.daily_loss](features/protections.md) | 默认关 |
| D7 | 接连止损后暂停 | 拒新单 | [protections.stoploss_guard](features/protections.md) | 默认关 |
| D8 | 回撤过大后暂停 | 拒新单 | [protections.max_drawdown](features/protections.md) | 默认关 |
| D9 | 刚平掉的标的不立刻再进 | 拒新单 | [protections.cooldown](features/protections.md) | 默认关 |
| D10 | 单笔名义金额、张数、重复单上限 | 拒 | [校验层 limits](features/instruction.md) | 开着 |
| D11 | 重大数据公布前知情 | 只提醒 | [events](features/events.md) | 开着 |
| D12 | 研究里说不该开的蝶不开 | 只提醒 | [fly-entry-assist](features/fly-entry-assist.md) | 开着 |
| D13 | 到期日空头腿不被动指派 | 只提醒 | [assignment-alert](features/assignment-alert.md) | 开着 |
| D14 | 过财报的正股到价就走 | 自动平 | [earnings-tp](features/earnings-tp.md) | 未在真机触发过 |
| D15 | 开仓前过一遍清单 | 只记当天勾选 | [pretrade-checklist](features/pretrade-checklist.md) | 开着 |
| D16 | 守护掉线要知道 | 心跳 + 手机推送 | [guard](features/guard.md) | 默认关 |
| D17 | 每天对一次账 | 每日纪律报告 | [guard](features/guard.md) | 默认关 |
| D18 | 出事能一键停 | 熔断 | [killswitch](features/instruction.md) | 开着 |
