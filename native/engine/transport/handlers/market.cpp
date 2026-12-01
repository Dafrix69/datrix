#include "transport/handlers/market.h"

#include "analysis/econ_calendar.h"
#include "analysis/fly_entry_assist.h"
#include "analysis/macro.h"
#include "domain/config.h"
#include "domain/terrain_log.h"
#include <QFileInfo>
#include "domain/models.h"
#include "domain/positions.h"
#include "execution/broker_pricing.h"
#include "orchestrate/services/market_data.h"
#include "orchestrate/services/svc_util.h"
#include "transport/handlers/handlers2_support.h"
#include "transport/params.h"
#include "util/jsobj.h"
#include "util/jsvalue.h"

#include <QDate>
#include <QDateTime>
#include <QSet>

#include <algorithm>

#include <cmath>

using namespace Qt::StringLiterals;

namespace ibkr::rpc {

using util::OJson;
namespace js = util::js;

namespace {

QString feedName(const std::optional<execution::BarsFeed>& feed) {
    if (!feed) return u"unknown"_s;
    switch (*feed) {
    case execution::BarsFeed::Live: return u"live"_s;
    case execution::BarsFeed::Delayed: return u"delayed"_s;
    case execution::BarsFeed::Unknown: break;
    }
    return u"unknown"_s;
}

/// SessionBar[] → analyze 要的松记录
OJson rowsOf(const execution::TaggedBars& bars) {
    OJson rows = js::array();
    for (const execution::SessionBar& b : bars.bars) {
        rows.items.append(js::object({{u"time"_s, js::S(b.time)}, {u"open"_s, js::N(b.open)}, {u"high"_s, js::N(b.high)}, {u"low"_s, js::N(b.low)},
                                      {u"close"_s, js::N(b.close)}, {u"volume"_s, js::N(b.volume)}}));
    }
    return rows;
}

}  // namespace

MethodTable MarketHandlers::methods() {
    return contractTable({
        {u"options.wall"_s, [this](OJson p) { return optionsWall(std::move(p)); }},
        {u"options.entry_context"_s, [this](OJson) { return entryContext(); }},
        {u"options.entry_assist"_s, [this](OJson) { return entryAssist(); }},
        {u"options.fly_plan"_s, [this](OJson p) { return optionsFlyPlan(std::move(p)); }},
        {u"options.iv_recorder"_s, syncImpl([this](const OJson&) { return ports_.ivRecorder().status(); })},
        {u"options.iv_recorder_set"_s,
         syncImpl([this](const OJson& p) { return ports_.ivRecorder().setEnabled(js::truthy(js::prop(&p, u"enabled"_s))); })},
        {u"options.spot"_s, [this](OJson p) { return optionsSpot(std::move(p)); }},
        {u"options.terrain"_s, syncImpl([this](const OJson& p) {
            domain::TerrainLog log(QFileInfo(settings().db_path).absolutePath() + u"/terrain"_s);
            const auto date = p.get(u"date"_s);
            int rejected = 0;
            QList<OJson> records;
            if (date && !date->s.isEmpty()) {
                try { records = log.read(date->s, &rejected); }
                catch (...) { throw util::RpcError(-32602, u"无法读取地形日期:请使用 YYYY-MM-DD 并检查文件权限"_s); }
            }
            return js::object({{u"dates"_s, js::strings(log.dates())}, {u"records"_s, js::array(records)}, {u"rejected_records"_s, js::N(rejected)}});
        })},
        {u"options.playbook"_s, syncImpl([this](const OJson&) { return ports_.playbook().snapshot(); })},
        {u"options.playbook_set"_s,
         syncImpl([this](const OJson& p) { return ports_.playbook().setEnabled(js::truthy(js::prop(&p, u"enabled"_s))); })},
        {u"macro.board"_s, [this](OJson p) { return macroBoardMethod(std::move(p)); }},
        {u"macro.extras"_s, [this](OJson p) { return macroExtrasMethod(std::move(p)); }},
    });
}

// ---- 期权墙 ----------------------------------------------------------
util::Task<OJson> MarketHandlers::optionsWall(OJson params) {
    const QString symbol = symbolOrRaise(params);
    const QString expiryText = util::jsTrim(js::strOr(js::prop(&params, u"expiry"_s), QString()));
    const std::optional<QString> expiry = expiryText.isEmpty() ? std::nullopt : std::optional<QString>(expiryText);
    const OJson* widthRaw = js::prop(&params, u"width"_s);
    const double width = std::trunc(js::nullish(widthRaw) ? 10.0 : js::num(widthRaw));  // Math.trunc(Number(width ?? 10)):NaN 原样
    co_return co_await ports_.market().wallFor(symbol, expiry, width);
}

util::Task<OJson> MarketHandlers::entryContext() {
    OJson out = js::object();
    for (const QString& symbol : {u"SPX"_s, u"SPY"_s}) {
        try {
            const auto data = co_await ports_.market().paBars(symbol, u"1m"_s, true, false, false);
            out.set(symbol, js::object({{u"bars"_s, rowsOf(data.bars)}, {u"feed"_s, js::S(feedName(data.feed))},
                {u"asked_at"_s, js::N(data.askedAt)}, {u"cached"_s, js::B(data.cached)},
                {u"proxy"_s, js::B(data.bars.proxy.has_value())}}));
        } catch (...) {
            out.set(symbol, js::object({{u"error"_s, js::S(orchestrate::errMessage(std::current_exception()))}}));
        }
    }
    out.set(u"at"_s, js::N(QDateTime::currentMSecsSinceEpoch()));
    co_return out;
}

// ---- 蝶式入场助手 ----------------------------------------------------
// 四样输入各自 try:一样拿不到只少那一条建议,不让整个回执报错。纯规则在 analysis/fly_entry_assist。
namespace {
/// 每边取多少档行权价:和交易指令页墙条(shell/wall_store 的 kWidth)一样,缓存键才对得上
constexpr double kAssistWallWidth = 15;
double clockMinutes(const QString& hhmm) {
    const QStringList p = hhmm.split(u':');
    return p.size() == 2 ? p[0].toInt() * 60 + p[1].toInt() : 0;
}
analysis::flyentry::Config assistConfig(const contract::FlyEntryAssistConfig& c) {
    analysis::flyentry::Config out;
    out.enabled = c.enabled;
    out.width_mult = c.width_mult;
    out.width_floor_mult = c.width_floor_mult;
    out.prior_drop_pct = c.prior_drop_pct;
    out.prior_drop_after_min = clockMinutes(c.prior_drop_after_et);
    out.thursday_before_min = clockMinutes(c.thursday_before_et);
    out.spx_put_wall_straddle_mult = c.spx_put_wall_straddle_mult;
    out.spy_put_wall_pct = c.spy_put_wall_pct;
    out.late_entry_min = clockMinutes(c.late_entry_et);
    return out;
}
std::optional<double> finiteNum(const OJson* v) {
    if (!js::isNum(v) || !std::isfinite(v->n)) return std::nullopt;
    return v->n;
}
}  // namespace

util::Task<OJson> MarketHandlers::entryAssist() {
    namespace fe = analysis::flyentry;
    const fe::Config cfg = assistConfig(settings().fly_entry_assist);
    const domain::EtNow now = domain::nowEt();
    const QString todayCompact = QString(now.date).remove(u'-');
    fe::Input in;
    in.etMinutes = now.minutes;
    in.weekday = QDate::fromString(now.date, Qt::ISODate).dayOfWeek();
    if (!cfg.enabled) {
        OJson off = fe::evaluate(cfg, in);
        off.set(u"at"_s, js::N(now.epochMs));
        co_return off;
    }

    // 平值跨式:复用日内剧本「当前剩余」那一格(call + put 的中间价,围着那一刻的现价,5 分钟一格)
    try {
        const OJson snap = ports_.playbook().snapshot();
        const OJson* cur = js::path(&snap, {u"bands"_s, u"current"_s});
        const std::optional<double> call = finiteNum(js::prop(cur, u"call"_s)), put = finiteNum(js::prop(cur, u"put"_s));
        if (call && put && *call + *put > 0) {
            in.straddle = *call + *put;
            in.straddleAt = finiteNum(js::prop(cur, u"at"_s));
            in.straddleStrike = finiteNum(js::prop(cur, u"strike"_s));
        } else if (!js::truthy(js::prop(&snap, u"enabled"_s))) {
            in.straddleNote = u"日内剧本关着(跨式由它每 5 分钟取一次)"_s;
        } else if (const QString idle = js::strOr(js::prop(&snap, u"idle_reason"_s), QString()); !idle.isEmpty()) {
            in.straddleNote = u"日内剧本没在取价:"_s + idle;
        } else {
            in.straddleNote = u"日内剧本还没取到当前区间的跨式"_s;
        }
    } catch (...) {
        in.straddleNote = orchestrate::errMessage(std::current_exception());
    }

    // 昨日官方收盘对前日收盘:日线(10 分钟缓存),只认日期严格早于今天的两根
    try {
        const QList<OJson> bars = co_await ports_.market().dailyHistory(u"SPX"_s, double(orchestrate::MarketDataService::kHistSpanDays));
        QList<std::pair<QString, double>> closes;
        for (const OJson& b : bars) {
            const OJson* d = js::prop(&b, u"date"_s);
            const OJson* v = js::nullish(d) ? js::prop(&b, u"time"_s) : d;
            const QString day = js::nullish(v) ? QString() : js::str(v).left(10);
            const std::optional<double> close = finiteNum(js::prop(&b, u"close"_s));
            if (day.size() == 10 && day < now.date && close && *close > 0) closes.append({day, *close});
        }
        std::sort(closes.begin(), closes.end(), [](const auto& a, const auto& b) { return a.first < b.first; });
        if (closes.size() >= 2) {
            in.priorClose = closes[closes.size() - 1].second;
            in.priorDate = closes[closes.size() - 1].first;
            in.prevClose = closes[closes.size() - 2].second;
            in.prevDate = closes[closes.size() - 2].first;
        } else {
            in.priorNote = u"日线不够两根"_s;
        }
    } catch (...) {
        in.priorNote = orchestrate::errMessage(std::current_exception());
    }

    // 两条当天到期的 put 墙:和交易指令页的墙条同样的参数(最近到期、每边 15 档),命中引擎 60 秒的缓存;到期不是今天就当没有
    const auto wall = [&](const QString& symbol, std::optional<double>* spot, std::optional<double>* putWall, std::optional<double>* windowLow, bool* thinned,
                          QString* note) -> util::Task<> {
        try {
            const OJson w = co_await ports_.market().wallFor(symbol, std::nullopt, kAssistWallWidth);
            const QString expiry = QString(js::strOr(js::prop(&w, u"expiry"_s), QString())).remove(u'-');
            if (expiry != todayCompact) {
                *note = u"%1 最近的到期日是 %2,不是今天"_s.arg(symbol, expiry.isEmpty() ? u"?"_s : expiry);
                co_return;
            }
            *spot = finiteNum(js::prop(&w, u"spot"_s));
            *putWall = finiteNum(js::prop(js::prop(&w, u"put_wall"_s), u"strike"_s));
            const OJson* coverage = js::prop(&w, u"coverage"_s);
            *windowLow = finiteNum(js::prop(coverage, u"lower"_s));
            *thinned = js::truthy(js::prop(coverage, u"thinned"_s));
            if (!*putWall) *note = u"%1 当天到期的链上现货下方没有持仓量"_s.arg(symbol);
        } catch (...) {
            *note = u"%1 的期权链取不到:%2"_s.arg(symbol, orchestrate::errMessage(std::current_exception()));
        }
    };
    co_await wall(u"SPX"_s, &in.spxSpot, &in.spxPutWall, &in.spxWindowLow, &in.spxThinned, &in.spxWallNote);
    co_await wall(u"SPY"_s, &in.spySpot, &in.spyPutWall, &in.spyWindowLow, &in.spyThinned, &in.spyWallNote);

    // FOMC 会议纪要日:内置日程里今天(美东)有一条就算;再看重要事件那一份合成清单(内置 + 日历源 + 自定义,缓存命中就不拉),
    // 日历源临时改期、用户自己记的也认。事件功能关着或最低星级调到 5 时清单里没有它,内置那一份照样判
    for (const analysis::econ_calendar::Release& r : analysis::econ_calendar::builtinReleases()) {
        if (r.kind == u"fomc_minutes" && r.date == now.date) in.fomcMinutesToday = true;
    }
    try {
        const OJson ev = co_await ports_.events().list(false);
        const OJson* list = js::prop(&ev, u"events"_s);
        if (js::isArr(list)) {
            for (const OJson& e : list->items) {
                if (js::strOr(js::prop(&e, u"kind"_s), QString()) == u"fomc_minutes" && js::strOr(js::prop(&e, u"date_et"_s), QString()) == now.date) in.fomcMinutesToday = true;
            }
        } else {
            in.eventsNote = u"事件表没有清单"_s;
        }
    } catch (...) {
        in.eventsNote = orchestrate::errMessage(std::current_exception());
    }

    OJson out = fe::evaluate(cfg, in);
    out.set(u"at"_s, js::N(now.epochMs));
    co_return out;
}

// ---- 蝴蝶测算 --------------------------------------------------------
util::Task<OJson> MarketHandlers::optionsFlyPlan(OJson params) {
    QString symbol = util::jsTrim(js::strOr(js::prop(&params, u"symbol"_s), u"SPX"_s)).toUpper();
    if (symbol.isEmpty()) symbol = u"SPX"_s;
    if (!symbolMatches(symbol)) throw util::RpcError(-32602, u"标的代码不合法:'%1'"_s.arg(js::str(js::prop(&params, u"symbol"_s))));
    OJson planParams = params;
    planParams.set(u"symbol"_s, js::S(symbol));
    co_return co_await ports_.flyPlanner().planFor(std::move(planParams));
}

util::Task<OJson> MarketHandlers::optionsSpot(OJson params) {
    QString symbol = util::jsTrim(js::strOr(js::prop(&params, u"symbol"_s), u"SPX"_s)).toUpper();
    if (symbol.isEmpty()) symbol = u"SPX"_s;
    if (!symbolMatches(symbol) || !settings().indexConfig(symbol)) {
        throw util::RpcError(-32602, u"实时现价只给配置里的指数,'%1' 不是。"_s.arg(js::str(js::prop(&params, u"symbol"_s))));
    }
    co_return co_await ports_.flyPlanner().spotFor(symbol);
}

// ---- 宏观行情带(公开数据,只读展示,不参与定价)-----------------------
util::Task<OJson> MarketHandlers::macroBoardMethod(OJson params) {
    analysis::macro::BoardOptions options;
    options.force = js::truthy(js::prop(&params, u"force"_s));
    options.fetcher = ports_.market().macroFetcher();
    const std::shared_ptr<HandlerRouter> routerLive = liveRouter(ports_);
    if (!routerLive) co_return co_await analysis::macro::macroBoard(std::move(options));
    // macroBoard 的 router 面是同步的,所以异步的 streamQuotes 在这里先取好再交给它;抛错当成"这一轮没有流式报价"
    OJson quotes = js::object();
    try {
        quotes = co_await routerLive->streamQuotes(analysis::macro::liveTickers());
    } catch (...) {
        quotes = js::object();
    }
    options.streamQuotes = [quotes](const QStringList&) { return quotes; };
    co_return co_await analysis::macro::macroBoard(std::move(options));
}

// 行情带的补充格(VIX 9 日 / VIX 1 日 / 罗素 2000):只走公开源,不碰券商
util::Task<OJson> MarketHandlers::macroExtrasMethod(OJson params) {
    analysis::macro::ExtrasOptions options;
    options.force = js::truthy(js::prop(&params, u"force"_s));
    options.fetcher = ports_.market().macroFetcher();
    co_return co_await analysis::macro::macroExtras(std::move(options));
}

}  // namespace ibkr::rpc
