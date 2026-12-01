#include "shell/checklist_rules.h"

namespace ibkr::shell::checklist {

using namespace Qt::StringLiterals;

namespace {

QJsonObject item(const QString& id, const QString& text) { return {{u"id"_s, id}, {u"text"_s, text}}; }
QJsonObject section(const QString& id, const QString& title, const QJsonArray& items) { return {{u"id"_s, id}, {u"title"_s, title}, {u"items"_s, items}}; }

}  // namespace

QJsonArray sections() {
    static const QJsonArray all{
        section(u"every"_s, u"每一笔之前"_s,
                {
                    item(u"every.regime"_s, u"今天是什么环境:趋势日还是震荡日,有没有重大事件,波动率高还是低。"_s),
                    item(u"every.exit"_s, u"最大亏损与退出条件已经写定,仓位由可承受的亏损倒推。"_s),
                    item(u"every.edge"_s, u"市场已经定价了多大的波动,自己凭什么认为它错了。说不出来就不做。"_s),
                    item(u"every.kind"_s, u"这一笔属于哪一类策略,已经记下来,复盘按类统计。"_s),
                    item(u"every.total"_s, u"期权与小盘股同一天都有仓位时,按「会一起亏」算过总风险。"_s),
                }),
        section(u"spx-pre"_s, u"SPX 开盘前"_s,
                {
                    item(u"spx-pre.calendar"_s, u"当日数据与事件日程:波动集中在哪个时点。"_s),
                    item(u"spx-pre.straddle"_s, u"当日平值跨式给出的隐含波幅,作为当天判断的基准。"_s),
                    item(u"spx-pre.term"_s, u"VIX 与短端期限结构:短端高于长端,说明市场在为眼前的事件付溢价。"_s),
                    item(u"spx-pre.levels"_s, u"期货的隔夜区间、前日高低点与收盘价。"_s),
                    item(u"spx-pre.gamma"_s, u"Gamma 环境与大持仓行权价:只当地形,判断偏钉住还是偏加速,不判断方向。"_s),
                }),
        section(u"spx-day"_s, u"SPX 盘中"_s,
                {
                    item(u"spx-day.realized"_s, u"实际已走的幅度对比隐含波幅:已经走完大部分时,继续追的赔率变差。"_s),
                    item(u"spx-day.breadth"_s, u"市场广度与权重股:指数涨而多数股票跌,这种上涨不稳。"_s),
                    item(u"spx-day.cross"_s, u"美债收益率、美元、信用利差与股市的方向一致还是背离。"_s),
                    item(u"spx-day.clock"_s, u"所处时段:开盘与收盘前一小时成交最集中,午间流动性薄。"_s),
                    item(u"spx-day.gap"_s, u"高开或低开之后,正常时段的资金接不接力。"_s),
                }),
        section(u"spx-opt"_s, u"期权本身"_s,
                {
                    item(u"spx-opt.theta"_s, u"时间价值全天加速流失:买方方向对了但走得慢,照样亏。"_s),
                    item(u"spx-opt.gamma"_s, u"临近行权价时,指数动几个点,期权价格可以翻倍或归零。"_s),
                    item(u"spx-opt.crush"_s, u"事件公布后隐含波动率回落:公布前买入,方向对了也可能被吃掉利润。"_s),
                    item(u"spx-opt.tail"_s, u"卖方的最大亏损已经用价差结构限定住。"_s),
                    item(u"spx-opt.wall"_s, u"期权墙在大资金面前会失效;那里若是负 gamma,穿过去之后是加速。"_s),
                }),
        section(u"small-float"_s, u"小盘股:筹码与稀释"_s,
                {
                    item(u"small-float.float"_s, u"流通盘大小:流通股越少,同样的资金推动越大。"_s),
                    item(u"small-float.short"_s, u"做空比例与借券成本。"_s),
                    item(u"small-float.lockup"_s, u"机构与内部人持股、解禁日期。"_s),
                    item(u"small-float.cash"_s, u"现金还能撑几个季度:不够就必然要融资。"_s),
                    item(u"small-float.shelf"_s, u"有没有生效的储架注册与按市价发行计划:有,股价一涨公司就可能卖股票。"_s),
                    item(u"small-float.converts"_s, u"认股权证与可转债的行权价、转股价:这些价位附近有抛压。"_s),
                }),
        section(u"small-trade"_s, u"小盘股:流动性与环境"_s,
                {
                    item(u"small-trade.spread"_s, u"日均成交额与买卖价差:能做多大仓位,进出要付多少成本。"_s),
                    item(u"small-trade.rvol"_s, u"相对成交量:今天的量是平时的几倍。"_s),
                    item(u"small-trade.news"_s, u"盘前的成交量与消息的质量:无消息、成交稀疏的盘前异动参考性低。"_s),
                    item(u"small-trade.halt"_s, u"短时间涨跌过大会暂停交易,复牌可能跳空,止损单保护不了。"_s),
                    item(u"small-trade.overnight"_s, u"隔夜仓位按「止损不生效」来定大小:增发公告与财报都在盘后发布。"_s),
                    item(u"small-trade.peers"_s, u"小盘指数、行业 ETF 与同类股的走势。"_s),
                    item(u"small-trade.rates"_s, u"利率预期:未盈利的科技股对利率敏感。"_s),
                    item(u"small-trade.index"_s, u"大盘涨不代表小盘涨:市值加权指数由少数巨头主导。"_s),
                }),
    };
    return all;
}

QString scopeNote() {
    return u"这些条目是一般性的市场机制与惯例,不是拿自己的数据检验过的结论,所以不带数字阈值。"
           u"清单只让你逐条过一遍:不挡单、不发单,也不改任何提醒;勾选只记今天(美东日期),记在本机。"_s;
}

QStringList knownIds() {
    static const QStringList ids = [] {
        QStringList out;
        const QJsonArray all = sections();
        for (const QJsonValue& s : all)
            for (const QJsonValue& i : s.toObject().value("items"_L1).toArray()) out << i.toObject().value("id"_L1).toString();
        return out;
    }();
    return ids;
}

QStringList decode(const QString& raw) {
    const QStringList parts = raw.split(u',', Qt::SkipEmptyParts);
    QStringList out;
    for (const QString& id : knownIds())
        if (parts.contains(id)) out << id;
    return out;
}

QString encode(const QStringList& done) { return decode(done.join(u',')).join(u','); }

QStringList toggled(const QStringList& done, const QString& id, bool on) {
    if (!knownIds().contains(id)) return done;
    QStringList next = done;
    next.removeAll(id);
    if (on) next << id;
    return decode(next.join(u','));
}

QJsonObject model(const QString& etDate, const QStringList& done) {
    const auto progress = [](int n, int total) { return u"%1 / %2"_s.arg(n).arg(total); };
    QJsonArray out;
    int doneAll = 0, totalAll = 0;
    const QJsonArray all = sections();
    for (const QJsonValue& sv : all) {
        const QJsonObject s = sv.toObject();
        QJsonArray items;
        int n = 0;
        const QJsonArray src = s.value("items"_L1).toArray();
        for (const QJsonValue& iv : src) {
            QJsonObject i = iv.toObject();
            const bool on = done.contains(i.value("id"_L1).toString());
            if (on) ++n;
            i.insert(u"done"_s, on);
            items.append(i);
        }
        doneAll += n;
        totalAll += int(src.size());
        out.append(QJsonObject{{u"id"_s, s.value("id"_L1)},
                               {u"title"_s, s.value("title"_L1)},
                               {u"progress"_s, progress(n, int(src.size()))},
                               {u"done"_s, n},
                               {u"total"_s, int(src.size())},
                               {u"items"_s, items}});
    }
    return {{u"date"_s, etDate},
            {u"dateText"_s, etDate.isEmpty() ? QString() : u"美东 %1"_s.arg(etDate)},
            {u"progress"_s, progress(doneAll, totalAll)},
            {u"done"_s, doneAll},
            {u"total"_s, totalAll},
            {u"scope"_s, scopeNote()},
            {u"sections"_s, out}};
}

}  // namespace ibkr::shell::checklist
