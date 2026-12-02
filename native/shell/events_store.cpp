#include "shell/events_store.h"

#include "shell/bridge.h"
#include "shell/jsvalue.h"
#include "shell/status_store.h"

#include <QDateTime>
#include <QTimeZone>

#include <algorithm>

using namespace Qt::StringLiterals;

namespace ibkr::shell {

namespace {

QDateTime etTime(double t) { return QDateTime::fromMSecsSinceEpoch(qint64(t), QTimeZone("America/New_York")); }

QString orDash(const QString& s) { return s.isEmpty() ? u"—"_s : s; }

/// ${x > 0 ? '+' : ''}${x}
QString signedNum(double x) { return (x > 0 ? u"+"_s : QString()) + jsNumberToString(x); }

QList<double> leadMinutes(const QJsonObject& config) {
    QList<double> out;
    for (const QJsonValue& v : config.value("lead_minutes"_L1).toArray()) out.append(v.toDouble());
    return out;
}

}  // namespace

EventsStore::EventsStore(Bridge* bridge, StatusStore* status, QObject* parent)
    : QObject(parent), now([] { return double(QDateTime::currentMSecsSinceEpoch()); }), bridge_(bridge), status_(status) {
    connect(&timer_, &QTimer::timeout, this, &EventsStore::tick);
    rebuild();
}

void EventsStore::start() {
    now_ = now();
    load();
    timer_.start(tickMs);
}

void EventsStore::onEngineEvent(const QString& event) {
    if (event == u"ready") load();
}

QJsonArray EventsStore::allEvents() const {
    QJsonArray all = list_.value("events"_L1).toArray();
    return all;
}

void EventsStore::load(bool force) {
    if (inFlight_) return;
    inFlight_ = true;
    bridge_->rpc(this, u"events.list"_s, QJsonObject{{u"force"_s, force}}, [this](const EngineReply& r) {
        if (r.ok) {
            list_ = r.result.toObject();
            failure_.clear();
        } else {
            failure_ = r.error;
        }
        inFlight_ = false;
        loadedAt_ = now();
        rebuild();
    });
}

void EventsStore::checkLeads(double t) {
    const QJsonObject config = list_.value("config"_L1).toObject();
    if (list_.isEmpty() || !config.value("enabled"_L1).toBool()) return;
    for (const events::LeadDue& due : events::leadsDue(allEvents(), t, leadMinutes(config), fired_)) {
        fired_.insert(due.key);
        emit announce(QJsonObject{
                          {u"id"_s, u"event:"_s + due.key},
                          {u"kind"_s, u"event"_s},
                          {u"symbol"_s, u"SPX"_s},
                          {u"title"_s, events::leadTitle(due.event, due.lead)},
                          {u"body"_s, events::leadBody(due.event, due.lead, t, tz)},
                          {u"tone"_s, u"info"_s},
                          {u"at"_s, t},
                          {u"page"_s, u"trade"_s},
                      },
                      due.lead > 0 ? QString() : u"down"_s);
    }
}

void EventsStore::checkSessionMarks(double t) {
    if (list_.isEmpty() || !list_.value("config"_L1).toObject().value("enabled"_L1).toBool()) return;
    const QString market = status_ ? status_->status().value("market_status"_L1).toString() : QString();
    for (const events::SessionMarkDue& due : events::sessionMarksDue(t, fired_, market == u"盘前" || market == u"盘中")) {
        fired_.insert(due.key);
        emit announce(QJsonObject{
                          {u"id"_s, u"event:"_s + due.key},
                          {u"kind"_s, u"event"_s},
                          {u"symbol"_s, u"SPX"_s},
                          {u"title"_s, due.mark.title},
                          {u"body"_s, events::sessionMarkBody(due.mark, t)},
                          {u"tone"_s, u"info"_s},
                          {u"at"_s, t},
                          {u"page"_s, u"trade"_s},
                      },
                      QString());
    }
}

void EventsStore::tick() {
    const double t = now();
    now_ = t;
    if (t - loadedAt_ >= kListRefreshMs) load();
    checkLeads(t);
    checkSessionMarks(t);
    rebuild();
}

void EventsStore::rebuild() {
    const double t = now_ ? now_ : now();
    const QJsonObject config = list_.value("config"_L1).toObject();
    const bool enabled = list_.isEmpty() || !config.contains("enabled"_L1) ? true : config.value("enabled"_L1).toBool();
    const events::Pinned pinned = !list_.isEmpty() && enabled ? events::pinnedEvents(allEvents(), t) : events::Pinned{};

    QJsonArray items;
    for (const QJsonValue& v : pinned.events) {
        const QJsonObject e = v.toObject();
        const QString phase = events::phaseOf(e, t);
        const bool cross = e.value("kind"_L1).toString() == u"cross";
        QStringList itemTitles;
        QString fact;
        for (const QJsonValue& i : e.value("items"_L1).toArray()) {
            const QJsonObject o = i.toObject();
            itemTitles.append(o.value("title"_L1).toString());
            const QString f = o.value("forecast"_L1).toString(), p = o.value("previous"_L1).toString();
            if (fact.isEmpty() && (!f.isEmpty() || !p.isEmpty())) fact = u"预期 %1 · 前值 %2"_s.arg(orDash(f), orDash(p));
        }
        const QString note = e.value("note"_L1).toString();
        const QString joined = itemTitles.join(u"、"_s);
        items.append(QJsonObject{
            {u"id"_s, e.value("id"_L1).toString()},
            {u"phase"_s, phase},
            {u"impact"_s, e.value("impact"_L1).toString()},
            {u"cross"_s, cross},
            {u"stars"_s, cross ? QString() : events::starText(e.value("stars"_L1))},
            {u"starsTip"_s, (e.value("stars"_L1).isDouble() ? jsNumberToString(e.value("stars"_L1).toDouble()) : QString()) + u" 星"_s},
            {u"title"_s, e.value("title"_L1).toString()},
            {u"titleTip"_s, !note.isEmpty() ? note : !joined.isEmpty() ? joined : e.value("title"_L1).toString()},
            {u"meta"_s, u"%1(美东 %2) · %3"_s.arg(events::whenText(e.value("at"_L1).toDouble(), t, tz), e.value("time_et"_L1).toString(),
                                                    events::countdownText(e, t))},
            {u"fact"_s, fact},
            {u"canAct"_s, phase == u"upcoming" || phase == u"soon" || cross},
        });
    }
    strip_ = QJsonObject{
        {u"hidden"_s, !enabled || pinned.events.isEmpty()},
        {u"moves"_s, QJsonArray{}},
        {u"items"_s, items},
        {u"more"_s, pinned.more},
    };
    emit changed();
}

QJsonObject EventsStore::all() const {
    const double t = now_ ? now_ : now();
    static const QHash<QString, QString> sourceLabel{{u"builtin"_s, u"官方日程"_s}, {u"feed"_s, u"公开日历"_s}, {u"custom"_s, u"自己记的"_s}};
    const QJsonObject feed = list_.value("feed"_L1).toObject();
    const QJsonObject config = list_.value("config"_L1).toObject();
    QString status;
    if (feed.value("error"_L1).isString() && !feed.value("error"_L1).toString().isEmpty())
        status = u"公开日历没拉到:%1;内置日程照样有。"_s.arg(feed.value("error"_L1).toString());
    else if (feed.value("at"_L1).isDouble() && feed.value("at"_L1).toDouble() != 0)
        status = u"公开日历更新于 %1(本周 %2 条)。"_s.arg(QDateTime::fromMSecsSinceEpoch(qint64(feed.value("at"_L1).toDouble())).toString(u"HH:mm:ss"_s),
                                                         jsNumberToString(feed.value("count"_L1).toDouble()));
    else if (config.value("feed"_L1).toBool())
        status = u"公开日历还没拉到。"_s;
    else
        status = u"公开日历已关,只有内置日程与自己记的。"_s;
    if (!failure_.isEmpty()) status += u" 清单没拉到:"_s + failure_;

    QJsonArray days;
    QString currentDay;
    QJsonArray current;
    const auto flush = [&] {
        if (!current.isEmpty()) days.append(QJsonObject{{u"day"_s, currentDay}, {u"events"_s, current}});
        current = QJsonArray();
    };
    // 按天分组:同一天的不一定挨着(Map 按第一次出现的顺序)
    QStringList order;
    QHash<QString, QJsonArray> byDay;
    for (const QJsonValue& v : list_.value("events"_L1).toArray()) {
        const QJsonObject e = v.toObject();
        const QString day = e.value("date_et"_L1).toString();
        if (!byDay.contains(day)) order.append(day);
        QJsonArray rowItems;
        for (const QJsonValue& i : e.value("items"_L1).toArray()) {
            const QJsonObject o = i.toObject();
            const QString f = o.value("forecast"_L1).toString(), p = o.value("previous"_L1).toString();
            rowItems.append(o.value("title"_L1).toString() + (f.isEmpty() && p.isEmpty() ? QString() : u":预期 %1,前值 %2"_s.arg(orDash(f), orDash(p))));
        }
        byDay[day].append(QJsonObject{
            {u"id"_s, e.value("id"_L1).toString()},
            {u"phase"_s, events::phaseOf(e, t)},
            {u"when"_s, events::whenText(e.value("at"_L1).toDouble(), t, tz)},
            {u"title"_s, e.value("title"_L1).toString()},
            {u"stars"_s, events::starText(e.value("stars"_L1))},
            {u"source"_s, sourceLabel.value(e.value("source"_L1).toString())},
            {u"count"_s, events::countdownText(e, t)},
            {u"items"_s, rowItems},
            {u"note"_s, e.value("note"_L1).toString()},
            {u"custom"_s, e.value("source"_L1).toString() == u"custom"},
        });
    }
    for (const QString& day : order) {
        currentDay = day;
        current = byDay.value(day);
        flush();
    }
    return QJsonObject{
        {u"status"_s, status},
        {u"enabled"_s, list_.isEmpty() || config.value("enabled"_L1).toBool(true)},
        {u"loaded"_s, !list_.isEmpty()},
        {u"days"_s, days},
    };
}

void EventsStore::addCustom(const QString& title, const QString& dateEt, const QString& timeEt, const QString& note) {
    const QJsonObject spec{{u"title"_s, title}, {u"date_et"_s, jsTrim(dateEt)}, {u"time_et"_s, jsTrim(timeEt)}, {u"note"_s, jsTrim(note)}};
    bridge_->rpc(this, u"events.add"_s, spec, [this](const EngineReply& r) {
        if (!r.ok) {
            emit customDone(r.error);
            return;
        }
        loadedAt_ = 0;
        load();
        emit customDone({});
    });
}

void EventsStore::removeCustom(const QString& id) {
    bridge_->rpc(this, u"events.remove"_s, QJsonObject{{u"id"_s, id}}, [this](const EngineReply& r) {
        if (!r.ok) {
            emit customDone(r.error);
            return;
        }
        loadedAt_ = 0;
        load();
        emit customDone({});
    });
}

void EventsStore::saveConfig(const QJsonObject& part, std::function<void(const QString&)> done) {
    bridge_->rpc(this, u"events.set_config"_s, QJsonObject{{u"config"_s, part}}, [this, done](const EngineReply& r) {
        if (!r.ok) {
            if (done) done(r.error);
            return;
        }
        if (!list_.isEmpty()) {
            list_[u"config"_s] = r.result.toObject().value("config"_L1);
            rebuild();
        }
        loadedAt_ = 0;
        load();
        if (done) done({});
    });
}

QJsonObject EventsStore::eventById(const QString& id) const {
    for (const QJsonValue& v : allEvents())
        if (v.toObject().value("id"_L1).toString() == id) return v.toObject();
    return {};
}

QString EventsStore::actionsWhen(const QString& id) const {
    const QJsonObject e = eventById(id);
    const double t = now();
    QStringList leads;
    for (double l : leadMinutes(list_.value("config"_L1).toObject())) leads.append(jsNumberToString(l));
    return u"%1(美东 %2),%3。"_s.arg(events::whenText(e.value("at"_L1).toDouble(), t, tz), e.value("time_et"_L1).toString(), events::countdownText(e, t)) +
           (leads.isEmpty() ? u"公布那一刻会弹窗提醒。"_s : u"公布前 %1 分钟会弹窗提醒,公布那一刻再提醒一次。"_s.arg(leads.join(u" / "_s)));
}

QJsonObject EventsStore::hedge(const QJsonObject& spec) const {
    const events::HedgeOut h = events::hedgeInstruction(spec);
    return QJsonObject{{u"text"_s, h.text}, {u"legs"_s, h.legs}, {u"problem"_s, h.problem}};
}

QString EventsStore::hedgeExpiry(const QString& id) const { return events::hedgeExpiryFor(eventById(id), etToday()); }

bool EventsStore::outsideRth() const {
    const QDateTime et = etTime(now());
    const int dow = et.date().dayOfWeek();
    const int minutes = et.time().hour() * 60 + et.time().minute();
    return dow == 6 || dow == 7 || minutes < 9 * 60 + 30 || minutes >= 16 * 60;
}

}  // namespace ibkr::shell
