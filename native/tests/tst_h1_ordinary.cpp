// handlers1 簇·普通域:rpc/handlers/{connection,settings,system}.ts(轻量对拍) 的 C++ 版对拍(钱路径)。期望值由原 handler 现跑(fixtures/gen_handlers1_ordinary.mjs),脚本与世界见 handlers1_world.h。
#include "handlers1_world.h"

#include <QTest>

using namespace Qt::StringLiterals;

class TestH1Ordinary : public QObject {
    Q_OBJECT

private slots:
    void initTestCase() { qputenv("DAFRI_PROMPT_DIR", QByteArray(IBKR_PROMPTS_DIR)); }

    H1_SCENARIOS(ordinary, u"handlers1_ordinary.json"_s)
};

QTEST_GUILESS_MAIN(TestH1Ordinary)
#include "tst_h1_ordinary.moc"
