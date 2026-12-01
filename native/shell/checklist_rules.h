// 交易页右栏的「盘前清单」:固定的核对条目与当天勾选的口径。纯计算,不读盘、不看钟。
//
// 条目是一般性的市场机制与惯例,不是拿本项目数据检验过的结论,所以不带数字阈值;它只让人逐条过一遍,
// 不挡单、不发单、不改任何提醒。勾选只记当天(美东日期):换了一天就从头来。
#pragma once

#include <QJsonArray>
#include <QJsonObject>
#include <QString>
#include <QStringList>

namespace ibkr::shell::checklist {

/// 分节与条目:[{ id, title, items: [{ id, text }] }]。条目 id 写进本机设置,只增不改(改了字面的意思就换一个 id)
QJsonArray sections();
/// 面板最下面那一句:这些条目是什么、不是什么
QString scopeNote();
/// 全部条目 id,按显示顺序
QStringList knownIds();

/// 本机存的那一串(逗号分隔的 id)读成勾选:不认识的 id 丢掉,重复的只留一个,顺序同 knownIds
QStringList decode(const QString& raw);
QString encode(const QStringList& done);
/// 勾上 / 去掉一条;id 不认识时原样返回
QStringList toggled(const QStringList& done, const QString& id, bool on);

/// 界面那一份:{ date, dateText, progress, done, total, scope,
///   sections: [{ id, title, progress, done, total, items: [{ id, text, done }] }] }
QJsonObject model(const QString& etDate, const QStringList& done);

}  // namespace ibkr::shell::checklist
