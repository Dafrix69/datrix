import sys,re,subprocess,datetime as dt,os
S=sys.argv[1]; OUT=sys.argv[2]
C=os.path.join(S,'cal'); B=os.path.join(S,'bin')
def run(script,*a): return subprocess.run([sys.executable,'-I',os.path.join(B,script),*a],capture_output=True,text=True,check=True).stdout
def text(f): return re.sub(r'\s+',' ',run('h2t.py',os.path.join(C,f)))
WB='https://web.archive.org/web/'
WD=['Monday','Tuesday','Wednesday','Thursday','Friday','Saturday','Sunday']; WDC='一二三四五六日'
MON=['January','February','March','April','May','June','July','August','September','October','November','December']
def D(s): return dt.date.fromisoformat(s)
def long(d,zero=False): return f"{MON[d.month-1]} {d.day:02d}, {d.year}" if zero else f"{MON[d.month-1]} {d.day}, {d.year}"

# ---------- FOMC ----------
cal=run('cal.py',os.path.join(C,'wbcal2023.htm'))
label={}
year=None
for l in cal.splitlines():
    m=re.match(r'##### (\d{4}) FOMC',l)
    if m: year=m.group(1); continue
    m=re.match(r'\s+(.+?) \| (.+?) \| \[(.*)\]',l)
    if m and year:
        for i in re.findall(r'monetary(\w+)\.htm',m.group(3)): label[i]=f"{m.group(1)} {m.group(2)}, {year}"
pr={}
for l in run('pr.py',os.path.join(C,'pr')).splitlines():
    i,size,snap,date,rel,title=[x.strip() for x in l.split('|')]
    d=D(f"{i[:4]}-{i[4:6]}-{i[6:8]}")
    assert date==long(d,True), (i,date)           # page header date == id date
    assert rel.startswith('For release at'), (i,rel)
    assert i in label, i                           # present on the calendars page
    pr[i]=dict(d=d,snap=snap,time=rel.replace('For release at ','').strip(),title=title.replace('Federal Reserve Board - ',''))
assert len(pr)==50
SPECIAL={ # id: (kind, list, note)
 '20191011a':('非例行(10-04 视频会议)','NONRATE','不是利率决议:宣布购买国库券并延长回购操作;利率区间不变。声明在会后一周(周五)盘前… 实为盘中 11:00 发布'),
 '20200303a':('非例行/紧急','FOMC','紧急降息 50bp 至 1.00–1.25%;历史页记会议为 3-02,声明 3-03(周二)盘中发布'),
 '20200315a':('非例行/紧急','SUNDAY','紧急降息 100bp 至 0–0.25% 并启动购债;周日傍晚发布,当天休市'),
 '20200319b':('通讯表决(notation vote)','OTHER','页面标为 Press Release 而非 Statement:与多国央行设立临时美元互换额度;非利率决议;盘前'),
 '20200323a':('通讯表决(notation vote)','NONRATE','标题为「FOMC statement」但不是利率决议:宣布按需购买国债与 MBS(不设上限);周一盘前'),
 '20200331a':('通讯表决(notation vote)','OTHER','页面标为 Press Release:设立临时 FIMA 回购便利;非利率决议;盘前'),
 '20200827a':('通讯表决(notation vote)','OTHER','修订《长期目标与货币政策策略声明》(平均通胀目标);非利率决议;盘前(开盘前 20 分钟)'),
}
SPECIAL['20191011a']=('非例行(10-04 unscheduled)','NONRATE','不是利率决议:宣布购买国库券并延长回购操作,利率区间不变;会后一周的周五盘中发布')
def session(t):
    m=re.match(r'(\d+):(\d+) ([ap])\.m\.',t); h=int(m.group(1))%12+(12 if m.group(3)=='p' else 0); mins=h*60+int(m.group(2))
    return '盘前' if mins<570 else ('盘中' if mins<960 else '盘后')
rows=[]; FOMC=[]; NONRATE=[]; OTHER=[]; SUNDAY=[]
for i in sorted(pr):
    p=pr[i]; d=p['d']; kind,lst,note=SPECIAL.get(i,('例行','FOMC',''))
    if kind=='例行': assert p['time'].startswith('2:00 p.m.') and p['title']=='Federal Reserve issues FOMC statement',i
    ses=session(p['time']) if d.weekday()<5 else '休市日(周日)'
    {'FOMC':FOMC,'NONRATE':NONRATE,'OTHER':OTHER,'SUNDAY':SUNDAY}[lst].append(d.isoformat())
    inlist={'FOMC':'`FOMC`','NONRATE':'`FOMC_NONRATE_STATEMENT`','OTHER':'`FOMC_NOTATION_OTHER`','SUNDAY':'不入 `FOMC`;次一交易日入 `FOMC_EMERGENCY_NEXT`'}[lst]
    rows.append(f"| {d.isoformat()} | 周{WDC[d.weekday()]} | {label[i]} | {kind} | {p['time']} | {ses} | {inlist} | {note} | [monetary{i}]({WB}{p['snap']}/https://www.federalreserve.gov/newsevents/pressreleases/monetary{i}.htm) |")

