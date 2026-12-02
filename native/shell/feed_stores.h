// 三路"引擎报出来、不看当前在哪一页"的提醒(React 版 store/playbook.ts、store/quality.ts、store/intel.ts)。
//   · PlaybookStore:SPX 日内剧本。引擎报出事件(进入 / 失效 / 穿过加速档)时当场推过来;面板看得见时五秒读一次整份。
//   · QualityStore:优质股追踪的列表、阈值、心跳,以及异动提醒的落地(提示音 + 弹窗 + 通知流 + 侧栏未读数)。检测全在引擎里。
//   · IntelStore:信息链路的时间线(60 秒一拉,引擎推来新东西 2 秒后再拉)、标的档案(开着时 15 秒一刷)、
//     信任的人提到持仓的票时的提醒。
// 声音与弹窗跟 Alerter 的两个开关走;"人就在这一页、窗口也在前台"由 seeing 回答(壳给)。
#pragma once

#include <QJsonArray>
#include <QJsonObject>
#include <QObject>
#include <QStringList>
#include <QTimer>

#include <functional>

namespace ibkr::shell {

class Alerter;
class Bridge;
class StatusStore;

class PlaybookStore : public QObject {
    Q_OBJECT
    /// 引擎的 options.playbook 那一份;还没读到是 null
    Q_PROPERTY(QJsonValue snap READ snap NOTIFY changed)
    Q_PROPERTY(QString failure READ failure NOTIFY changed)
    /// 过线时提醒。偏好记在本机(React 版 localStorage 的 dafri-playbook-alert),默认开
    Q_PROPERTY(bool alertOn READ alertOn WRITE setAlert NOTIFY changed)

public:
    static constexpr double kRefreshMs = 5'000;

    PlaybookStore(Bridge* bridge, Alerter* alerter, QString settingsPath, QObject* parent = nullptr);
    QJsonValue snap() const { return snap_; }
    QString failure() const { return failure_; }
    bool alertOn() const { return alertOn_; }
    void start();
    void tick();
    Q_INVOKABLE void load();
    /// 面板挂上 / 卸下时调:看得见才轮询
    Q_INVOKABLE void setVisible(bool on);
    void setAlert(bool on);
    /// 开关引擎里的那个循环;结果走 enabledDone(没改成的原因,改成了是空)
    Q_INVOKABLE void setEnabled(bool on);
    void onEngineEvent(const QString& event, const QJsonValue& data);

    std::function<double()> now;

signals:
    void changed();
    void enabledDone(const QString& problem);

private:
    void announce(const QString& symbol, const QJsonObject& event);

    Bridge* bridge_;
    Alerter* alerter_;
    QString settingsPath_;
    QTimer timer_;
    QJsonValue snap_ = QJsonValue::Null;
    QString failure_;
    bool alertOn_ = true;
    bool inFlight_ = false;
    double last_ = 0;
    bool visible_ = false;
    bool started_ = false;
};

}  // namespace ibkr::shell
