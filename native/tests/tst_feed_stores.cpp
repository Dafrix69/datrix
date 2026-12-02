// 三路引擎推来的提醒(shell/feed_stores,照 store/playbook.ts、store/quality.ts、store/intel.ts):对着假引擎。
// 剧本:推来的事件弹一条、关着只更新面板、看得见才五秒一读;异动:去重进流水、未读、一批一声一次弹窗、读完列表跟上、
// 同一个错只报一次、开关失败拨回去;情报:入参、没连券商时补拉、持仓被提到的提醒与未读、连着来的合成一次、档案的旧回包不覆盖。
#include "shell/alert_tone.h"
#include "shell/alerter.h"
#include "shell/bridge.h"
#include "shell/consent.h"
#include "shell/feed_stores.h"
#include "shell/popup_rules.h"
#include "shell/status_store.h"
#include "shell_harness.h"

#include <QJsonArray>
#include <QSignalSpy>
#include <QTemporaryDir>

using namespace ibkr;
using namespace ibkr::test;
using namespace Qt::StringLiterals;

namespace {

QJsonObject obj(const char* t) { return QJsonDocument::fromJson(t).object(); }

struct FakeOutputs : shell::AlertOutputs {
    QStringList sounds;
    QList<QPair<QString, QString>> notices;
    void playSound(const QString& name) override { sounds.append(name); }
    bool notify(const QString& t, const QString& b) override {
        notices.append({t, b});
        return true;
    }
};

struct Rig {
    QTemporaryDir dir;
    QString resultsPath = dir.filePath(u"results.json"_s);
    shell::EngineClient engine;
    QStringList logs;
    struct Yes : shell::Prompter {
        void ask(const shell::ConfirmBox&, std::function<void(bool)> d) override { d(true); }
    } yes;
    shell::ConsentStore consent{dir.path()};
    shell::Bridge bridge{&engine, &yes, &consent};
    shell::StatusStore status{&engine, 60'000};
    shell::PopupQueue popup;
    FakeOutputs outputs;
    shell::Alerter alerter{&popup, &outputs, QString()};
    QSignalSpy fed{&alerter, &shell::Alerter::notified};
    QJsonObject results;

    Rig() : engine(fakeEngine({{u"FAKE_STATUS"_s, u"{\"broker_connected\":true}"_s}, {u"FAKE_LOG_PARAMS"_s, u"1"_s}, {u"FAKE_RESULTS_FILE"_s, resultsPath}}), 40) {
        QObject::connect(&engine, &shell::EngineClient::logLine, [this](const QString& l) { logs.append(l); });
    }
    ~Rig() {
        shell::StopOptions o;
        o.drainMs = 0;
        stopSync(engine, o);
    }
    void set(const QString& method, const QJsonObject& result) {
        results.insert(method, result);
        QFile f(resultsPath);
        QVERIFY(f.open(QIODevice::WriteOnly));
        f.write(QJsonDocument(results).toJson());
    }
    int calls(const QString& method) const { return int(logs.filter(u"[fake] "_s + method + u' ').size()); }
};

const char* kPush = R"({"snapshot":{"symbol":"SPX","state":"B2"},"events":[{"kind":"enter","state":"B2","level":7745.5,"price":7746.25,"at":1792332300000}]})";

const char* kQuality = R"({"stocks":[
    {"id":"q1","symbol":"NVDA","enabled":1,"events":[{"id":"e1","title":"NVDA 放量","text":"t1","at":100},{"id":"e2","title":"NVDA 急涨","text":"t2","at":300}]},
    {"id":"q2","symbol":"AMD","enabled":1}],
    "config":{"burst":3},"monitor":{"beat_at":5},"max":25})";

}  // namespace

class TestFeedStores : public QObject {
    Q_OBJECT
private slots:
    // ---------------------------------------------------------------- 日内剧本
    void playbookPushAnnounces() {
        Rig rig;
        shell::PlaybookStore pb(&rig.bridge, &rig.alerter, QString());
        pb.onEngineEvent(u"playbook"_s, obj(kPush));
        QCOMPARE(pb.snap()[u"state"].toString(), u"B2"_s);
        QCOMPARE(rig.outputs.sounds.size(), 1);
        QCOMPARE(rig.outputs.sounds.at(0), shell::tone::soundFor(u"up"_s));
        QCOMPARE(rig.popup.items().size(), 1);
        const QJsonObject item = rig.popup.items().at(0).toObject();
        QCOMPARE(item[u"id"].toString(), u"playbook:enter:B2:7745.5:1792332300000"_s);
        QCOMPARE(item[u"title"].toString(), u"SPX 站上 7745.50,进入 B2 上沿扩展"_s);
        QCOMPARE(item[u"body"].toString(), u"现价 7746.25 · 美东 10:05"_s);
        QCOMPARE(item[u"page"].toString(), u"trade"_s);
        QCOMPARE(rig.fed.size(), 0);  // 剧本不进通知流

        // 提醒关着:面板照样更新,不响不弹
        pb.setAlert(false);
        QJsonObject next = obj(kPush);
        next[u"snapshot"] = obj(R"({"symbol":"SPX","state":"R"})");
        pb.onEngineEvent(u"playbook"_s, next);
        QCOMPARE(pb.snap()[u"state"].toString(), u"R"_s);
        QCOMPARE(rig.outputs.sounds.size(), 1);
    }

    void playbookPollsOnlyWhenVisible() {
        Rig rig;
        rig.set(u"options.playbook"_s, obj(R"({"state":"none"})"));
        shell::PlaybookStore pb(&rig.bridge, &rig.alerter, QString());
        double clock = 1'000'000;
        pb.now = [&clock] { return clock; };
        pb.tick();
        QTest::qWait(80);
        QCOMPARE(rig.calls(u"options.playbook"_s), 0);
        pb.setVisible(true);
        QTRY_COMPARE(rig.calls(u"options.playbook"_s), 1);
        QTRY_COMPARE(pb.snap()[u"state"].toString(), u"none"_s);
        clock += 4'000;
        pb.tick();
        QTest::qWait(80);
        QCOMPARE(rig.calls(u"options.playbook"_s), 1);
        clock += 1'000;
        pb.tick();
        QTRY_COMPARE(rig.calls(u"options.playbook"_s), 2);

        rig.set(u"options.playbook_set"_s, obj(R"({"__error":"不在交易日"})"));
        QSignalSpy done(&pb, &shell::PlaybookStore::enabledDone);
        pb.setEnabled(true);
        QTRY_COMPARE(done.size(), 1);
        QCOMPARE(done.at(0).at(0).toString(), u"不在交易日"_s);
        QVERIFY(rig.logs.contains(u"[fake] options.playbook_set {\"enabled\":true}"_s));
    }

};

QTEST_GUILESS_MAIN(TestFeedStores)
#include "tst_feed_stores.moc"