# ---------- holidays / half days ----------
NY={'2018':('nyse2018.htm','20180530110957'),'2019':('nyse2019.htm','20190527225819'),'2020':('nyse2020.htm','20200530191718'),
    '2021':('nyse20211001.htm','20211005112436'),'2022':('nyse2022.htm','20220601133900'),'2023':('nyse2023.htm','20230601084000')}
NQ={'2018':('nq2018.htm','20181124173532'),'2019':('nq2019.htm','20190601174453'),'2020':('nq2020.htm','20200530191653'),
    '2021':('nq2021.htm','20211006110534'),'2022':('nq2022.htm','20220808141638'),'2023':('nq2023.htm','20230601083950')}
NYT={y:text(f) for y,(f,_) in NY.items()}; NQT={y:text(f) for y,(f,_) in NQ.items()}
HOL=[('2018-01-01',"New Year's Day"),('2018-01-15','Martin Luther King, Jr. Day'),('2018-02-19',"Washington's Birthday"),('2018-03-30','Good Friday'),('2018-05-28','Memorial Day'),('2018-07-04','Independence Day'),('2018-09-03','Labor Day'),('2018-11-22','Thanksgiving Day'),('2018-12-05','National Day of Mourning (George H.W. Bush) — 特殊休市'),('2018-12-25','Christmas'),
('2019-01-01',"New Year's Day"),('2019-01-21','Martin Luther King, Jr. Day'),('2019-02-18',"Washington's Birthday"),('2019-04-19','Good Friday'),('2019-05-27','Memorial Day'),('2019-07-04','Independence Day'),('2019-09-02','Labor Day'),('2019-11-28','Thanksgiving Day'),('2019-12-25','Christmas'),
('2020-01-01',"New Year's Day"),('2020-01-20','Martin Luther King, Jr. Day'),('2020-02-17',"Washington's Birthday"),('2020-04-10','Good Friday'),('2020-05-25','Memorial Day'),('2020-07-03','Independence Day (observed)'),('2020-09-07','Labor Day'),('2020-11-26','Thanksgiving Day'),('2020-12-25','Christmas Day'),
('2021-01-01',"New Year's Day"),('2021-01-18','Martin Luther King, Jr. Day'),('2021-02-15',"Washington's Birthday"),('2021-04-02','Good Friday'),('2021-05-31','Memorial Day'),('2021-07-05','Independence Day (observed)'),('2021-09-06','Labor Day'),('2021-11-25','Thanksgiving Day'),('2021-12-24','Christmas Day (observed)'),
('2022-01-17','Martin Luther King, Jr. Day'),('2022-02-21',"Washington's Birthday"),('2022-04-15','Good Friday'),('2022-05-30','Memorial Day'),('2022-06-20','Juneteenth (observed)'),('2022-07-04','Independence Day'),('2022-09-05','Labor Day'),('2022-11-24','Thanksgiving Day'),('2022-12-26','Christmas Day (observed)'),
('2023-01-02',"New Year's Day (observed)"),('2023-01-16','Martin Luther King, Jr. Day'),('2023-02-20',"Washington's Birthday"),('2023-04-07','Good Friday'),('2023-05-29','Memorial Day'),('2023-06-19','Juneteenth')]
HALFD=[('2018-07-03','独立日前一天'),('2018-11-23','感恩节次日'),('2018-12-24','圣诞前夜'),('2019-07-03','独立日前一天'),('2019-11-29','感恩节次日'),('2019-12-24','圣诞前夜'),('2020-11-27','感恩节次日'),('2020-12-24','圣诞前夜'),('2021-11-26','感恩节次日'),('2022-11-25','感恩节次日')]
ICE=f"[ICE 新闻稿 2018-12-01]({WB}20250108195503/https://ir.theice.com/press/news-details/2018/New-York-Stock-Exchange-to-Honor-President-George-H-W-Bush/default.aspx)"
icet=text('ice.htm'); assert 'will be closed on Wednesday, December 5, 2018 in observance of the National Day of Mourning' in icet
hrows=[]; HOLI=[]
for s,name in HOL:
    d=D(s); y=s[:4]; assert d.weekday()<5
    if s=='2018-12-05':
        ny=ICE+'(原文:NYSE Group markets「will be closed on Wednesday, December 5, 2018」)'; nq='未核实(Nasdaq 日历快照 [Q18] 早于公告、之后的快照已翻到 2019;仅见二手报道)'
    else:
        k=f"{WD[d.weekday()]}, {MON[d.month-1]} {d.day}"; assert k in NYT[y],(s,k); ny=f"[N{y[2:]}]「{k}」"
        m=re.search(re.escape(long(d))+r' \| [^|]+ \| Closed',NQT[y]); assert m,(s,'nq'); nq=f"[Q{y[2:]}] Closed"
    HOLI.append(s); hrows.append(f"| {s} | 周{WDC[d.weekday()]} | {name} | {ny} | {nq} |")
