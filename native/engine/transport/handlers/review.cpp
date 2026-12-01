#include "transport/handlers/review.h"

#include "analysis/performance.h"
#include "transport/handlers/handlers2_support.h"
#include "util/js_runtime.h"
#include "util/jsformat.h"
#include "util/jsobj.h"
#include "util/jsvalue.h"

#include <cmath>

using namespace Qt::StringLiterals;

namespace ibkr::rpc {

using util::OJson;
namespace js = util::js;
namespace perf = analysis::performance;

namespace {

/// store.closeTraces() 的行 → exec_quality 的 CloseTrace
std::vector<analysis::execquality::CloseTrace> tracesOf(const QList<OJson>& rows) {
    std::vector<analysis::execquality::CloseTrace> out;
    for (const OJson& t : rows) {
        analysis::execquality::CloseTrace c;
        c.at = js::str(js::prop(&t, u"at"_s));
        c.path = js::str(js::prop(&t, u"path"_s));
        c.symbol = js::str(js::prop(&t, u"symbol"_s));
        c.state = js::str(js::prop(&t, u"state"_s));
        if (const OJson* m = js::prop(&t, u"mark"_s); js::isNum(m)) c.mark = m->n;
        if (const OJson* r = js::prop(&t, u"record"_s); !js::nullish(r)) c.record = *r;
        out.push_back(c);
    }
    return out;
}

/// days 的校验(performance 同一句):整数、1 到 3650;没传 / null 是空
std::optional<double> validDays(const OJson& params) {
    const OJson* d = js::prop(&params, u"days"_s);
    if (js::nullish(d)) return std::nullopt;
    const double days = js::num(d);
    if (!(std::isfinite(days) && std::floor(days) == days) || days < 1 || days > ReviewHandlers::kPerformanceMaxDays) {
        throw util::RpcError(-32602, u"天数要是 1 到 %1 之间的整数,收到:%2"_s.arg(util::jsNumberToString(ReviewHandlers::kPerformanceMaxDays), util::jsNumberToString(days)));
    }
    return days;
}

}  // namespace

MethodTable ReviewHandlers::methods() {
    return contractTable({
        {u"review.performance"_s, [this](OJson p) { return reviewPerformance(std::move(p)); }},
    });
}

// ---- 绩效体检 ----------------------------------------------------------
util::Task<OJson> ReviewHandlers::reviewPerformance(OJson params) {
    const std::optional<double> days = validDays(params);
    co_await ports_.fillSync().sync(std::nullopt, true);  // 连着券商时先把新成交同步进库(15 秒一次),体检看的是库
    const perf::Ledger ledger = co_await ports_.tradeHistory().ledger();
    perf::PerformanceOptions opts;
    opts.scope = js::strOr(js::prop(&params, u"scope"_s), u"all"_s);
    opts.kind = js::strOr(js::prop(&params, u"kind"_s), u"all"_s);
    opts.days = days;
    opts.now = util::dateNow();
    perf::PerformanceExtras extras;
    extras.traces = tracesOf(ports_.store().closeTraces());
    extras.protections = &settings().protections;
    co_return perf::performanceReport(ledger, opts, extras);
}

}  // namespace ibkr::rpc
