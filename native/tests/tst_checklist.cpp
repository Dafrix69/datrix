// 盘前清单(shell/checklist_rules、shell/checklist_store):条目 id 不重复、勾选的读写、只记当天(美东日期)。
// 钟是测试给的,不读墙上时间。
#include "shell/checklist_rules.h"
#include "shell/checklist_store.h"

#include <QDateTime>
#include <QJsonArray>
#include <QSet>
#include <QSettings>
#include <QSignalSpy>
#include <QTemporaryDir>
#include <QTest>
#include <QTimeZone>

using namespace ibkr::shell;
using namespace Qt::StringLiterals;

namespace {

/// 美东某天某时刻的毫秒时间戳
double et(int y, int m, int d, int hh, int mm) {
    return double(QDateTime(QDate(y, m, d), QTime(hh, mm), QTimeZone("America/New_York")).toMSecsSinceEpoch());
}

}  // namespace

class TstChecklist : public QObject {
    Q_OBJECT
private slots:
    // ---------------------------------------------------------------- 条目
    void idsAreUniqueAndPrefixed() {
        const QStringList ids = checklist::knownIds();
        QVERIFY(!ids.isEmpty());
        QCOMPARE(QSet<QString>(ids.begin(), ids.end()).size(), ids.size());
        const QJsonArray all = checklist::sections();
        QSet<QString> sectionIds;
        for (const QJsonValue& sv : all) {
            const QJsonObject s = sv.toObject();
            const QString sid = s[u"id"].toString();
            QVERIFY(!sid.isEmpty());
            QVERIFY(!sectionIds.contains(sid));
            sectionIds.insert(sid);
            QVERIFY(!s[u"title"].toString().isEmpty());
            QVERIFY(!s[u"items"].toArray().isEmpty());
            for (const QJsonValue& iv : s[u"items"].toArray()) {
                const QJsonObject i = iv.toObject();
                // 条目 id 以所在分节的 id 打头;存进设置时用逗号分隔,所以 id 里不能有逗号
                QVERIFY(i[u"id"].toString().startsWith(sid + u'.'));
                QVERIFY(!i[u"id"].toString().contains(u','));
                QVERIFY(!i[u"text"].toString().isEmpty());
            }
        }
    }

    // ---------------------------------------------------------------- 勾选的读写
    void decodeDropsUnknownAndKeepsDisplayOrder() {
        const QStringList ids = checklist::knownIds();
        const QString raw = ids.at(3) + u",not-an-item,"_s + ids.at(0) + u',' + ids.at(3);
        QCOMPARE(checklist::decode(raw), (QStringList{ids.at(0), ids.at(3)}));
        QCOMPARE(checklist::decode(QString()), QStringList{});
        QCOMPARE(checklist::encode({ids.at(3), ids.at(0)}), ids.at(0) + u',' + ids.at(3));
    }

    void toggledAddsRemovesAndIgnoresUnknown() {
        const QStringList ids = checklist::knownIds();
        QStringList done = checklist::toggled({}, ids.at(2), true);
        QCOMPARE(done, QStringList{ids.at(2)});
        done = checklist::toggled(done, ids.at(2), true);
        QCOMPARE(done, QStringList{ids.at(2)});
        done = checklist::toggled(done, ids.at(1), true);
        QCOMPARE(done, (QStringList{ids.at(1), ids.at(2)}));
        QCOMPARE(checklist::toggled(done, u"not-an-item"_s, true), done);
        QCOMPARE(checklist::toggled(done, ids.at(2), false), QStringList{ids.at(1)});
    }

    void modelCountsPerSectionAndOverall() {
        const QJsonArray all = checklist::sections();
        const QString first = all.at(0).toObject()[u"items"].toArray().at(0).toObject()[u"id"].toString();
        const QString other = all.at(1).toObject()[u"items"].toArray().at(1).toObject()[u"id"].toString();
        const QJsonObject m = checklist::model(u"2026-11-27"_s, {first, other});
        const int total = int(checklist::knownIds().size());
        QCOMPARE(m[u"date"].toString(), u"2026-11-27"_s);
        QCOMPARE(m[u"dateText"].toString(), u"美东 2026-11-27"_s);
        QCOMPARE(m[u"done"].toInt(), 2);
        QCOMPARE(m[u"total"].toInt(), total);
        QCOMPARE(m[u"progress"].toString(), u"2 / %1"_s.arg(total));
        QCOMPARE(m[u"scope"].toString(), checklist::scopeNote());
        const QJsonArray secs = m[u"sections"].toArray();
        QCOMPARE(secs.size(), all.size());
        QCOMPARE(secs.at(0).toObject()[u"done"].toInt(), 1);
        QCOMPARE(secs.at(1).toObject()[u"done"].toInt(), 1);
        QCOMPARE(secs.at(2).toObject()[u"done"].toInt(), 0);
        QCOMPARE(secs.at(0).toObject()[u"items"].toArray().at(0).toObject()[u"done"].toBool(), true);
        QCOMPARE(secs.at(0).toObject()[u"items"].toArray().at(1).toObject()[u"done"].toBool(), false);
        const int secTotal = int(all.at(0).toObject()[u"items"].toArray().size());
        QCOMPARE(secs.at(0).toObject()[u"progress"].toString(), u"1 / %1"_s.arg(secTotal));
    }

