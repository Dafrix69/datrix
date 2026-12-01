// engine/analysis/macro(macro.ts)对着原模块现跑的答案(tests/fixtures/gen_macro.mjs):44 串操作,每一步的回包(含挂着、之后才完成的)
// 与取数器被叫的那几次(url、时限)逐字符比;另有 defaultFetcher 对回包的判断、清单、Cboe 载荷取价。
// 挂着的请求每个只有一串在等:放行时 JS 按微任务一拍一拍交替推进几串,util::Task 是一串跑到底再下一串——
// 几串同时挂着、同时放行时,取数的先后与谁先命中谁写的缓存两边会不一样(见报告),夹具里不造这种情形。
#include "analysis/macro.h"
#include "js_fixture.h"
#include "util/js_runtime.h"

#include <QHash>

#include <algorithm>
#include <QTest>

using namespace ibkr;
using namespace Qt::StringLiterals;
using jsfix::dec;
using jsfix::enc;
using util::OJson;
namespace js = util::js;
namespace mc = analysis::macro;

namespace {
double clockSec = 0;

/// 假的取数器:按 url 查路由表(JSON / 抛错 / 挂着等放行)
struct FakeNet {
    QHash<QString, OJson> routes;
    QHash<QString, QList<util::Deferred<OJson>>> pend;
    OJson log = js::array();
    mc::Fetcher fetcher() {
        return [this](const QString& url, double t) -> util::Task<OJson> {
            log.items.append(js::array({js::S(url), js::N(t)}));
            const auto it = routes.constFind(url);
            util::Deferred<OJson> d;
            if (it == routes.cend()) {
                d.reject(util::JsError(u"no route "_s + url));
            } else if (const OJson* th = it->get(u"throw"_s)) {
                d.reject(util::JsError(th->s));
            } else if (const OJson* p = it->get(u"pending"_s)) {
                // 挂着的路由只挡一次(之后换成 then)
                pend[p->s] << d;
                if (const OJson* then = it->get(u"then"_s)) routes.insert(url, *then);
                else routes.remove(url);
            } else {
                d.resolve(*it->get(u"json"_s));
            }
            return d.task();
        };
    }
};

template <class T>
OJson resultOf(const util::Task<T>& t);
template <>
OJson resultOf(const util::Task<OJson>& t) { return t.result(); }
template <>
OJson resultOf(const util::Task<std::optional<double>>& t) {
    const auto v = t.result();
    return v ? js::N(*v) : OJson::null();
}

/// 只排最外一层的键(Object.fromEntries(Object.keys(o).sort()…))
OJson sortTop(const OJson& v) {
    QStringList ks;
    for (const auto& f : v.fields) ks << f.first;
    ks.sort();
    OJson o = js::object();
    for (const QString& k : ks) o.set(k, *v.get(k));
    return o;
}

struct Waiting {
    int op = 0;
    std::function<bool()> done;
    std::function<OJson()> result;  // {out} 或 {error}
};
template <class T>
Waiting watch(int op, util::Task<T> t, bool sortKeys) {
    return {op, [t] { return t.done(); }, [t, sortKeys] {
                try {
                    const OJson v = resultOf(t);
                    return js::object({{u"out"_s, enc(sortKeys ? sortTop(v) : v)}});
                } catch (const util::JsError& e) {
                    return js::object({{u"error"_s, js::S(u"Error: "_s + e.message())}});
                }
            }};
}
}  // namespace

class TestMacro : public QObject {
    Q_OBJECT
    OJson fx_;

private slots:
    void initTestCase() {
        fx_ = jsfix::load(u"macro.json"_s);
        util::setDateNowForTests([] { return clockSec * 1000; });
    }
    void cleanupTestCase() { util::setDateNowForTests({}); }

    // ---- 补充格(macroExtras):原模块没有这一段,期望值是手写的
    static OJson yahoo(double price, double prev) {
        return js::object({{u"json"_s, js::object({{u"chart"_s, js::object({{u"result"_s, js::array({js::object({{u"meta"_s, js::object({{u"regularMarketPrice"_s, js::N(price)},
                                                                                                                                         {u"chartPreviousClose"_s, js::N(prev)}})}})})}})}})}});
    }
    static QString yahooUrl(const QString& enc) { return u"https://query1.finance.yahoo.com/v8/finance/chart/%1?interval=1d&range=5d"_s.arg(enc); }
    static QString s(const OJson& row, const QString& k) { return js::str(row.get(k)); }

