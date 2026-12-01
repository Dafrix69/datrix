// 「盘前清单」当天的勾选(条目与口径在 shell/checklist_rules)。
//
// 只在界面进程里:不问引擎、没有 RPC,所以它碰不到发单那条路。勾选记在本机的 qt-settings.ini
// (checklist/date 与 checklist/done),只留一天:存着的日期不是今天(美东)就当没勾过。
#pragma once

#include <QJsonObject>
#include <QObject>
#include <QString>
#include <QStringList>

#include <functional>

namespace ibkr::shell {

class ChecklistStore : public QObject {
    Q_OBJECT
    Q_PROPERTY(QJsonObject model READ model NOTIFY changed)

public:
    /// settingsPath:空 = 不记(只在内存里);now:毫秒时间戳,空 = 墙上时间(测试给固定的钟)
    explicit ChecklistStore(QString settingsPath, std::function<double()> now = {}, QObject* parent = nullptr);

    QJsonObject model() const;
    /// 今天勾了哪些(显示顺序)
    QStringList done() const { return done_; }
    QString date() const { return date_; }

    Q_INVOKABLE void toggle(const QString& id, bool on);
    /// 今天的全部清掉
    Q_INVOKABLE void reset();
    /// 看一眼钟:过了美东午夜就换成新的一天、清空勾选。面板摆着的时候每分钟叫一次,勾选之前也会先叫
    Q_INVOKABLE void refresh();

signals:
    void changed();

private:
    QString today() const;
    void save() const;

    QString settingsPath_;
    std::function<double()> now_;
    QString date_;
    QStringList done_;
};

}  // namespace ibkr::shell