    // ---------------------------------------------------------------- store
    void togglePersistsAndReloadsSameDay() {
        QTemporaryDir tmp;
        const QString path = tmp.filePath(u"qt-settings.ini"_s);
        const QStringList ids = checklist::knownIds();
        double now = et(2026, 11, 27, 9, 0);
        {
            ChecklistStore store(path, [&now] { return now; });
            QCOMPARE(store.date(), u"2026-11-27"_s);
            QSignalSpy spy(&store, &ChecklistStore::changed);
            store.toggle(ids.at(4), true);
            store.toggle(ids.at(0), true);
            store.toggle(ids.at(0), true);  // 已经勾着:什么都不变
            store.toggle(u"not-an-item"_s, true);
            QCOMPARE(spy.count(), 2);
            QCOMPARE(store.done(), (QStringList{ids.at(0), ids.at(4)}));
        }
        QCOMPARE(QSettings(path, QSettings::IniFormat).value("checklist/date").toString(), u"2026-11-27"_s);
        now = et(2026, 11, 27, 15, 30);
        ChecklistStore again(path, [&now] { return now; });
        QCOMPARE(again.done(), (QStringList{ids.at(0), ids.at(4)}));
        QCOMPARE(again.model()[u"done"].toInt(), 2);
    }

    void anotherEtDayStartsEmpty() {
        QTemporaryDir tmp;
        const QString path = tmp.filePath(u"qt-settings.ini"_s);
        const QStringList ids = checklist::knownIds();
        double now = et(2026, 11, 27, 15, 0);
        {
            ChecklistStore store(path, [&now] { return now; });
            store.toggle(ids.at(1), true);
        }
        now = et(2026, 11, 30, 8, 0);
        ChecklistStore next(path, [&now] { return now; });
        QCOMPARE(next.date(), u"2026-11-30"_s);
        QCOMPARE(next.done(), QStringList{});
    }

    void dayIsEasternNotUtc() {
        // 美东 11-27 20:30 已经是 UTC 的 11-28:还算 27 日这一天
        QTemporaryDir tmp;
        double now = et(2026, 11, 27, 20, 30);
        ChecklistStore store(tmp.filePath(u"qt-settings.ini"_s), [&now] { return now; });
        QCOMPARE(store.date(), u"2026-11-27"_s);
    }

    void refreshRollsOverAtEtMidnight() {
        QTemporaryDir tmp;
        const QString path = tmp.filePath(u"qt-settings.ini"_s);
        const QStringList ids = checklist::knownIds();
        double now = et(2026, 11, 27, 23, 59);
        ChecklistStore store(path, [&now] { return now; });
        store.toggle(ids.at(0), true);
        QSignalSpy spy(&store, &ChecklistStore::changed);
        store.refresh();
        QCOMPARE(spy.count(), 0);
        now = et(2026, 11, 28, 0, 1);
        store.refresh();
        QCOMPARE(spy.count(), 1);
        QCOMPARE(store.date(), u"2026-11-28"_s);
        QCOMPARE(store.done(), QStringList{});
        QCOMPARE(QSettings(path, QSettings::IniFormat).value("checklist/date").toString(), u"2026-11-28"_s);
        QCOMPARE(QSettings(path, QSettings::IniFormat).value("checklist/done").toString(), QString());
    }

    void toggleAfterMidnightLandsOnTheNewDay() {
        QTemporaryDir tmp;
        const QStringList ids = checklist::knownIds();
        double now = et(2026, 11, 27, 22, 0);
        ChecklistStore store(tmp.filePath(u"qt-settings.ini"_s), [&now] { return now; });
        store.toggle(ids.at(0), true);
        now = et(2026, 11, 28, 9, 0);
        store.toggle(ids.at(1), true);
        QCOMPARE(store.date(), u"2026-11-28"_s);
        QCOMPARE(store.done(), QStringList{ids.at(1)});
    }

    void resetClearsToday() {
        QTemporaryDir tmp;
        const QString path = tmp.filePath(u"qt-settings.ini"_s);
        const QStringList ids = checklist::knownIds();
        double now = et(2026, 11, 27, 10, 0);
        ChecklistStore store(path, [&now] { return now; });
        store.toggle(ids.at(0), true);
        store.toggle(ids.at(5), true);
        QSignalSpy spy(&store, &ChecklistStore::changed);
        store.reset();
        store.reset();  // 已经空了:不再发信号
        QCOMPARE(spy.count(), 1);
        QCOMPARE(store.done(), QStringList{});
        ChecklistStore again(path, [&now] { return now; });
        QCOMPARE(again.done(), QStringList{});
    }

    void emptyPathKeepsInMemoryOnly() {
        const QStringList ids = checklist::knownIds();
        double now = et(2026, 11, 27, 10, 0);
        ChecklistStore store(QString(), [&now] { return now; });
        store.toggle(ids.at(0), true);
        QCOMPARE(store.done(), QStringList{ids.at(0)});
    }
};

QTEST_GUILESS_MAIN(TstChecklist)
#include "tst_checklist.moc"
