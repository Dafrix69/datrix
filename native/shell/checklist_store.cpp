#include "shell/checklist_store.h"

#include "shell/checklist_rules.h"
#include "shell/event_rules.h"

#include <QDateTime>
#include <QSettings>

namespace ibkr::shell {

using namespace Qt::StringLiterals;

namespace {
constexpr auto kDateKey = "checklist/date";
constexpr auto kDoneKey = "checklist/done";
}  // namespace

ChecklistStore::ChecklistStore(QString settingsPath, std::function<double()> now, QObject* parent)
    : QObject(parent), settingsPath_(std::move(settingsPath)), now_(std::move(now)) {
    date_ = today();
    // 只在启动时读一次盘:之后以内存里这一份为准(同 trade_composer 的勾选)
    if (settingsPath_.isEmpty()) return;
    const QSettings s(settingsPath_, QSettings::IniFormat);
    if (s.value(QLatin1StringView(kDateKey)).toString() == date_) done_ = checklist::decode(s.value(QLatin1StringView(kDoneKey)).toString());
}

QString ChecklistStore::today() const {
    return events::etDateOf(now_ ? now_() : double(QDateTime::currentMSecsSinceEpoch()));
}

QJsonObject ChecklistStore::model() const { return checklist::model(date_, done_); }

void ChecklistStore::save() const {
    if (settingsPath_.isEmpty()) return;
    QSettings s(settingsPath_, QSettings::IniFormat);
    s.setValue(QLatin1StringView(kDateKey), date_);
    s.setValue(QLatin1StringView(kDoneKey), checklist::encode(done_));
}

void ChecklistStore::refresh() {
    const QString day = today();
    if (day == date_) return;
    date_ = day;
    done_.clear();
    save();
    emit changed();
}

void ChecklistStore::toggle(const QString& id, bool on) {
    // 面板摆了一夜没动:先换到今天,这一下勾的是今天的
    refresh();
    const QStringList next = checklist::toggled(done_, id, on);
    if (next == done_) return;
    done_ = next;
    save();
    emit changed();
}

void ChecklistStore::reset() {
    refresh();
    if (done_.isEmpty()) return;
    done_.clear();
    save();
    emit changed();
}

}  // namespace ibkr::shell
