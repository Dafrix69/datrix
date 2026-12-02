#include "shell/access_rules.h"

#include "shell/jsvalue.h"
#include "shell/records_rules.h"

#include <QRegularExpression>
#include <QSet>

#include <algorithm>
#include <cmath>

namespace ibkr::shell::access {

using namespace Qt::StringLiterals;

namespace {

QString S(const QJsonValue& v) { return jsString(v); }
double N(const QJsonValue& v) { return jsNumber(v); }
bool T(const QJsonValue& v) { return jsTruthy(v); }
bool has(const QJsonValue& v) { return !v.isUndefined() && !v.isNull(); }
QJsonArray arr(const QJsonValue& v) { return v.toArray(); }
QStringList strs(const QJsonValue& v) {
    QStringList out;
    for (const QJsonValue& x : v.toArray()) out << S(x);
    return out;
}
/// `${v ?? '—'}`
QString orDash(const QJsonValue& v) { return has(v) ? S(v) : u"—"_s; }
/// Object.entries 的次序:读进来时记下的 "__keys"(OJson::toQJsonKeyed),没有就按 QJsonObject 的次序
QStringList keysOf(const QJsonValue& o) {
    QStringList out;
    const QJsonArray order = o[u"__keys"_s].toArray();
    if (!order.isEmpty()) {
        for (const QJsonValue& k : order) out << k.toString();
        return out;
    }
    for (const QString& k : o.toObject().keys())
        if (k != u"__keys") out << k;
    return out;
}

}  // namespace

// ==== lib/followForm.ts ====================================================================================

// ==== 共用:lib/connectBits.tsx ==============================================================================
namespace {

/// InfoCard:{ tone, title, body, meta, reason?, hint?, rows?, action?, snippet? }
QJsonObject infoCard(const QString& tone, const QString& title, const QString& body = QString(), const QStringList& meta = {}) {
    return {{u"tone"_s, tone}, {u"title"_s, title}, {u"body"_s, body}, {u"meta"_s, QJsonArray::fromStringList(meta)}};
}

/// 程序卡:跑着 ok、装了没跑 warn、没装 bad;装了没跑带一颗「启动 …」
QJsonArray appsCards(const QJsonValue& apps, const QString& missingText, const QJsonObject& bits) {
    QJsonArray out;
    for (const QJsonValue& a : arr(apps)) {
        const bool running = T(a[u"running"_s]), installed = T(a[u"installed"_s]);
        const QStringList paths = strs(a[u"paths"_s]);
        QJsonObject card = infoCard(running ? u"ok"_s : installed ? u"warn"_s : u"bad"_s, S(a[u"name"_s]),
                                    running ? u"正在运行"_s : installed ? u"已安装,未运行"_s : missingText, paths.isEmpty() ? QStringList{} : QStringList{paths.first()});
        if (installed && !running)
            card[u"action"_s] = QJsonObject{{u"text"_s, u"启动 "_s + S(a[u"name"_s])}, {u"key"_s, S(a[u"key"_s])}, {u"loading"_s, S(bits[u"launching"_s]) == S(a[u"key"_s]) && has(bits[u"launching"_s])}};
        out.append(card);
    }
    return out;
}

/// 端口栅格:[{ port, label, open, state, configured }]
QJsonArray portsGrid(const QJsonValue& ports, const QJsonValue& connected) {
    static const QHash<QString, QString> as{{u"live"_s, u"实盘"_s}, {u"paper"_s, u"模拟"_s}};
    const QStringList conns = strs(connected);
    QJsonArray out;
    for (const QJsonValue& p : arr(ports)) {
        const bool open = T(p[u"open"_s]);
        QJsonObject cell{{u"port"_s, S(p[u"port"_s])},
                         {u"label"_s, S(p[u"label"_s])},
                         {u"open"_s, open},
                         {u"state"_s, open ? u"开放 · %1 ms"_s.arg(has(p[u"latency_ms"_s]) ? S(p[u"latency_ms"_s]) : u"?"_s) : T(p[u"error"_s]) ? S(p[u"error"_s]) : u"未监听"_s}};
        if (T(p[u"configured_as"_s])) {
            const QString c = S(p[u"configured_as"_s]);
            cell[u"configured"_s] = u"配置为%1%2"_s.arg(as.value(c, c), conns.contains(c) ? u" · 已连接"_s : QString());
        }
        out.append(cell);
    }
    return out;
}

/// 「连不上时照着做」:没连上时默认展开
QJsonObject guide(const QString& id, const QJsonValue& steps, bool connected) {
    QJsonArray items;
    for (const QJsonValue& s : arr(steps)) items.append(QJsonObject{{u"title"_s, S(s[u"title"_s])}, {u"detail"_s, S(s[u"detail"_s])}});
    return {{u"id"_s, id}, {u"steps"_s, items}, {u"defaultOpen"_s, !connected}};
}

/// 握手卡
QJsonObject diagnosis(const QJsonValue& r, const QString& versionLabel, const QStringList& extraMeta) {
    const bool connected = T(r[u"connected"_s]), error = T(r[u"error"_s]);
    QStringList meta;
    if (connected) {
        meta << u"%1 %2"_s.arg(versionLabel, orDash(r[u"server_version"_s])) << extraMeta;
        if (has(r[u"port_latency_ms"_s])) meta << S(r[u"port_latency_ms"_s]) + u" ms"_s;
    }
    QJsonObject card = infoCard(connected && !error ? u"ok"_s : connected ? u"warn"_s : u"bad"_s,
                                u"连接 %1 · %2:%3"_s.arg(S(r[u"connection"_s]), orDash(r[u"host"_s]), orDash(r[u"port"_s])), connected ? u"握手成功"_s : u"未连接"_s, meta);
    if (error) card[u"reason"_s] = S(r[u"error"_s]);
    if (T(r[u"hint"_s])) card[u"hint"_s] = S(r[u"hint"_s]);
    QJsonArray rows;
    for (const QJsonValue& a : arr(r[u"accounts"_s]))
        if (S(a[u"connection"_s]) == S(r[u"connection"_s]))
            rows.append(QJsonObject{{u"text"_s, u"%1 → %2"_s.arg(S(a[u"alias"_s]), S(a[u"account_masked"_s]))}, {u"resolved"_s, T(a[u"resolved"_s])},
                                    {u"state"_s, T(a[u"resolved"_s]) ? u"对得上"_s : u"不在可管账户里"_s}});
    if (!rows.isEmpty()) card[u"rows"_s] = rows;
    return card;
}

/// 「3 · 握手与账户」那一格:握手着 / 失败 / 还没做 / 一张张结果卡
QJsonObject diagSection(const QJsonObject& st, const QString& working, const QString& versionLabel, const std::function<QStringList(const QJsonValue&)>& extra) {
    const QString state = st.contains(u"diagState"_s) ? S(st[u"diagState"_s]) : u"idle"_s;
    if (state == u"working") return {{u"working"_s, working}};
    if (state == u"error") return {{u"empty"_s, u"诊断失败:"_s + S(st[u"diagError"_s])}};
    if (!st[u"diag"_s].isArray()) return {{u"empty"_s, u"点「检测连接」做一次只读握手"_s}};
    QJsonArray cards;
    for (const QJsonValue& r : arr(st[u"diag"_s])) cards.append(diagnosis(r, versionLabel, extra(r)));
    return {{u"cards"_s, cards}};
}

QJsonObject connectRow(const QJsonValue& status, const QJsonObject& bits) {
    return {{u"text"_s, T(status[u"broker_connected"_s]) ? u"断开交易引擎"_s : u"连接交易引擎"_s}, {u"busy"_s, bits[u"busy"_s].toBool()}};
}

QJsonObject notice(const QString& tone, const QString& title, const QString& text, const QJsonArray& parts = {}) {
    QJsonObject n{{u"tone"_s, tone}, {u"title"_s, title}, {u"text"_s, text}};
    if (!parts.isEmpty()) n[u"parts"_s] = parts;
    return n;
}

QJsonObject button(const QString& text, bool loading = false, bool disabled = false, const QString& kind = u"default"_s) {
    return {{u"text"_s, text}, {u"loading"_s, loading}, {u"disabled"_s, disabled}, {u"kind"_s, kind}};
}

}  // namespace

QJsonArray subtabs() {
    QJsonArray out;
    for (const auto& [v, l] : std::initializer_list<std::pair<QString, QString>>{
             {u"tws"_s, u"TWS"_s}, {u"accounts"_s, u"账户"_s}, {u"llm"_s, u"大模型"_s}})
        out.append(QJsonObject{{u"value"_s, v}, {u"label"_s, l}});
    return out;
}

// ==== TWS ==================================================================================================
// { notices, buttons: { scan, diagnose }, apps: { loading | empty | cards }, ports: { loading | empty | cells }, diag, connect, guide }
QJsonObject twsModel(const QJsonObject& st, const QJsonObject& bits, const QJsonValue& status) {
    const bool connected = T(status[u"broker_connected"_s]);
    QJsonArray notices;
    const QJsonValue current = st[u"current"_s];
    if (S(current) == u"ibkr" && has(current)) notices.append(notice(u"info"_s, u"当前券商接入:IBKR。"_s, u"引擎正通过此通道下单。"_s));
    else if (T(current)) notices.append(notice(u"warn"_s, u"当前配置的券商接入不是 IBKR。"_s, u"引擎只接 IBKR / TWS:请把配置里的 broker.provider 改回 ibkr。"_s));
    notices.append(notice(u"info"_s, u"不接触你的 IBKR 账号密码。"_s, u"登录在 TWS / IB Gateway 自己的窗口完成;这里只检测本机 API 端口、诊断握手、核对账户别名。"_s));
    const QJsonValue scan = st[u"scan"_s];
    const bool scanned = scan.isObject();
    const bool scanFailed = T(st[u"scanError"_s]);
    QJsonObject apps, ports;
    if (scanFailed) apps = {{u"empty"_s, u"检测失败:"_s + S(st[u"scanError"_s])}};
    else if (!scanned) apps = {{u"loading"_s, true}};
    else apps = {{u"cards"_s, appsCards(scan[u"apps"_s], u"未安装(请从 IBKR 官网下载)"_s, bits)}};
    if (scanned) ports = {{u"cells"_s, portsGrid(scan[u"ports"_s], scan[u"connected"_s])}};
    else if (scanFailed) ports = {{u"empty"_s, u"—"_s}};
    else ports = {{u"loading"_s, true}};
    const QString diagState = st.contains(u"diagState"_s) ? S(st[u"diagState"_s]) : u"idle"_s;
    return {{u"notices"_s, notices},
            {u"buttons"_s, QJsonArray{button(u"重新检测"_s), button(u"检测连接"_s, diagState == u"working", false, u"primary"_s)}},
            {u"apps"_s, apps},
            {u"ports"_s, ports},
            {u"diag"_s, diagSection(st, u"正在握手…(首次连接 TWS 会弹确认框,点 Yes)"_s, u"服务器版本"_s,
                                    [](const QJsonValue& r) { return QStringList{u"clientId "_s + S(r[u"client_id"_s])}; })},
            {u"connect"_s, connectRow(status, bits)},
            {u"guide"_s, guide(u"tws-primer"_s, scan[u"guide"_s], connected)}};
}

// ==== 账户 ==================================================================================================
QJsonObject accountsModel(const QJsonObject& st, const QJsonValue& status) {
    const QJsonArray accounts = arr(status[u"accounts"_s]);
    const QJsonValue info = st[u"info"_s];
    const QJsonArray connections = arr(info[u"connections"_s]);
    const QStringList placeholders = strs(info[u"placeholders"_s]);
    const bool busy = st[u"busy"_s].toBool();
    QJsonArray notices{notice(u"info"_s, u"别名是给指令用的,账号留在本机。"_s,
                              u"指令里写「模拟」「主账户」就是指这里的别名;发给大模型的只有别名,没有账号。纸面还是实盘会写在每张订单上,请如实选。"_s)};
    if (!placeholders.isEmpty())
        notices.append(notice(u"warn"_s, u"还有账户用的是示例里的占位账号"_s,
                              u"「%1」的账号还是全零的占位。点「修改」填上你自己的账号(TWS 右上角、或「账户」窗口里看得到),不用的别名可以删掉。"_s.arg(placeholders.join(u"」「"_s))));
    QJsonArray rows;
    for (const QJsonValue& a : accounts) {
        QJsonArray pills;
        if (T(a[u"default"_s])) pills.append(QJsonObject{{u"tint"_s, u"blue"_s}, {u"text"_s, u"默认"_s}});
        pills.append(QJsonObject{{u"tint"_s, T(a[u"is_paper"_s]) ? u"gray"_s : u"orange"_s}, {u"text"_s, T(a[u"is_paper"_s]) ? u"纸面"_s : u"实盘"_s}});
        rows.append(QJsonObject{{u"alias"_s, S(a[u"alias"_s])},
                                {u"pills"_s, pills},
                                {u"sub"_s, u"%1 · 连接 %2%3"_s.arg(S(a[u"account_masked"_s]), S(a[u"connection"_s]),
                                                                  placeholders.contains(S(a[u"alias"_s])) ? u" · 占位账号,还没填"_s : QString())},
                                {u"account"_s, a}});
    }
    QJsonObject m{{u"notices"_s, notices}, {u"count"_s, accounts.size()}, {u"rows"_s, rows}, {u"busy"_s, busy}};
    if (accounts.isEmpty()) m[u"empty"_s] = status.isObject() ? u"还没有配置账户。"_s : u"交易引擎起来之后这里才读得到。"_s;
    const QJsonValue d = st[u"draft"_s];
    if (!d.isObject()) {
        m[u"add"_s] = button(u"添加账户"_s, false, connections.isEmpty(), u"primary"_s);
        return m;
    }
    const auto brokerOf = [&](const QString& name) {
        for (const QJsonValue& c : connections)
            if (S(c[u"name"_s]) == name) return S(c[u"broker"_s]);
        return u"ibkr"_s;
    };
    const QString idText = jsTrim(S(d[u"accountId"_s]));
    static const QRegularExpression dPrefix(u"^D"_s, QRegularExpression::CaseInsensitiveOption);
    const bool paper = d[u"paper"_s].toBool();
    const bool mismatch = paper && !idText.isEmpty() && brokerOf(S(d[u"connection"_s])) == u"ibkr" && !dPrefix.match(idText).hasMatch();
    QJsonArray connOptions;
    for (const QJsonValue& c : connections)
        connOptions.append(QJsonObject{{u"value"_s, S(c[u"name"_s])},
                                       {u"label"_s, u"%1 · %2%3"_s.arg(S(c[u"name"_s]), u"IBKR"_s,
                                                                      T(c[u"port"_s]) ? u" · 端口 "_s + S(c[u"port"_s]) : QString())}});
    const bool editing = has(d[u"editing"_s]);
    m[u"draft"_s] = QJsonObject{
        {u"title"_s, editing ? u"修改「%1」"_s.arg(S(d[u"editing"_s])) : u"添加账户"_s},
        {u"editing"_s, editing},
        {u"alias"_s, S(d[u"alias"_s])},
        {u"accountId"_s, S(d[u"accountId"_s])},
        {u"paper"_s, paper},
        {u"connection"_s, S(d[u"connection"_s])},
        {u"makeDefault"_s, d[u"makeDefault"_s].toBool()},
        {u"idSub"_s, editing ? u"为了不把账号显示出来,修改时要重新填一遍"_s : u"U 或 DU 开头加数字"_s},
        {u"kindSub"_s, mismatch ? u"这个账号不是模拟账号的样子(模拟账号以 D 开头),不能标成纸面"_s : u"实盘账户的订单会用真钱成交"_s},
        {u"mismatch"_s, mismatch},
        {u"connections"_s, connOptions},
        {u"save"_s, button(u"保存…"_s, busy, jsTrim(S(d[u"alias"_s])).isEmpty() || idText.isEmpty() || S(d[u"connection"_s]).isEmpty() || mismatch, u"primary"_s)},
    };
    return m;
}

// ==== 大模型 =================================================================================================
QJsonObject llmModel(const QJsonObject& st, const QJsonValue& catalog) {
    const QString provider = st[u"provider"_s].toString();
    QJsonObject meta;
    QJsonArray providers;
    for (const QJsonValue& p : arr(catalog[u"providers"_s])) {
        providers.append(QJsonObject{{u"value"_s, S(p[u"key"_s])}, {u"label"_s, S(p[u"label"_s])}});
        if (S(p[u"key"_s]) == provider) meta = p.toObject();
    }
    const QJsonValue current = catalog[u"current"_s];
    const bool same = current.isObject() && provider == S(current[u"provider"_s]);
    QStringList models = strs(meta[u"models"_s]);
    if (same && T(current[u"model"_s]) && !models.contains(S(current[u"model"_s]))) models.prepend(S(current[u"model"_s]));
    QJsonArray modelOptions;
    for (const QString& mm : models) modelOptions.append(QJsonObject{{u"value"_s, mm}, {u"label"_s, mm}});
    const bool configured = T(catalog[u"key_configured"_s][provider]);
    QJsonObject m{{u"providers"_s, providers},
                  {u"provider"_s, provider},
                  {u"models"_s, modelOptions},
                  {u"model"_s, st[u"model"_s].toString()},
                  {u"customModel"_s, st[u"customModel"_s].toString()},
                  {u"needsBaseUrl"_s, T(meta[u"needs_base_url"_s])},
                  {u"baseUrl"_s, st[u"baseUrl"_s].toString()},
                  {u"apiKey"_s, st[u"apiKey"_s].toString()},
                  {u"keyState"_s, !catalog.isObject() ? u"default"_s : configured ? u"success"_s : u"warning"_s},
                  {u"keyText"_s, !catalog.isObject() ? u"检测中…"_s : configured ? u"已配置(存于 Keychain)"_s : u"未配置"_s},
                  {u"supportsEffort"_s, T(meta[u"supports_effort"_s])},
                  {u"effort"_s, st.contains(u"effort"_s) ? S(st[u"effort"_s]) : u"high"_s},
                  {u"supportsTemperature"_s, T(meta[u"supports_temperature"_s])},
                  {u"temperature"_s, st[u"temperature"_s].isDouble() ? st[u"temperature"_s] : QJsonValue(QJsonValue::Null)},
                  {u"maxTokens"_s, st[u"maxTokens"_s].isDouble() ? st[u"maxTokens"_s] : QJsonValue(QJsonValue::Null)},
                  {u"timeout"_s, st[u"timeout"_s].isDouble() ? st[u"timeout"_s] : QJsonValue(QJsonValue::Null)},
                  {u"testing"_s, st[u"testing"_s].toBool()},
                  {u"docs"_s, T(meta[u"docs"_s]) ? S(meta[u"docs"_s]) : QString()}};
    const QJsonValue test = st[u"test"_s];
    if (test.isObject()) {
        if (test.toObject().contains(u"pending"_s)) m[u"test"_s] = QJsonObject{{u"working"_s, u"正在测试…会真打一次最小请求"_s}};
        else if (T(test[u"ok"_s])) {
            QJsonObject card = infoCard(u"ok"_s, u"连通 · "_s + S(test[u"model"_s]), QString(),
                                        {S(test[u"latency_ms"_s]) + u" ms"_s, u"结构化输出:"_s + S(test[u"structured_mode"_s]),
                                         u"in %1 / out %2"_s.arg(orDash(test[u"usage"_s][u"input_tokens"_s]), orDash(test[u"usage"_s][u"output_tokens"_s]))});
            if (S(test[u"structured_mode"_s]) == u"json_object")
                card[u"reason"_s] = u"端点不支持 json_schema,已降级为 json_object + 提示词内嵌 schema,拒绝率可能升高。"_s;
            m[u"test"_s] = QJsonObject{{u"card"_s, card}};
        } else m[u"test"_s] = QJsonObject{{u"card"_s, infoCard(u"bad"_s, u"测试失败"_s, S(test[u"error"_s]))}};
    }
    return m;
}

// ==== SSR 的字 ==============================================================================================
namespace {

void cardTexts(QStringList& t, const QJsonValue& c) {
    t << c[u"title"_s].toString();
    if (!c[u"body"_s].toString().isEmpty()) t << c[u"body"_s].toString();
    for (const QJsonValue& m : c[u"meta"_s].toArray()) t << m.toString();
    if (c.toObject().contains(u"snippet"_s)) t << u"尚未配置连接与账户。把下面这段并入 config/settings.json 后再切换:"_s << c[u"snippet"_s].toString();
    if (c[u"action"_s].isObject()) t << c[u"action"_s][u"text"_s].toString();
    if (c.toObject().contains(u"reason"_s)) t << c[u"reason"_s].toString();
    if (c.toObject().contains(u"hint"_s)) t << c[u"hint"_s].toString();
    for (const QJsonValue& r : c[u"rows"_s].toArray()) t << r[u"text"_s].toString() << r[u"state"_s].toString();
}
void blockTexts(QStringList& t, const QJsonValue& b) {
    if (b.toObject().contains(u"empty"_s)) t << b[u"empty"_s].toString();
    if (b.toObject().contains(u"working"_s)) t << b[u"working"_s].toString();
    for (const QJsonValue& c : b[u"cards"_s].toArray()) cardTexts(t, c);
    for (const QJsonValue& p : b[u"cells"_s].toArray()) {
        t << p[u"port"_s].toString() << p[u"label"_s].toString() << p[u"state"_s].toString();
        if (p.toObject().contains(u"configured"_s)) t << p[u"configured"_s].toString();
    }
}
void noticeTexts(QStringList& t, const QJsonValue& notices) {
    for (const QJsonValue& n : notices.toArray()) {
        if (!n[u"title"_s].toString().isEmpty()) t << n[u"title"_s].toString();
        if (n.toObject().contains(u"parts"_s))
            for (const QJsonValue& p : n[u"parts"_s].toArray()) t << p.toString();
        else if (!n[u"text"_s].toString().isEmpty()) t << n[u"text"_s].toString();
    }
}
void guideTexts(QStringList& t, const QJsonValue& g, bool open) {
    t << u"连不上时照着做"_s;
    if (open)
        for (const QJsonValue& s : g[u"steps"_s].toArray()) t << s[u"title"_s].toString() << s[u"detail"_s].toString();
}
/// SectionTitle 的数是 AntD Badge:每一位数是一段
QStringList badge(int n) {
    QStringList out;
    for (const QChar c : QString::number(n)) out << QString(c);
    return out;
}

}  // namespace

QStringList pageTexts(const QString& sub, const QJsonObject& m) {
    QStringList t{u"接入"_s};
    for (const QJsonValue& s : subtabs()) t << s[u"label"_s].toString();
    if (sub == u"tws") {
        noticeTexts(t, m[u"notices"_s]);
        t << u"重新检测"_s << u"检测连接"_s << u"1 · 程序"_s;
        blockTexts(t, m[u"apps"_s]);
        t << u"2 · API 端口"_s;
        blockTexts(t, m[u"ports"_s]);
        t << u"3 · 握手与账户"_s;
        blockTexts(t, m[u"diag"_s]);
        t << u"4 · 连接引擎"_s << m[u"connect"_s][u"text"_s].toString() << u"「检测连接」是一次性只读探测;这里才是引擎下单用的长连接。"_s;
        guideTexts(t, m[u"guide"_s], m[u"guide"_s][u"defaultOpen"_s].toBool());
        return t;
    }
    if (sub == u"accounts") {
        noticeTexts(t, m[u"notices"_s]);
        t << u"已配置的账户"_s << badge(m[u"count"_s].toInt());
        if (m.contains(u"empty"_s)) t << m[u"empty"_s].toString();
        for (const QJsonValue& r : m[u"rows"_s].toArray()) {
            t << r[u"alias"_s].toString();
            for (const QJsonValue& p : r[u"pills"_s].toArray()) t << p[u"text"_s].toString();
            t << r[u"sub"_s].toString() << u"修改"_s << u"删除"_s;
        }
        if (!m[u"draft"_s].isObject()) {
            t << u"添加账户"_s;
            return t;
        }
        const QJsonObject d = m[u"draft"_s].toObject();
        t << d[u"title"_s].toString() << u"别名"_s << u"指令里怎么称呼它,如「模拟」「主账户」"_s << u"账号"_s << d[u"idSub"_s].toString() << u"类别"_s << d[u"kindSub"_s].toString()
          << u"纸面(模拟)"_s << u"实盘"_s << u"连接"_s << u"经哪条连接下单"_s;
        for (const QJsonValue& c : d[u"connections"_s].toArray())
            if (c[u"value"_s] == d[u"connection"_s]) t << c[u"label"_s].toString();
        t << u"默认账户"_s << u"指令里没点名账户时发到它"_s << u"是"_s << u"否"_s
          << u"连接(端口、client id)不能从这里改:账户只能挂到配置里已有的连接上。保存时会弹出确认框,请对着它核对账号。"_s << u"保存…"_s << u"取消"_s;
        return t;
    }
    if (sub == u"llm") {
        t << u"发给模型的只有指令原文、当前时间、行情快照、账户别名与限额;"_s << u"真实账号、余额、持仓、成交记录不出本机"_s << u"。"_s << u"供应商"_s;
        for (const QJsonValue& p : m[u"providers"_s].toArray()) t << p[u"label"_s].toString();
        t << u"模型"_s;
        if (!m[u"model"_s].toString().isEmpty()) t << m[u"model"_s].toString();
        t << u"自定义模型"_s << u"留空则用上面选中的"_s;
        if (m[u"needsBaseUrl"_s].toBool()) t << u"Base URL"_s << u"OpenAI 兼容端点"_s;
        t << u"API Key"_s << u"按供应商分开存于系统凭据库,不落配置、不进日志"_s << u"当前供应商 Key"_s << m[u"keyText"_s].toString() << u"保存"_s << u"调用参数"_s;
        if (m[u"supportsEffort"_s].toBool()) t << u"推理档位"_s << u"effort,仅 Anthropic"_s << m[u"effort"_s].toString();
        if (m[u"supportsTemperature"_s].toBool()) t << u"temperature"_s << u"留空 = 不发送"_s;
        t << u"max_tokens"_s << u"超时(秒)"_s << u"测试连接"_s << u"保存配置"_s;
        if (m[u"test"_s].isObject()) {
            const QJsonObject test = m[u"test"_s].toObject();
            if (test.contains(u"working"_s)) t << test[u"working"_s].toString();
            else cardTexts(t, test[u"card"_s]);
        }
        if (!m[u"docs"_s].toString().isEmpty()) t << m[u"docs"_s].toString();
        return t;
    }
    return t;
}

}  // namespace ibkr::shell::access
