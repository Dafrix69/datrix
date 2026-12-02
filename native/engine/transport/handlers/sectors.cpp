#include "transport/handlers/sectors.h"

#include "domain/models.h"
#include "orchestrate/services/svc_util.h"
#include "parsing/providers.h"
#include "transport/handlers/handlers2_support.h"
#include "transport/params.h"
#include "util/jsobj.h"
#include "util/jsvalue.h"
#include "util/zod.h"

#include <algorithm>
#include <QDateTime>
#include <QTimeZone>

using namespace Qt::StringLiterals;

namespace ibkr::rpc {

using util::OJson;
namespace js = util::js;
namespace models = domain::models;

namespace {

/// PoolService.POOL_DEFAULTS:新股进池子时两个开关都开
orchestrate::PoolWatchPatch poolDefaults() {
    orchestrate::PoolWatchPatch patch;
    patch.price = orchestrate::PoolService::kDefaultPrice;
    patch.anomaly = orchestrate::PoolService::kDefaultAnomaly;
    return patch;
}

/// (sector["stocks"] ?? []).map(s => String(s["symbol"] ?? ""))
QStringList memberSymbols(const OJson& sector) {
    QStringList out;
    const OJson* stocks = js::prop(&sector, u"stocks"_s);
    if (stocks && stocks->type == OJson::Array)
        for (const OJson& s : stocks->items) out << js::strOr(js::prop(&s, u"symbol"_s), QString());
    return out;
}

QStringList skippedOf(const OJson& watch) {
    QStringList out;
    if (const OJson* skipped = js::prop(&watch, u"skipped"_s); skipped && skipped->type == OJson::Array)
        for (const OJson& s : skipped->items) out << js::str(&s);
    return out;
}

}  // namespace

MethodTable SectorsHandlers::methods() {
    return contractTable({
        {u"sectors.list"_s, syncImpl([this](const OJson&) { return sectorsList(); })},
        {u"sectors.add"_s, syncImpl([this](const OJson& p) { return sectorsAdd(p); })},
        {u"sectors.delete"_s, syncImpl([this](const OJson& p) { return sectorsDelete(p); })},
        {u"sectors.quotes"_s, [this](OJson) { return sectorsQuotes(); }},
        {u"sectors.add_stock"_s, syncImpl([this](const OJson& p) { return sectorsAddStock(p); })},
        {u"sectors.remove_stock"_s, syncImpl([this](const OJson& p) { return sectorsRemoveStock(p); })},
        {u"sectors.set_tag"_s, syncImpl([this](const OJson& p) { return sectorsSetTag(p); })},
        {u"pool.set_watch"_s, syncImpl([this](const OJson& p) { return poolSetWatch(p); })},
    });
}

/// 改完再读一遍当回执。调用它的地方,从确认板块还在到这里之间都没有 await(不会被别的请求插队),刚改过的行一定在。
OJson SectorsHandlers::reread(const QString& sectorId) {
    const std::optional<OJson> sector = ports_.store().getSector(sectorId);
    if (!sector) throw util::RpcError(-32602, u"板块不存在:%1"_s.arg(sectorId));
    return *sector;
}

// ---- 自定义板块 + AI 选股 ---------------------------------------------
OJson SectorsHandlers::sectorsList() {
    ports_.pool().ensureMigrated();
    OJson sectors = js::array();
    for (const OJson& s : ports_.store().listSectors()) sectors.items.append(s);
    return js::object({{u"sectors"_s, sectors}});
}

OJson SectorsHandlers::sectorsAdd(const OJson& params) {
    OJson sector;
    try {
        sector = ports_.store().addSector(js::strOr(js::prop(&params, u"name"_s), QString()));
    } catch (...) {
        throw util::RpcError(-32602, orchestrate::errMessage(std::current_exception()));
    }
    const OJson detail = js::object({{u"name"_s, js::copyOrNull(js::prop(&sector, u"name"_s))}});
    ports_.store().audit(u"ui"_s, u"sector_add"_s, &detail);
    return js::object({{u"sector"_s, sector}});
}

OJson SectorsHandlers::sectorsDelete(const OJson& params) {
    // 迁移排在改池子**之前**:旧库还没迁移过时,刚被删掉的成分股在迁移眼里正好是
    // "有开关却不在任何板块"的孤儿,会被并回「自选」——用户看到的是"删掉的股跑到自选里去了"
    ports_.pool().ensureMigrated();
    const QString sectorId = util::jsTrim(js::strOr(js::prop(&params, u"id"_s), QString()));
    // 先把成分股记下来:板块没了,这些股要是不在别的板块里,身上的两个开关也该一起收掉
    const std::optional<OJson> sector = ports_.store().getSector(sectorId);
    if (!sector || !ports_.store().deleteSector(sectorId)) throw util::RpcError(-32602, u"板块不存在:%1"_s.arg(sectorId));
    const QStringList dropped = ports_.pool().dropWatches(memberSymbols(*sector));
    const OJson detail = js::object({{u"id"_s, js::S(sectorId)}});
    ports_.store().audit(u"ui"_s, u"sector_delete"_s, &detail);
    return js::object({{u"deleted"_s, js::S(sectorId)}, {u"dropped"_s, js::strings(dropped)}});
}

OJson SectorsHandlers::sectorsAddStock(const OJson& params) {
    const QString sectorId = util::jsTrim(js::strOr(js::prop(&params, u"id"_s), QString()));
    const std::optional<OJson> sector = ports_.store().getSector(sectorId);
    if (!sector) throw util::RpcError(-32602, u"板块不存在:%1"_s.arg(sectorId));
    const OJson input = js::object({{u"symbol"_s, js::S(js::strOr(js::prop(&params, u"symbol"_s), QString()))},
                                    {u"company"_s, js::S(util::jsTrim(js::strOr(js::prop(&params, u"company"_s), QString())).left(60))},
                                    {u"reason"_s, js::S(u"手动添加"_s)},
                                    {u"tag"_s, js::S(js::strOr(js::prop(&params, u"tag"_s), QString()))}});
    const util::zod::SafeParse parsed = util::zod::safeParse(models::stockPickSchema(), &input);
    if (!parsed.success) throw util::RpcError(-32602, u"股票代码不合法:%1"_s.arg(js::str(js::prop(&params, u"symbol"_s))));
    const OJson& pick = *parsed.data;
    OJson stocks = js::array();
    if (const OJson* cur = js::prop(&*sector, u"stocks"_s)) stocks = *cur;
    const QString pickSymbol = js::str(js::prop(&pick, u"symbol"_s));
    for (const OJson& s : stocks.items) {
        const OJson* sym = js::prop(&s, u"symbol"_s);
        if (sym && sym->type == OJson::String && sym->s == pickSymbol) throw util::RpcError(-32602, u"%1 已在该板块中"_s.arg(pickSymbol));
    }
    if (stocks.items.size() >= 30) throw util::RpcError(-32602, u"单个板块最多 30 只股票"_s);
    stocks.items.append(pick);
    ports_.store().setSectorStocks(sectorId, stocks);
    // 进池子就按默认把两个开关都打开(用户原话:加进来就该盯价位、也盯异动)
    const OJson watch = ports_.pool().setWatch(pickSymbol, poolDefaults(), QString());
    return js::object({{u"sector"_s, reread(sectorId)}, {u"watch"_s, watch}});
}

OJson SectorsHandlers::sectorsRemoveStock(const OJson& params) {
    ports_.pool().ensureMigrated();  // 同上:刚移出去的那只不能被随后才跑的迁移当成孤儿并回「自选」
    const QString sectorId = util::jsTrim(js::strOr(js::prop(&params, u"id"_s), QString()));
    const QString symbol = util::jsTrim(js::strOr(js::prop(&params, u"symbol"_s), QString())).toUpper();
    const std::optional<OJson> sector = ports_.store().getSector(sectorId);
    if (!sector) throw util::RpcError(-32602, u"板块不存在:%1"_s.arg(sectorId));
    OJson stocks = js::array();
    const OJson* cur = js::prop(&*sector, u"stocks"_s);
    if (cur)
        for (const OJson& s : cur->items) {
            const OJson* sym = js::prop(&s, u"symbol"_s);
            if (!(sym && sym->type == OJson::String && sym->s == symbol)) stocks.items.append(s);
        }
    if (stocks.items.size() == (cur ? cur->items.size() : 0)) throw util::RpcError(-32602, u"%1 不在该板块中"_s.arg(symbol));
    ports_.store().setSectorStocks(sectorId, stocks);
    // 出了池子(而且不在别的板块里):价位 / 异动两张表里的行一起清掉
    const QStringList dropped = ports_.pool().dropWatches({symbol});
    return js::object({{u"sector"_s, reread(sectorId)}, {u"dropped"_s, js::strings(dropped)}});
}

util::Task<OJson> SectorsHandlers::sectorsQuotes() {
    const QList<OJson> sectors = ports_.store().listSectors();
    QStringList symbols;
    for (const OJson& sec : sectors) {
        const OJson* stocks = js::prop(&sec, u"stocks"_s);
        if (!stocks) continue;
        for (const OJson& s : stocks->items) {
            const OJson* sym = js::prop(&s, u"symbol"_s);
            if (!js::truthy(sym)) continue;  // .filter(Boolean)
            const QString text = js::str(sym);
            if (!symbols.contains(text)) symbols << text;
        }
    }
    std::sort(symbols.begin(), symbols.end());  // 默认 sort():按 UTF-16 码元
    const std::shared_ptr<HandlerRouter> router = ports_.router();
    if (symbols.isEmpty() || !router || !router->hasSessions()) {
        co_return js::object({{u"connected"_s, js::B(router && router->hasSessions())}, {u"quotes"_s, js::object()}});
    }
    const OJson quotes = co_await router->stockQuotes(symbols);
    co_return js::object({{u"connected"_s, js::B(true)}, {u"quotes"_s, quotes}});
}

/// 给成分股改业务标签。标签只是分组用的字符串,空串 = 清掉。
OJson SectorsHandlers::sectorsSetTag(const OJson& params) {
    const QString sectorId = util::jsTrim(js::strOr(js::prop(&params, u"id"_s), QString()));
    const QString symbol = util::jsTrim(js::strOr(js::prop(&params, u"symbol"_s), QString())).toUpper();
    const QString tag = util::jsTrim(js::strOr(js::prop(&params, u"tag"_s), QString())).left(models::kMaxTagLen);
    const std::optional<OJson> sector = ports_.store().getSector(sectorId);
    if (!sector) throw util::RpcError(-32602, u"板块不存在:%1"_s.arg(sectorId));
    OJson stocks = js::array();
    if (const OJson* cur = js::prop(&*sector, u"stocks"_s)) stocks = *cur;
    bool hit = false;
    for (OJson& s : stocks.items) {
        const OJson* sym = js::prop(&s, u"symbol"_s);
        if (sym && sym->type == OJson::String && sym->s == symbol) {
            s.set(u"tag"_s, js::S(tag));
            hit = true;
        }
    }
    if (!hit) throw util::RpcError(-32602, u"%1 不在该板块中"_s.arg(symbol));
    ports_.store().setSectorStocks(sectorId, stocks);
    return js::object({{u"sector"_s, reread(sectorId)}});
}

/// pool.set_watch:股票池里一只股的两个开关。price / anomaly 只传要改的那个。
/// 回执带 skipped:超上限 / 指数不能盯异动这种"没给你开"的事,界面要如实说出来。
OJson SectorsHandlers::poolSetWatch(const OJson& params) {
    const QString symbol = symbolOrRaise(params);
    orchestrate::PoolWatchPatch patch;
    if (!js::nullish(js::prop(&params, u"price"_s))) patch.price = js::truthy(js::prop(&params, u"price"_s));
    if (!js::nullish(js::prop(&params, u"anomaly"_s))) patch.anomaly = js::truthy(js::prop(&params, u"anomaly"_s));
    if (!patch.price && !patch.anomaly) throw util::RpcError(-32602, u"price / anomaly 至少要传一个"_s);
    return ports_.pool().setWatch(symbol, patch, QString());
}

}  // namespace ibkr::rpc
