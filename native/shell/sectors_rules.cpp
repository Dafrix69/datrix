#include "shell/sectors_rules.h"

#include "shell/alert_rules.h"
#include "shell/jsvalue.h"
#include "shell/order_rules.h"
#include "shell/playbook_format.h"
#include "shell/records_rules.h"
#include "shell/trade_rules.h"

#include <QDateTime>

#include <algorithm>
#include <cmath>

namespace ibkr::shell::sectors {

using namespace Qt::StringLiterals;

namespace {

QString S(const QJsonValue& v) { return jsString(v); }
bool T(const QJsonValue& v) { return jsTruthy(v); }
double N(const QJsonValue& v) { return jsNumber(v); }
bool has(const QJsonValue& v) { return !v.isNull() && !v.isUndefined(); }
QJsonArray arr(const QJsonValue& v) { return v.isArray() ? v.toArray() : QJsonArray{}; }
/// typeof v === 'number' && Number.isFinite(v)
bool finiteNum(const QJsonValue& v) { return v.isDouble() && std::isfinite(v.toDouble()); }
/// a ?? b(null / undefined 才换)
QJsonValue orElse(const QJsonValue& a, const QJsonValue& b) { return has(a) ? a : b; }

const QString kGexAssumption = u"假设做市商多看涨、空看跌"_s;
const QString kGexAssumptionHint =
    u"净 gamma 的正负建立在「做市商持有看涨、卖出看跌」这个假设上:真实持仓没人看得到,假设反过来结论也反过来。它只用来判断波动会被压住还是放大,不判断方向。"_s;

QString pad2(int n) { return QString::number(n).rightJustified(2, u'0'); }

/// fmtSigned(v, 2):+1.23% / -0.40% / 0.00%
QString fmtSigned(double v) { return (v > 0 ? u"+"_s : QString()) + jsToFixed(v, 2) + u"%"_s; }

QJsonObject findBy(const QJsonValue& list, const QString& key, const QString& value) {
    for (const QJsonValue& v : arr(list))
        if (v[key].toString() == value) return v.toObject();
    return {};
}

/// DeltaBar(value, scale 5):以 0 为中心、±5% 封顶;{ dir: up / down / "", pct: 半边的百分比 }
QJsonObject deltaBar(double value) {
    const double frac = std::max(-1.0, std::min(1.0, value / 5));
    const double half = std::abs(frac) * 50;
    return {{u"dir"_s, half > 0 ? (frac > 0 ? u"up"_s : u"down"_s) : QString()}, {u"pct"_s, half}};
}

// ---- 价位条 ------------------------------------------------------------------------------------
QJsonObject levelsModel(const PageInput& in, const QJsonObject& watch, const QJsonValue& spot, bool computing) {
    const QJsonArray levels = arr(watch.value("levels"_L1));
    const QString recalc = computing ? u"计算中…"_s : u"重算墙"_s;
    if (levels.isEmpty()) {
        QJsonObject pending{{u"kind"_s, u"pending"_s}, {u"computing"_s, computing}, {u"id"_s, watch.value("id"_L1)}};
        pending[u"text"_s] = u"正在算价位…"_s;
        if (!computing)
            pending[u"tip"_s] = u"引擎在后台按轮次算价位(期权链请求很贵),连着券商、在开盘前后的时段内才做"_s;
        return pending;
    }
    const QJsonObject touch = in.alerts.value("touchConfig"_L1).toObject();
    QJsonArray meta;
    const double step = N(watch.value("step"_L1));
    meta.append(QJsonObject{{u"step"_s, true}, {u"text"_s, u"整数关口步长"_s}, {u"value"_s, step > 0 ? jsNumberToString(step) : u"自动"_s}, {u"stepValue"_s, step > 0 ? step : 0}});
    if (T(watch.value("expiry"_L1))) meta.append(QJsonObject{{u"text"_s, u"到期 "_s + S(watch.value("expiry"_L1))}});
    const QJsonValue wall = watch.value("wall"_L1);
    if (T(wall)) {
        meta.append(QJsonObject{{u"text"_s, u"%1 · %2"_s.arg(playbook::gexText(wall.toObject()), kGexAssumption)}, {u"title"_s, kGexAssumptionHint}});
        if (T(wall[u"max_pain"_s])) meta.append(QJsonObject{{u"text"_s, u"最大痛点 "_s + S(wall[u"max_pain"_s][u"strike"_s])}});
        if (has(wall[u"pc_ratio_oi"_s])) meta.append(QJsonObject{{u"text"_s, u"P/C "_s + S(wall[u"pc_ratio_oi"_s])}});
        if (wall[u"spot_source"_s] == u"parity"_s)
            meta.append(QJsonObject{{u"text"_s, u"现价由期权链反推"_s},
                                    {u"title"_s, u"券商未提供现价,此处由期权链的看跌看涨平价反推;报价不干净时引擎会拒绝计算,而非给出错价。"_s}});
    }
    if ((T(wall) && has(wall[u"days_to_expiry"_s]) ? N(wall[u"days_to_expiry"_s]) : 99) <= 1) meta.append(QJsonObject{{u"text"_s, u"当天到期:OI 是隔夜存量,以成交墙为准"_s}});
    if (T(touch.value("enabled"_L1))) {
        QList<double> periods;
        for (const QJsonValue& p : arr(touch.value("periods"_L1))) periods << N(p);
        for (const QJsonValue& l : arr(watch.value("touch"_L1)[u"lines"_s])) {
            const QJsonArray eps = arr(l[u"episodes"_s]);
            if (!periods.contains(N(l[u"period"_s])) || eps.size() < 2) continue;
            QStringList spans;
            for (const QJsonValue& e : eps) {
                const QString a = S(e[u"start"_s]), b = S(e[u"end"_s]);
                spans << (a == b ? a.mid(5) : u"%1~%2"_s.arg(a.mid(5), b.mid(5)));
            }
            meta.append(QJsonObject{{u"text"_s, u"MA%1 近 %2 日碰过 %3 次"_s.arg(S(l[u"period"_s]), S(touch.value("window_days"_L1))).arg(eps.size())},
                                    {u"title"_s, u"近 %1 个交易日碰过 %2 日线的几段:%3。连着几天贴着线算一段;碰出第 %4 段时提醒"_s.arg(S(touch.value("window_days"_L1)), S(l[u"period"_s]), spans.join(u"、"_s),
                                                                                                          S(touch.value("min_touches"_L1)))}});
        }
    }
    meta.append(QJsonObject{{u"button"_s, recalc}, {u"loading"_s, computing}});
    return {{u"kind"_s, u"list"_s}, {u"id"_s, watch.value("id"_L1)}, {u"computing"_s, computing}, {u"levels"_s, levels},
            {u"spot"_s, has(watch.value("last_price"_L1)) ? watch.value("last_price"_L1) : spot}, {u"meta"_s, meta},
            {u"error"_s, QString()}};
}

// ---- 一行 --------------------------------------------------------------------------------------
QJsonObject rowModel(const PageInput& in, const QString& sectorId, const QJsonObject& stock) {
    const QString symbol = S(stock.value("symbol"_L1));
    const QJsonObject quote = in.quotes.value(symbol).toObject();
    const QJsonObject watch = findBy(in.alerts.value("watches"_L1), u"symbol"_s, symbol);
    const bool priceOn = !watch.isEmpty();
    const QJsonValue last = quote.value("last"_L1);
    const QJsonValue changePct = quote.value("change_pct"_L1);
    QJsonArray busyIds;
    for (const QJsonValue& id : arr(in.alerts.value("busy"_L1))) busyIds.append(id);
    const bool computing = priceOn && busyIds.contains(watch.value("id"_L1));
    const QString busy = in.busy.value(symbol).toString();
    // 行内只放核心竞争点;公司名进悬停提示
    const QString reason = S(orElse(stock.value("reason"_L1), QJsonValue(u""_s)));
    const QString core = has(stock.value("reason"_L1)) && reason != u"手动添加" ? reason : QString();
    const QString company = T(stock.value("company"_L1)) ? S(stock.value("company"_L1)) : QString();
    QStringList tipParts;
    if (!company.isEmpty()) tipParts << company;
    if (!core.isEmpty()) tipParts << core;
    QJsonObject row{{u"symbol"_s, symbol}, {u"sector"_s, sectorId}, {u"focus"_s, in.focusSymbol == symbol},
                    {u"sub"_s, !core.isEmpty() ? core : company}, {u"subTip"_s, tipParts.join(u'\n')}};
    const QString tag = jsTrim(T(stock.value("tag"_L1)) ? S(stock.value("tag"_L1)) : QString());
    row[u"tag"_s] = QJsonObject{{u"text"_s, !tag.isEmpty() ? tag : u"＋标签"_s}, {u"value"_s, tag}, {u"none"_s, tag.isEmpty()},
                                {u"editing"_s, in.editingTag == symbol && (in.editingSector.isEmpty() || in.editingSector == sectorId)},
                                {u"tip"_s, !tag.isEmpty() ? u"业务标签:%1(点击修改)"_s.arg(tag) : u"加一个业务标签(如 芯片 / 数据中心)"_s}};
    // 现价
    if (finiteNum(last)) row[u"price"_s] = QJsonObject{{u"kind"_s, u"num"_s}, {u"text"_s, fmtPrice(last)}, {u"delayed"_s, false}};
    else row[u"price"_s] = QJsonObject{{u"kind"_s, u"none"_s}, {u"text"_s, u"—"_s}};
    // 涨跌
    if (finiteNum(changePct)) {
        const double c = changePct.toDouble();
        row[u"chg"_s] = QJsonObject{{u"text"_s, fmtSigned(c)}, {u"tone"_s, c > 0 ? u"pos"_s : c < 0 ? u"neg"_s : QString()}, {u"bar"_s, deltaBar(c)}};
    } else {
        row[u"chg"_s] = QJsonValue::Null;
    }
    row[u"priceOn"_s] = priceOn;
    row[u"priceBusy"_s] = busy == u"price";
    row[u"priceTip"_s] = u"盯这只的期权墙 / 均线 / 整数关口,穿越时弹窗提醒;开着才会去算价位"_s;
    row[u"levels"_s] = priceOn ? QJsonValue(levelsModel(in, watch, last, computing)) : QJsonValue(QJsonValue::Null);
    return row;
}

}  // namespace

QString fmtPrice(const QJsonValue& v) {
    if (!finiteNum(v)) return u"—"_s;
    const double x = v.toDouble();
    const int digits = std::abs(x) >= 1 ? 2 : 4;
    // toLocaleString('en-US', { min 2, max digits }):先按最多位数舍入,再把多出来的尾零去到只剩两位
    QString s = jsToFixed(std::abs(x), digits);
    if (digits == 4)
        while (s.endsWith(u'0') && s.size() - s.indexOf(u'.') - 1 > 2) s.chop(1);
    const qsizetype dot = s.indexOf(u'.');
    QString intPart = s.left(dot);
    for (qsizetype i = intPart.size() - 3; i > 0; i -= 3) intPart.insert(i, u',');
    return (x < 0 && s.toDouble() != 0 ? u"-"_s : QString()) + intPart + s.mid(dot);
}

QString fmtWhen(double ms, double nowMs, const QTimeZone& zone) {
    if (!std::isfinite(ms) || ms <= 0) return u"—"_s;
    const QDateTime d = QDateTime::fromMSecsSinceEpoch(qint64(ms), zone);
    const QDateTime now = QDateTime::fromMSecsSinceEpoch(qint64(nowMs), zone);
    if (d.date() == now.date()) return u"%1:%2:%3"_s.arg(pad2(d.time().hour()), pad2(d.time().minute()), pad2(d.time().second()));
    return u"%1-%2 %3:%4"_s.arg(pad2(d.date().month()), pad2(d.date().day()), pad2(d.time().hour()), pad2(d.time().minute()));
}

std::optional<double> toMs(const QJsonValue& v, const QTimeZone& zone) {
    if (!has(v) || v == QJsonValue(u""_s)) return std::nullopt;
    if (v.isDouble()) return v.toDouble() > 1e12 ? v.toDouble() : v.toDouble() * 1000;
    const double t = jsDateParse(S(v), zone);
    if (std::isnan(t)) return std::nullopt;
    return t;
}

// { monitor, sectors: [{ id, name, title, count, pickLabel, picking, empty, rows, meta }] , empty, windowMin,
//   anomalyFeed: [{ at, text }], priceFeed, priceSub, popupOn, soundOn,
//   conditions: null | { rvol, burst, window, spike, day, cooldown, marketAdjust, marketWarn, labels... }, crossConfirm, touch: null | {...} }
QJsonObject pageModel(const PageInput& in) {
    QJsonObject page;
    QJsonArray cards;
    for (const QJsonValue& sv : in.sectors) {
        const QJsonObject s = sv.toObject();
        const QString id = S(s.value("id"_L1));
        const QJsonArray stocks = arr(s.value("stocks"_L1));
        QJsonArray rows;
        for (const QJsonValue& st : stocks) rows.append(rowModel(in, id, st.toObject()));
        cards.append(QJsonObject{
            {u"id"_s, id}, {u"name"_s, S(s.value("name"_L1))},
            {u"title"_s, u"%1(%2)"_s.arg(S(s.value("name"_L1))).arg(stocks.size())},
            {u"empty"_s, stocks.isEmpty()}, {u"rows"_s, rows},
            {u"meta"_s, QJsonObject{{u"text"_s, u"更新于 %1"_s.arg(orders::fmtTimeShort(s.value("updated_at"_L1), in.nowMs, in.zone))},
                                    {u"title"_s, records::fmtTime(s.value("updated_at"_L1), in.zone)}}},
        });
    }
    page[u"sectors"_s] = cards;
    // 最近价位触发:有流水用流水,没有就把各盯单落库的事件拼起来
    const QJsonArray watches = arr(in.alerts.value("watches"_L1));
    QJsonArray history = arr(in.alerts.value("feed"_L1));
    if (history.isEmpty())
        for (const QJsonValue& w : watches)
            for (const QJsonValue& e : arr(w[u"events"_s])) {
                QJsonObject x = e.toObject();
                x[u"symbol"_s] = w[u"symbol"_s];
                history.append(x);
            }
    QJsonArray price;
    for (qsizetype i = 0; i < std::min<qsizetype>(30, history.size()); ++i) {
        const QJsonValue e = history[i];
        price.append(QJsonObject{{u"at"_s, T(e[u"at"_s]) ? fmtWhen(N(e[u"at"_s]) * 1000, in.nowMs, in.zone) : u"—"_s},
                                 {u"text"_s, u"%1 %2"_s.arg(T(e[u"symbol"_s]) ? S(e[u"symbol"_s]) : QString(), T(e[u"text"_s]) ? S(e[u"text"_s]) : QString())}});
    }
    page[u"priceFeed"_s] = price;
    page[u"priceSub"_s] = u"%1 只在盯价位 · %2"_s.arg(watches.size()).arg(S(in.alerts.value("lastCheck"_L1)));
    page[u"popupOn"_s] = in.popupOn;
    page[u"soundOn"_s] = in.soundOn;
    page[u"crossConfirm"_s] = in.alerts.value("crossConfirm"_L1) == u"bar_close"_s;
    const QJsonValue touch = in.alerts.value("touchConfig"_L1);
    if (T(touch)) {
        const double n = N(touch[u"window_days"_s]);
        QJsonArray periods;
        static const QList<int> known{5, 10, 20, 30, 50, 60, 120, 200, 250};
        for (const QJsonValue& p : arr(touch[u"periods"_s])) periods.append(known.contains(int(N(p))) && N(p) == std::floor(N(p)) ? S(p) + u" 日"_s : S(p));
        page[u"touch"_s] = QJsonObject{
            {u"enabled"_s, T(touch[u"enabled"_s])}, {u"periods"_s, periods}, {u"periodValues"_s, touch[u"periods"_s]},
            {u"window"_s, touch[u"window_days"_s]}, {u"minTouches"_s, touch[u"min_touches"_s]}, {u"band"_s, touch[u"band_pct"_s]}, {u"most"_s, std::ceil(n / 2)},
            {u"touchesSub"_s, u"%1 个交易日里第 %2 段触碰时报;再碰出新的一段会再报一次"_s.arg(S(touch[u"window_days"_s]), S(touch[u"min_touches"_s]))},
            {u"hint"_s, u"连着几天贴着线走只算一次;两段之间至少隔一天没碰,所以 %1 个交易日里最多分出 %2 段。改完自动保存,各股的底账在接下来几分钟里按新口径重算。"_s.arg(
                            S(touch[u"window_days"_s]), jsNumberToString(std::ceil(n / 2)))},
        };
    } else {
        page[u"touch"_s] = QJsonValue::Null;
    }
    return page;
}

namespace {

void feedTexts(QStringList& t, const QJsonValue& items, const QString& empty) {
    const QJsonArray a = items.toArray();
    if (a.isEmpty()) t << empty;
    for (const QJsonValue& i : a) t << i[u"at"_s].toString() << i[u"text"_s].toString();
}

}  // namespace

QStringList pageTexts(const QJsonObject& page) {
    QStringList t{u"股票池"_s, u"刷新行情"_s, u"新建板块"_s, u"股票池与价位提醒的关系"_s};
    const QJsonArray sectors = page[u"sectors"_s].toArray();
    if (sectors.isEmpty()) t << u"还没有板块。输入一个主题试试,比如「AI 算力」。"_s;
    for (const QJsonValue& s : sectors) {
        t << s[u"title"_s].toString() << u"删除"_s;
        if (s[u"empty"_s].toBool()) {
            t << u"还没有成分股:在下面手动添加。加进来的股默认盯价位。"_s;
        } else {
            t << u"现价"_s << u"涨跌"_s << u"价位"_s;
            for (const QJsonValue& r : s[u"rows"_s].toArray()) {
                t << r[u"symbol"_s].toString();
                if (!r[u"sub"_s].toString().isEmpty()) t << r[u"sub"_s].toString();
                if (!r[u"tag"_s][u"editing"_s].toBool()) t << r[u"tag"_s][u"text"_s].toString();
                const QJsonObject price = r[u"price"_s].toObject();
                t << price[u"text"_s].toString();
                t << (r[u"chg"_s].isObject() ? r[u"chg"_s][u"text"_s].toString() : u"—"_s);
                t << u"移除"_s;
                if (r[u"levels"_s].isObject()) {
                    const QJsonObject lv = r[u"levels"_s].toObject();
                    if (lv[u"kind"_s] == u"pending"_s) {
                        t << lv[u"text"_s].toString() << u"立刻算"_s;
                    } else {
                        for (const QJsonValue& m : lv[u"meta"_s].toArray()) {
                            if (m[u"step"_s].toBool()) t << m[u"text"_s].toString() << m[u"value"_s].toString();
                            else if (m.toObject().contains(u"button"_s)) t << m[u"button"_s].toString();
                            else t << m[u"text"_s].toString();
                        }
                    }
                }
            }
            t << s[u"meta"_s][u"text"_s].toString();
        }
        t << u"添加"_s;
    }
    t << u"最近价位触发"_s << QString::number(page[u"priceFeed"_s].toArray().size()) << page[u"priceSub"_s].toString() << u"价位从哪来、什么时候报"_s;
    feedTexts(t, page[u"priceFeed"_s], u"还没有价位触发记录。"_s);
    t << u"提醒方式"_s << u"弹窗提醒"_s << u"屏幕右上角的置顶小窗,不抢键盘焦点;关掉则退回系统通知"_s << u"试弹"_s << u"提示音"_s
      << u"上穿升调,下破降调,反复碰均线响两下"_s << u"试听"_s;
    t << u"价位穿越"_s << u"穿越要等 1 分钟收盘确认"_s << u"关:两次取价(10 秒一次)之间跨过价位就报。开:跨过的那一分钟收完,最后一笔价还在价位另一侧才报"_s
      << u"开着时提醒会晚几十秒(等那一分钟走完),换来的是不报收回去的假突破。反复碰均线不受这个开关影响。"_s;
    t << u"反复碰均线"_s;
    if (!page[u"touch"_s].isObject()) {
        t << u"设置还没读到。"_s;
    } else {
        const QJsonObject c = page[u"touch"_s].toObject();
        t << u"短期内反复碰同一条均线时提醒"_s << u"只在常规时段判;同一段触碰只报一次,和同一条均线的穿越并成一条"_s << u"看哪几条日均线"_s
          << u"最多 6 条;价位条上画的是 20 / 60 / 120 / 200"_s;
        for (const QJsonValue& p : c[u"periods"_s].toArray()) t << p.toString();
        t << u"「短期内」:最近几个交易日"_s << u"含今天"_s << u"第几次碰到开始报"_s << c[u"touchesSub"_s].toString() << u"离均线多近算碰到(%)"_s
          << u"那天的最高 / 最低价进到均线上下这个范围以内;盘中看现价,两轮之间跨过去也算"_s << c[u"hint"_s].toString();
    }
    return t;
}

}  // namespace ibkr::shell::sectors