arows=[]; HALF=[]
for s,name in HALFD:
    d=D(s); y=s[:4]; assert d.weekday()<5 and s not in HOLI
    k=f"{WD[d.weekday()]}, {long(d)}"
    m=re.search(r'Each market will close early at 1:00 p\.m\.[^*]*?'+re.escape(k),NYT[y]); assert m,(s,k)
    m=re.search(re.escape(long(d))+r' \| [^|]+ \| 1:00 p\.m\.',NQT[y]); assert m,(s,'nq')
    HALF.append(s); arows.append(f"| {s} | 周{WDC[d.weekday()]} | {name} | 13:00 ET(期权 13:15) | [N{y[2:]}] 脚注「close early at 1:00 p.m. … {k}」 | [Q{y[2:]}] 1:00 p.m. |")
# negative checks (no half day adjacent to observed holidays; outside-range)
for s in ['2020-07-02','2021-07-02','2021-12-23','2022-12-23','2022-07-01']:
    d=D(s); y=s[:4]; assert f"{WD[d.weekday()]}, {long(d)}" not in NYT[y] and long(d)+' |' not in NQT[y], s
assert 'Monday, July 3, 2023' in NYT['2023']
assert 'January 1, 2022' not in NQT['2022'] and re.search(r'New Years Day \| —',NYT['2022'])
assert re.search(r'Juneteenth National Independence Day \| — \|',NYT['2021']) and 'June 18, 2021' not in NQT['2021']

# next trading day after Sunday statements
def nxt(s):
    d=D(s)+dt.timedelta(1)
    while d.weekday()>4 or d.isoformat() in HOLI: d+=dt.timedelta(1)
    return d.isoformat()
NEXT=[nxt(s) for s in SUNDAY]
# ---------- validation ----------
for name,L in [('FOMC',FOMC),('HALF',HALF),('HOLI',HOLI),('NONRATE',NONRATE),('OTHER',OTHER),('NEXT',NEXT)]:
    assert L==sorted(L) and len(L)==len(set(L)),name
    for s in L:
        assert re.fullmatch(r'\d{4}-\d\d-\d\d',s) and '2018-01-01'<=s<='2023-06-30',(name,s)
        if name!='HOLI': assert D(s).weekday()<5 and s not in HOLI,(name,s)
assert not set(FOMC)&set(HALF)
print('counts',len(FOMC),len(HALF),len(HOLI),NONRATE,OTHER,SUNDAY,NEXT,file=sys.stderr)
def lit(n,L):
    out=f"{n} = [\n"
    for i in range(0,len(L),6): out+="    "+", ".join(f"'{x}'" for x in L[i:i+6])+",\n"
    return out+"]\n"