    void extrasRowsOrderAndFlags() {
        mc::clearMacroCache();
        clockSec = 5'000;
        FakeNet net;
        net.routes.insert(yahooUrl(u"%5ERUT"_s), yahoo(2700, 2000));
        net.routes.insert(yahooUrl(u"%5EVIX9D"_s), yahoo(15, 20));
        // ^VIX1D 没有路由:这一格取不到
        mc::ExtrasOptions o;
        o.fetcher = net.fetcher();
        const auto t = mc::macroExtras(o);
        QVERIFY(t.done());
        const OJson out = t.result();
        const QList<OJson>& rows = out.get(u"rows"_s)->items;
        QCOMPARE(rows.size(), 3);
        QCOMPARE(s(rows[0], u"key"_s), u"^RUT"_s);
        QCOMPARE(s(rows[0], u"label"_s), u"罗素2000"_s);
        QCOMPARE(s(rows[0], u"fmt"_s), u"price"_s);
        QCOMPARE(s(rows[0], u"after"_s), u"^NDX"_s);
        QCOMPARE(js::num(rows[0].get(u"last"_s)), 2700.0);
        // 取数那一路算出了涨跌幅(2700 对 2000),这里不往外给:它的基准不是昨收
        QVERIFY(js::nullish(rows[0].get(u"change_pct"_s)));
        QCOMPARE(s(rows[1], u"key"_s), u"^VIX9D"_s);
        QCOMPARE(s(rows[1], u"after"_s), u"^VIX"_s);
        QVERIFY(js::nullish(rows[1].get(u"change_pct"_s)));
        QCOMPARE(s(rows[2], u"key"_s), u"^VIX1D"_s);
        QCOMPARE(s(rows[2], u"after"_s), u"^VIX9D"_s);
        QVERIFY(js::nullish(rows[2].get(u"last"_s)));
        QVERIFY(!s(rows[2], u"error"_s).isEmpty());
        for (const OJson& row : rows) {
            QCOMPARE(s(row, u"source"_s), u"public"_s);
            QVERIFY(js::nullish(row.get(u"instrument"_s)));
            QVERIFY(js::truthy(row.get(u"public_only"_s)));
        }
        QCOMPARE(js::num(out.get(u"at"_s)), 5'000.0);
        // 只碰公开源那一个端点,一格一次
        QCOMPARE(net.log.items.size(), 3);
        for (const OJson& call : net.log.items) QVERIFY(call.items[0].s.startsWith(u"https://query1.finance.yahoo.com/"_s));
    }

    void extrasCacheOneMinuteAndForce() {
        mc::clearMacroCache();
        clockSec = 9'000;
        FakeNet net;
        for (const QString& k : {u"%5ERUT"_s, u"%5EVIX9D"_s, u"%5EVIX1D"_s}) net.routes.insert(yahooUrl(k), yahoo(10, 10));
        mc::ExtrasOptions o;
        o.fetcher = net.fetcher();
        mc::macroExtras(o);
        QCOMPARE(net.log.items.size(), 3);
        clockSec += 59;
        const OJson again = mc::macroExtras(o).result();
        QCOMPARE(net.log.items.size(), 3);  // 一分钟之内吃缓存
        QVERIFY(js::truthy(again.get(u"rows"_s)->items[0].get(u"cached"_s)));
        o.force = true;
        mc::macroExtras(o);
        QCOMPARE(net.log.items.size(), 6);  // 强制刷新:三格都重取
    }

    void extrasLabelNotTakenFromSharedCache() {
        // 别的路(跨市场报价)先把 ^RUT 存进了共享缓存,那一份的名字是代码;补充格的名字与格式以自己的清单为准,也不往共享的那一格上写
        mc::clearMacroCache();
        clockSec = 12'000;
        FakeNet net;
        for (const QString& k : {u"%5ERUT"_s, u"%5EVIX9D"_s, u"%5EVIX1D"_s}) net.routes.insert(yahooUrl(k), yahoo(10, 10));
        mc::publicQuotes({u"^RUT"_s}, 4, net.fetcher());
        mc::ExtrasOptions o;
        o.fetcher = net.fetcher();
        const OJson out = mc::macroExtras(o).result();
        QCOMPARE(s(out.get(u"rows"_s)->items[0], u"label"_s), u"罗素2000"_s);
        const OJson quotes = mc::publicQuotes({u"^RUT"_s}, 4, net.fetcher()).result();
        QVERIFY(js::nullish(js::prop(quotes.get(u"^RUT"_s), u"public_only"_s)));
    }

    void extrasAllFailStillThreeRows() {
        mc::clearMacroCache();
        clockSec = 15'000;
        FakeNet net;  // 一条路由都没有:三格都取不到
        mc::ExtrasOptions o;
        o.fetcher = net.fetcher();
        const auto t = mc::macroExtras(o);
        QVERIFY(t.done());
        QVERIFY(!t.error());
        const OJson out = t.result();
        const QList<OJson>& rows = out.get(u"rows"_s)->items;
        QCOMPARE(rows.size(), 3);
        for (const OJson& row : rows) {
            QVERIFY(js::nullish(row.get(u"last"_s)));
            QVERIFY(!s(row, u"error"_s).isEmpty());
            QVERIFY(js::truthy(row.get(u"public_only"_s)));
        }
    }

    void extrasStartTogether() {
        // 三格先全部发起再等:第一格还挂着时,另外两格的请求已经发出去了
        mc::clearMacroCache();
        clockSec = 18'000;
        FakeNet net;
        net.routes.insert(yahooUrl(u"%5ERUT"_s), js::object({{u"pending"_s, js::S(u"rut"_s)}}));
        net.routes.insert(yahooUrl(u"%5EVIX9D"_s), yahoo(15, 20));
        net.routes.insert(yahooUrl(u"%5EVIX1D"_s), yahoo(12, 20));
        mc::ExtrasOptions o;
        o.fetcher = net.fetcher();
        const auto t = mc::macroExtras(o);
        QVERIFY(!t.done());
        QCOMPARE(net.log.items.size(), 3);
        for (auto& d : net.pend[u"rut"_s]) d.reject(util::JsError(u"超时"_s));
        QVERIFY(t.done());
        const OJson out = t.result();
        QCOMPARE(js::num(out.get(u"rows"_s)->items[1].get(u"last"_s)), 15.0);
        QVERIFY(js::nullish(out.get(u"rows"_s)->items[0].get(u"last"_s)));
    }

    void extrasNeedFetcher() {
        mc::clearMacroCache();
        const auto t = mc::macroExtras({});
        QVERIFY(t.done());
        QVERIFY(bool(t.error()));
    }

    void tables() {
        OJson syms = js::array(mc::macroSymbols());
        QCOMPARE(js::stringify(syms), js::stringify(*fx_.get(u"symbols"_s)));
        QCOMPARE(js::stringify(js::strings(mc::liveTickers())), js::stringify(*fx_.get(u"live"_s)));
        for (const OJson& c : fx_.get(u"cboeLast"_s)->items) {
            OJson h;
            const OJson* p = jsfix::isUndefined(c.get(u"p"_s)) ? nullptr : &(h = dec(*c.get(u"p"_s)));
            const auto v = mc::cboeLast(p);
            QCOMPARE(js::stringify(enc(v ? js::N(*v) : OJson::null())), js::stringify(*c.get(u"out"_s)));
        }
    }

    void fetched() {
        for (const OJson& c : fx_.get(u"fetched"_s)->items) {
            JSFIX_EXPECT(c, [&] {
                return mc::fetchedBody(c.get(u"ok"_s)->b, int(c.get(u"status"_s)->n), c.get(u"statusText"_s)->s, c.get(u"body"_s)->s);
            }, u"fetchedBody "_s + c.get(u"body"_s)->s);
        }
    }

    void scenarios() {
        int steps = 0, late = 0;
        for (const OJson& sc : fx_.get(u"scenarios"_s)->items) {
            const QString name = sc.get(u"name"_s)->s;
            mc::clearMacroCache();
            FakeNet net;
            QList<Waiting> waiting;
            const OJson ops = dec(*sc.get(u"ops"_s));
            for (qsizetype i = 0; i < ops.items.size(); ++i) {
                const OJson& op = ops.items[i];
                const OJson& want = sc.get(u"steps"_s)->items[i];
                if (const OJson* now = op.get(u"now"_s)) clockSec = now->n;
                const QString kind = op.get(u"op"_s)->s;
                std::optional<Waiting> entry;
                if (kind == u"route") {
                    for (const auto& [url, r] : op.get(u"set"_s)->fields) {
                        if (r.type == OJson::Null) net.routes.remove(url);
                        else net.routes.insert(url, r);
                    }
                } else if (kind == u"resolve") {
                    const QString id = op.get(u"id"_s)->s;
                    const auto list = net.pend.take(id);
                    for (auto d : list) {
                        if (const OJson* th = op.get(u"throw"_s)) d.reject(util::JsError(th->s));
                        else d.resolve(*op.get(u"json"_s));
                    }
                } else if (kind == u"board") {
                    mc::BoardOptions o;
                    if (const OJson* t = op.get(u"timeout"_s)) o.timeout = t->n;
                    if (const OJson* f = op.get(u"force"_s)) o.force = f->b;
                    o.fetcher = net.fetcher();
                    o.now = [] { return clockSec; };
                    if (const OJson* r = op.get(u"router"_s); r && !(r->type == OJson::String && r->s == u"none")) {
                        const OJson router = *r;
                        if (router.type == OJson::String && router.s == u"throw") o.streamQuotes = [](const QStringList&) -> OJson { throw util::JsError(u"boom"_s); };
                        else if (router.type == OJson::String && router.s == u"null") o.streamQuotes = [](const QStringList&) { return OJson::null(); };
                        else o.streamQuotes = [router](const QStringList&) { return router; };
                    }
                    entry = watch(int(i), mc::macroBoard(o), false);
                } else if (kind == u"index") {
                    const OJson* t = op.get(u"timeout"_s);
                    entry = watch(int(i), mc::publicIndexPrice(op.get(u"symbol"_s)->s, t ? t->n : 4.0, net.fetcher()), false);
                } else if (kind == u"quotes") {
                    QStringList syms;
                    for (const OJson& s : op.get(u"symbols"_s)->items) syms << s.s;
                    const OJson* t = op.get(u"timeout"_s);
                    entry = watch(int(i), mc::publicQuotes(syms, t ? t->n : 4.0, net.fetcher()), true);
                }
                if (entry) waiting << *entry;
                if (kind == u"quotes")
                    std::sort(net.log.items.begin(), net.log.items.end(), [](const OJson& a, const OJson& b) { return js::stringify(a) < js::stringify(b); });
                OJson got = js::object({{u"log"_s, net.log}});
                net.log = js::array();
                OJson lateList = js::array();
                bool pending = false;
                for (qsizetype w = 0; w < waiting.size();) {
                    if (!waiting[w].done()) {
                        if (entry && waiting[w].op == entry->op) pending = true;
                        ++w;
                        continue;
                    }
                    const OJson r = waiting[w].result();
                    if (entry && waiting[w].op == entry->op) {
                        for (const auto& [k, v] : r.fields) got.set(k, v);
                    } else {
                        OJson l = js::object({{u"op"_s, js::N(waiting[w].op)}});
                        for (const auto& [k, v] : r.fields) l.set(k, v);
                        lateList.items.append(l);
                        ++late;
                    }
                    waiting.removeAt(w);
                }
                if (pending) got.set(u"pending"_s, js::B(true));
                got.set(u"late"_s, lateList);
                JSFIX_SAME(want, got, u"%1 第 %2 步(%3)"_s.arg(name).arg(i).arg(kind));
                ++steps;
            }
        }
        QVERIFY(steps > 800);
        QVERIFY(late > 50);
    }
};

QTEST_GUILESS_MAIN(TestMacro)
#include "tst_macro.moc"
