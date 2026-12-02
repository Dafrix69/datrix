#include "shell/feed_stores.h"

#include "shell/alert_rules.h"
#include "shell/alerter.h"
#include "shell/bridge.h"
#include "shell/event_rules.h"
#include "shell/jsvalue.h"
#include "shell/playbook_format.h"
#include "shell/status_store.h"

#include <QDateTime>
#include <QJsonDocument>
#include <QRegularExpression>
#include <QSet>
#include <QSettings>

#include <algorithm>
#include <cmath>

using namespace Qt::StringLiterals;

namespace ibkr::shell {

namespace {
double wallClock() { return double(QDateTime::currentMSecsSinceEpoch()); }
/// a ?? null
QJsonValue orNull(const QJsonValue& v) { return v.isUndefined() || v.isNull() ? QJsonValue(QJsonValue::Null) : v; }
}  // namespace

// ================================================================ 日内剧本

PlaybookStore::PlaybookStore(Bridge* bridge, Alerter* alerter, QString settingsPath, QObject* parent)
    : QObject(parent), now(wallClock), bridge_(bridge), alerter_(alerter), settingsPath_(std::move(settingsPath)) {
    if (!settingsPath_.isEmpty()) alertOn_ = QSettings(settingsPath_, QSettings::IniFormat).value(u"playbook/alert"_s, true).toBool();
    timer_.setInterval(1'000);
    connect(&timer_, &QTimer::timeout, this, &PlaybookStore::tick);
}

void PlaybookStore::start() {
    if (started_) return;
    started_ = true;
    timer_.start();
}

void PlaybookStore::announce(const QString& symbol, const QJsonObject& event) {
    if (!alerter_) return;
    const QString tone = playbook::eventTone(event);
    const QJsonObject item{
        {u"id"_s, u"playbook:%1:%2:%3:%4"_s.arg(jsString(event.value("kind"_L1)), jsString(event.value("state"_L1)), jsString(event.value("level"_L1)), jsString(event.value("at"_L1)))},
        {u"kind"_s, u"level"_s},
        {u"symbol"_s, symbol},
        {u"title"_s, playbook::eventTitle(symbol, event)},
        {u"body"_s, playbook::eventBody(event)},
        {u"tone"_s, tone},
        {u"at"_s, event.value("at"_L1)},
        {u"page"_s, u"trade"_s},
    };
    alerter_->popupOrNotify(item, tone);
}

void PlaybookStore::load() {
    if (inFlight_) return;
    inFlight_ = true;
    bridge_->rpc(this, u"options.playbook"_s, QJsonObject{}, [this](const EngineReply& r) {
        inFlight_ = false;
        last_ = now();
        if (r.ok) {
            snap_ = r.result;
            failure_.clear();
        } else {
            failure_ = r.error;
        }
        emit changed();
    });
}

void PlaybookStore::tick() {
    if (visible_ && now() - last_ >= kRefreshMs) load();
}

void PlaybookStore::setVisible(bool on) {
    visible_ = on;
    if (on) load();
}

void PlaybookStore::setAlert(bool on) {
    alertOn_ = on;
    if (!settingsPath_.isEmpty()) QSettings(settingsPath_, QSettings::IniFormat).setValue(u"playbook/alert"_s, on);
    emit changed();
}

void PlaybookStore::setEnabled(bool on) {
    bridge_->rpc(this, u"options.playbook_set"_s, QJsonObject{{u"enabled"_s, on}}, [this](const EngineReply& r) {
        if (!r.ok) return emit enabledDone(r.error);
        snap_ = r.result;
        failure_.clear();
        emit changed();
        emit enabledDone(QString());
    });
}

void PlaybookStore::onEngineEvent(const QString& event, const QJsonValue& data) {
    if (event != u"playbook" || !jsTruthy(data)) return;
    const QJsonValue snapshot = data[u"snapshot"];
    if (jsTruthy(snapshot)) {
        snap_ = snapshot;
        failure_.clear();
        emit changed();
    }
    if (!alertOn_) return;
    const QJsonValue sym = snapshot[u"symbol"];
    const QString symbol = sym.isUndefined() || sym.isNull() ? u"SPX"_s : jsString(sym);
    for (const QJsonValue& e : data[u"events"].toArray()) announce(symbol, e.toObject());
}

}  // namespace ibkr::shell