srcs=[("F18","federalreserve.gov FOMC 历史材料 2018",f"{WB}20241226045200/https://www.federalreserve.gov/monetarypolicy/fomchistorical2018.htm"),
("F19","federalreserve.gov FOMC 历史材料 2019",f"{WB}20260306212732/https://www.federalreserve.gov/monetarypolicy/fomchistorical2019.htm"),
("F20","federalreserve.gov FOMC 历史材料 2020",f"{WB}20260810195049/https://www.federalreserve.gov/monetarypolicy/fomchistorical2020.htm"),
("FC","federalreserve.gov FOMC 会议日历页(2023-08-02 快照,含 2018–2023 六年)",f"{WB}20230802010205/https://www.federalreserve.gov/monetarypolicy/fomccalendars.htm")]
for y in NY: srcs.append((f"N{y[2:]}",f"nyse.com Holidays & Trading Hours({NY[y][1][:8]} 快照)",f"{WB}{NY[y][1]}/https://www.nyse.com/markets/hours-calendars"))
for y in NQ: srcs.append((f"Q{y[2:]}",f"nasdaqtrader.com Holiday Schedule({NQ[y][1][:8]} 快照)",f"{WB}{NQ[y][1]}/http://www.nasdaqtrader.com/Trader.aspx?id=Calendar"))
srcs.append(("ICE","ICE/NYSE 新闻稿 2018-12-01(2018-12-05 休市)",f"{WB}20250108195503/https://ir.theice.com/press/news-details/2018/New-York-Stock-Exchange-to-Honor-President-George-H-W-Bush/default.aspx"))
srcs.append(("BW","同一新闻稿的 Business Wire 版本(发布时间 2018-12-01 12:15 EST)",f"{WB}20191116013437/https://www.businesswire.com/news/home/20181201005020/en/New-York-Stock-Exchange-Honor-President-George"))
nl='\n'
md=f"""# lhist 日历:FOMC 声明日 / 半日市 / 休市日(2018-01-01 – 2023-06-30)

编制日期 2026-11-16。本文件只含日历,不含任何行情数据。所有日期均为美东日期。

## §0 来源与核实状态

**怎么核实的。** 本机到 federalreserve.gov 和 nyse.com 的直连与代理都握手失败(curl exit 35),所以每一条都是对着 **Internet Archive (Wayback Machine) 保存的官方页面快照** 核对的,不是对着线上页面。下表列出实际打开的快照(带时间戳)。表中的日期、星期、发布时间都由脚本从这些页面的原文里解析出来并做断言,不是凭记忆填的:

- FOMC:日期取自声明新闻稿的 URL 编号(`monetaryYYYYMMDD`),并断言等于该新闻稿页眉日期;发布时间取自新闻稿页眉的「For release at …」;会议标签取自 [FC] 日历页;非例行/通讯表决的标注取自 [F19] [F20] [FC]。50 份新闻稿全部打开成功。
- 休市日:断言 NYSE 页面当年列里有「星期, 月 日」原文,且 Nasdaq 页面有「月 日, 年 | … | Closed」。
- 半日市:断言 NYSE 页面脚注「Each market will close early at 1:00 p.m. …」里点名该日期,且 Nasdaq 页面有「… | 1:00 p.m.」。

| 代号 | 页面 | 实际打开的快照 |
|---|---|---|
{nl.join(f"| [{k}] | {n} | {u} |" for k,n,u in srcs)}

**核实状态。**

- §1 FOMC:50 条全部在官方页面(快照)核实,含发布时间。
- §2 半日市:10 条全部在 NYSE 与 Nasdaq 两家页面(快照)核实。
- §3 休市日:52 条。51 条常规假日在 NYSE 与 Nasdaq 两家页面核实。2018-12-05 的 NYSE 一侧由 ICE 官方新闻稿 [ICE] 核实;**Nasdaq 一侧未核实**(只见到二手报道的搜索结果,没有打开 Nasdaq 自己的公告)。
- **局限:** 交易所的假日页是事前公布的日程,不能证明「此外没有别的临时休市」。本区间内我知道的临时休市只有 2018-12-05;「没有其他临时全天休市 / 临时提前收盘」这句话**未核实**(凭记忆)。回测若有行情数据,应以「当天是否有成交」再对一次。
- 2020 年 3 月的几次全市场熔断(盘中暂停后恢复交易)不属于半日市或休市,本文件不收;熔断的具体日期未在本次核对范围内(未核实)。

**需要知道的口径决定(我定的,可改)。**

1. `FOMC` 列表 = 43 次例行会议的声明日 + 2020-03-03 紧急降息(盘中 10:00 发布),共 44 条。全部是利率决议。
2. 2020-03-15(周日 17:00 EDT 发布)不入 `FOMC`;其后第一个交易日 2020-03-16 放在 `FOMC_EMERGENCY_NEXT`。
3. 官方页面上另有 5 条**不是利率决议**的发布,没有放进 `FOMC`,单列两个列表,需要时自行并入:
   - `FOMC_NONRATE_STATEMENT`:页面标为「Statement」的 2019-10-11(购买国库券,盘中 11:00)和 2020-03-23(不设上限购债,盘前 8:00;标题就是「Federal Reserve issues FOMC statement」)。按任务原话「声明在常规交易时段内或当天发布的交易日」,这两天字面上也符合,是否并入 `FOMC` 请定。
   - `FOMC_NOTATION_OTHER`:页面标为「Press Release」或策略声明的通讯表决:2020-03-19、2020-03-31、2020-08-27。
4. 2020 年 3 月第一次紧急会议:历史页 [F20] 写「March 2 (unscheduled) … Statement (Released March 3, 2020)」,日历页 [FC] 写「March 3 (unscheduled)」。会议在 3-02,声明在 3-03,列表用 3-03。
5. 原定 2020-03-17/18 的例行会议被取消([F20] [FC] 均标 cancelled),所以 2020 年只有 7 次例行会议;2020-03-18 不是 FOMC 日。
6. 2018 年全部 8 次、2019、2020 年除上述以外没有其他非例行会议或电话会议发布声明([F18] [F19] [F20] 的标题逐条列过);2021–2023H1 在 [FC] 上没有任何非例行条目。

## §1 FOMC 声明发布日

「时段」按 9:30–16:00 ET 判定。例行会议的日期是会议第二天。会议标签里的星号是日历页原文,含义为「Meeting associated with a Summary of Economic Projections」。备注里的政策内容均取自对应声明原文。

| 日期 | 星期 | 会议(日历页原文) | 类型 | 声明发布时间(美东,页眉原文) | 时段 | 归入列表 | 备注 | 来源(实际打开的快照) |
|---|---|---|---|---|---|---|---|---|
{nl.join(rows)}

小计:例行 43 条(2018: 8,2019: 8,2020: 7,2021: 8,2022: 8,2023H1: 4);非例行/紧急利率决议 2 条(2020-03-03、2020-03-15);非利率决议的声明或新闻稿 5 条。合计 50 条。

## §2 提前收盘日(13:00 ET 收盘)

| 日期 | 星期 | 说明 | 收盘时间 | NYSE 来源 | Nasdaq 来源 |
|---|---|---|---|---|---|
{nl.join(arows)}

共 10 条。**没有**半日市的几处(已在两家页面上确认该日期未被点名):

- 2020-07-02(周四):7-03 周五补休独立日,前一天全天交易。
- 2021-07-02(周五):7-05 周一补休,前一个交易日全天交易。
- 2021-12-23(周四):12-24 周五补休圣诞,前一天全天交易;2021 年没有圣诞前夜半日。
- 2022 年:7-04 是周一,7-01(周五)全天交易;12-26 周一补休圣诞,12-23(周五)全天交易。2022 年只有感恩节次日一个半日。
- 2023-07-03(周一)是半日市([N23] [Q23]),但在本文件范围(截至 2023-06-30)之外,未列入。

## §3 全天休市日

| 日期 | 星期 | 假日 | NYSE 来源 | Nasdaq 来源 |
|---|---|---|---|---|
{nl.join(hrows)}

共 52 条(2018: 10,2019: 9,2020: 9,2021: 9,2022: 9,2023H1: 6)。说明:

- 2022 年没有元旦休市:1 月 1 日是周六,按 NYSE Rule 7.2 不补休([N22] 表格为「—」并有脚注;[Q22] 无此行)。2021-12-31(周五)在两家日程上都没有列为休市或提前收盘(据此推断为正常交易日)。
- 2021 年没有六月节休市([N21] 2021 列为「—」;[Q21] 无此行);首次休市是 2022-06-20。
- 2018-12-05 见 §0 核实状态。

## §4 机器可读块

```python
# 利率决议声明日:43 次例行会议第二天 + 2020-03-03 紧急降息(盘中发布)。{len(FOMC)} 条。
{lit('FOMC',FOMC)}
# 13:00 ET 提前收盘。{len(HALF)} 条。
{lit('HALF',HALF)}
# 全天休市(工作日)。{len(HOLI)} 条。
{lit('HOLI',HOLI)}
# 周日 / 休市时发布的紧急声明(2020-03-15 17:00 EDT)之后的第一个交易日。
{lit('FOMC_EMERGENCY_NEXT',NEXT)}
# 以下两个列表不是利率决议,默认不在 FOMC 里,见 §0 口径决定 3。
# 页面标为 Statement 的非利率声明(2019-10-11 盘中 11:00;2020-03-23 盘前 8:00)。
{lit('FOMC_NONRATE_STATEMENT',NONRATE)}
# 通讯表决的新闻稿 / 策略声明(均为盘前)。
{lit('FOMC_NOTATION_OTHER',OTHER)}
# 两种口径,二选一:
#   FOMC                     = 只含利率决议(本文件默认)。
#   FOMC_ALL_STATEMENT_DAYS  = 任务原话的字面口径:凡在交易日当天发布了 FOMC 声明的日子
#                              (多出 2019-10-11 与 2020-03-23 两天,均非利率决议)。
FOMC_ALL_STATEMENT_DAYS = sorted(FOMC + FOMC_NONRATE_STATEMENT)
```
"""
open(OUT,'w',encoding='utf-8').write(md)
