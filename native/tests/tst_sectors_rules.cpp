// 「股票池」(shell/sectors_rules)单元测试:板块、行情、价位条、反复碰均线、格式化函数。
#include "shell/sectors_rules.h"

#include <QTest>

using namespace ibkr;
using namespace ibkr::shell;
using namespace Qt::StringLiterals;

class TestSectorsRules : public QObject {
    Q_OBJECT

private slots:
    void emptyState() {
        sectors::PageInput in;
        in.nowMs = 1787320200000.0;
        in.zone = QTimeZone("Asia/Shanghai");
        const QJsonObject page = sectors::pageModel(in);
        QVERIFY(page[u"sectors"_s].toArray().isEmpty());
        const QStringList texts = sectors::pageTexts(page);
        QVERIFY(texts.contains(u"股票池"_s));
        QVERIFY(texts.contains(u"还没有板块。输入一个主题试试,比如「AI 算力」。"_s));
    }

    void rendersSectorWithQuoteAndPriceWatch() {
        sectors::PageInput in;
        in.nowMs = 1787320200000.0;
        in.zone = QTimeZone("Asia/Shanghai");
        in.sectors = QJsonArray{QJsonObject{
            {u"id"_s, u"s1"_s},
            {u"name"_s, u"AI 算力"_s},
            {u"updated_at"_s, u"2026-08-21T13:45:00Z"_s},
            {u"stocks"_s, QJsonArray{QJsonObject{{u"symbol"_s, u"NVDA"_s}, {u"company"_s, u"英伟达"_s}, {u"tag"_s, u"芯片"_s}}}},
        }};
        in.quotes = QJsonObject{{u"NVDA"_s, QJsonObject{{u"last"_s, 219.74}, {u"change_pct"_s, 2.35}}}};
        in.alerts = QJsonObject{
            {u"watches"_s, QJsonArray{QJsonObject{
                               {u"id"_s, u"w1"_s},
                               {u"symbol"_s, u"NVDA"_s},
                               {u"step"_s, 5},
                               {u"levels"_s, QJsonArray{QJsonObject{{u"price"_s, 220}, {u"label"_s, u"Call Wall"_s}}}},
                           }}},
            {u"crossConfirm"_s, u"bar_close"_s},
            {u"touchConfig"_s, QJsonObject{{u"enabled"_s, true}, {u"periods"_s, QJsonArray{20, 60}}, {u"window_days"_s, 10}, {u"min_touches"_s, 3}, {u"band_pct"_s, 0.3}}},
        };
        const QJsonObject page = sectors::pageModel(in);
        const QJsonArray cards = page[u"sectors"_s].toArray();
        QCOMPARE(cards.size(), 1);
        QCOMPARE(cards[0][u"title"_s].toString(), u"AI 算力(1)"_s);
        const QJsonObject row = cards[0][u"rows"_s].toArray()[0].toObject();
        QCOMPARE(row[u"price"_s][u"text"_s].toString(), u"219.74"_s);
        QCOMPARE(row[u"chg"_s][u"text"_s].toString(), u"+2.35%"_s);
        QVERIFY(row[u"priceOn"_s].toBool());
        QVERIFY(row[u"levels"_s].isObject());
        QCOMPARE(page[u"crossConfirm"_s].toBool(), true);
        QVERIFY(page[u"touch"_s].isObject());
        const QStringList texts = sectors::pageTexts(page);
        QVERIFY(texts.contains(u"AI 算力(1)"_s));
        QVERIFY(texts.contains(u"整数关口步长"_s));
        QVERIFY(texts.contains(u"反复碰均线"_s));
    }

    void formats() {
        QCOMPARE(sectors::fmtPrice(QJsonValue(1234.5)), u"1,234.50"_s);
        QCOMPARE(sectors::fmtPrice(QJsonValue(0.0042)), u"0.0042"_s);
        QCOMPARE(sectors::fmtPrice(QJsonValue(0.5)), u"0.50"_s);
        QCOMPARE(sectors::fmtPrice(QJsonValue(0.12345)), u"0.1235"_s);
        QCOMPARE(sectors::fmtPrice(QJsonValue(-12.345)), u"-12.35"_s);
        QCOMPARE(sectors::fmtPrice(QJsonValue()), u"—"_s);
        QCOMPARE(sectors::fmtPrice(QJsonValue(u"12"_s)), u"—"_s);
    }
};

QTEST_GUILESS_MAIN(TestSectorsRules)
#include "tst_sectors_rules.moc"
