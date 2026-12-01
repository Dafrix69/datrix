
// 预览页可能以 data: URL 加载(opaque origin),那时 localStorage 会抛 SecurityError,
// app.js 的顶层执行会就此中断。垫一个内存版,行为够用。
(function () {
  var mem = {};
  try { window.localStorage.getItem('probe'); return; } catch { /* 预览台的 data: 页面没有 localStorage */ }
  Object.defineProperty(window, 'localStorage', {
    value: {
      getItem: function (k) { return k in mem ? mem[k] : null; },
      setItem: function (k, v) { mem[k] = String(v); },
      removeItem: function (k) { delete mem[k]; },
      clear: function () { mem = {}; },
    },
    configurable: true,
  });
})();


// ---- 假的 contextBridge:形状照着真的来,数据挑典型值 ----------------------
const RECORDS = [
  {id:'r1', symbol:'NVDA', action:'BUY', quantity:2, account:'模拟', account_masked:'DU***321', is_paper:true, status:'Submitted',
   final_status:'filled', avg_fill_price:5.52, created_at:'2026-08-21T13:41:02Z',
   intent_summary:'限价 5.5 买入 2 张 NVDA 20260821 180 Call', reason:'财报前布局',
   raw_instruction:'买2张英伟达周五180call 限价5.5'},
  {id:'r5', symbol:'SPX', action:'BUY', quantity:1, account:'模拟', account_masked:'DU***321', is_paper:true, status:'ValidatedOnly',
   final_status:null, created_at:'2026-08-21T13:39:40Z', notional_estimate:180,
   intent_summary:'限价 1.8 买入 1 组 SPX 7600/7615/7630 看跌蝴蝶', reason:'本地速记解析', raw_instruction:'1.8 挂15蝴蝶 15CM'},
  {id:'r2', symbol:'AAPL', action:'BUY', quantity:100, account:'模拟', account_masked:'DU***321', is_paper:true, status:'Submitted',
   final_status:null, created_at:'2026-08-21T13:38:55Z',
   intent_summary:'限价 316 买入 100 股 AAPL', reason:'回调到位', raw_instruction:'苹果316买100股'},
  {id:'r3', symbol:'SPY', action:'SELL', quantity:1, account:'模拟', account_masked:'DU***321', is_paper:true,
   final_status:'ibkr_error', created_at:'2026-08-21T13:20:10Z',
   intent_summary:'市价卖出 1 张 SPY Put', reason:'止损',
   rejection:{code:'IBKR_ERROR'}, raw_instruction:'把spy的put平了'},
  {id:'r4', symbol:'TSLA', action:'BUY', quantity:50, account:'模拟', account_masked:'DU***321', is_paper:true,
   final_status:'rejected_by_validator', created_at:'2026-08-21T12:02:00Z',
   intent_summary:'市价买入 50 股 TSLA', reason:'突破', raw_instruction:'特斯拉市价来50股'},
];
const MACRO = {rows:[
  {key:'^GSPC', label:'标普500', fmt:'price', instrument:'SPX', last:7667.84, change_pct:-0.30, source:'tws'},
  {key:'^NDX', label:'纳指100', fmt:'price', instrument:'NDX', last:29431.52, change_pct:-0.06, source:'tws'},
  {key:'^VIX', label:'VIX', fmt:'plain', instrument:'VIX', last:14.62, change_pct:3.11, source:'tws'},
  {key:'^TNX', label:'美债10Y', fmt:'pct', instrument:'TNX', last:4.183, change_pct:-0.41, source:'tws'},
  {key:'GC=F', label:'纽约金', fmt:'price', instrument:'COMEX GC', last:3391.4, change_pct:0.55, source:'tws'},
  {key:'BZ=F', label:'布油', fmt:'price', instrument:'布伦特 BZ', last:67.82, change_pct:-0.47, source:'tws'},
  {key:'BTC-USD', label:'比特币', fmt:'price', instrument:'PAXOS', last:113480, change_pct:1.24, source:'tws'},
], at:1787319720, live_count:7};
// 补充格:只走公开源(没有绿点,小字标「公开源」)
const MACRO_EXTRAS = {rows:[
  {key:'^RUT', label:'罗素2000', fmt:'price', instrument:null, last:2704.06, change_pct:null, source:'public', public_only:true, after:'^NDX'},
  {key:'^VIX9D', label:'VIX 9日', fmt:'plain', instrument:null, last:13.85, change_pct:null, source:'public', public_only:true, after:'^VIX'},
  {key:'^VIX1D', label:'VIX 1日', fmt:'plain', instrument:null, last:11.4, change_pct:null, source:'public', public_only:true, after:'^VIX9D'},
], at:1787319720};

// ---- 优质股追踪 ----------------------------------------------------------------
// 形状照 rpc.ts 的 quality.list:库里的行 + 引擎内存里最近一轮的指标;事件的 at 是秒。
// 时间按"现在"往回推:截图里"最近异动"显示的就是当天的时分秒,和真用时一样。
const Q_NOW = Math.floor(Date.now() / 1000);
const Q_CONFIG = {rvol_tiers:[2,3,5], burst_ratio:4, window_min:5, spike_sigma:4, spike_min_pct:1.0,
  spike_fixed_pct:1.5, day_sigma_tiers:[2,3,4], day_fixed_tiers:[3,5,8], cooldown_min:10, market_adjust:false};
const qEvent = (symbol, kind, direction, tier, ago, value, threshold, sigma, price, change_pct, basis, title, text) => ({
  id: `${symbol}:${kind}:${direction || '-'}:${tier == null ? '-' : tier}:${Q_NOW - ago}`, at: Q_NOW - ago,
  symbol, kind, direction, value, threshold, tier, sigma, price, change_pct, basis, title, text});
// block_share:窗口里最大一步占窗口量的比例(只有样本窗口才有)。引擎判放量看的是去掉这一步之后还有几倍
const qMetrics = (m) => Object.assign({last:null, change_pct:null, rvol:null, burst:null, block_share:0.1, ret_window_pct:null,
  sigma_window_pct:null, sigma_day_pct:null, basis_volume:'avg_volume', basis_sigma:'hist_vol', window_ready:true, delayed:false}, m);
// 价位提醒的盯单:开关(setPoolWatch)会真的往里加 / 删,所以是可变的模块级数组
let WATCHES = [{id:'w1',symbol:'SPY',step:5,enabled:1,last_price:766.78,
    expiry:'',wall:null,levels:[
      {price:765,label:'整数关口',source:'round',kind:'support',state:{armed:true}},
      {price:770,label:'整数关口',source:'round',kind:'resistance',state:{armed:true}}]},
    // 有期权墙的一只:8 个价位,其中两个同价(215)——看梯子的避让
    {id:'w2',symbol:'NVDA',step:5,enabled:1,last_price:219.74,expiry:'2026-09-11',
     wall:{net_gex:1.2e9,gross_gex:3.9e9,net_gex_ratio:0.31,regime:'positive',has_greeks:true,max_pain:{strike:215},pc_ratio_oi:0.86,days_to_expiry:5,spot_source:'quote'},
     levels:[
      {price:230,label:'看涨持仓墙',source:'call_wall',kind:'resistance',state:{armed:true}},
      {price:225,label:'看涨成交墙',source:'call_vol_wall',kind:'resistance',state:{armed:true}},
      {price:220,label:'整数关口',source:'round',kind:'resistance',state:{armed:true}},
      {price:221.3,label:'20日均线',source:'ma20',kind:'resistance',state:{armed:true}},
      {price:218.6,label:'Gamma 翻转',source:'gamma_flip',kind:'neutral',state:{armed:true}},
      {price:215,label:'最大痛点',source:'max_pain',kind:'neutral',state:{armed:true}},
      {price:215,label:'整数关口',source:'round',kind:'support',state:{armed:true}},
      {price:210,label:'看跌持仓墙',source:'put_wall',kind:'support',state:{armed:true}},
      {price:196.4,label:'60日线',source:'ma60',kind:'support',state:{armed:true}}]},
    // 持仓追踪自动建的盯单(origin = tracker):追踪着的 SPX 蝶的标的。标的止损 7700 正好压在下方持仓墙上
    {id:'w3',symbol:'SPX',step:0,enabled:1,last_price:7722.35,expiry:'20261008',origin:'tracker',
     wall:{net_gex:-1.26e8,gross_gex:1.07e9,net_gex_ratio:-0.118,regime:'negative',has_greeks:true,max_pain:{strike:7725},pc_ratio_oi:1.12,days_to_expiry:0.3,spot_source:'quote'},
     levels:[
      {price:7680,label:'下方成交墙',source:'put_vol_wall',kind:'support',state:{armed:true}},
      {price:7690.4,label:'20日线',source:'ma20',kind:'support',state:{armed:true}},
      {price:7700,label:'下方持仓墙 + 整数关口 7700',source:'put_wall',kind:'support',state:{armed:true}},
      {price:7725,label:'最大痛点',source:'max_pain',kind:'pivot',state:{armed:true}},
      {price:7735,label:'Gamma 翻转位',source:'gamma_flip',kind:'pivot',state:{armed:true}},
      {price:7750,label:'上方持仓墙 + 整数关口 7750',source:'call_wall',kind:'resistance',state:{armed:true}},
      {price:7775,label:'上方成交墙',source:'call_vol_wall',kind:'resistance',state:{armed:true}}]},
    // 没在追踪的空头 TSLA:新建追踪表单顶上那一排(点一个价位填进止损 / 止盈)用它
    {id:'w4',symbol:'TSLA',step:0,enabled:1,last_price:412.3,expiry:'20261016',origin:'',
     wall:{net_gex:2.1e8,gross_gex:9.4e8,net_gex_ratio:0.22,regime:'positive',has_greeks:true,max_pain:{strike:410},pc_ratio_oi:0.94,days_to_expiry:1.3,spot_source:'quote'},
     levels:[
      {price:400,label:'下方持仓墙 + 整数关口 400',source:'put_wall',kind:'support',state:{armed:true}},
      {price:405.6,label:'20日线',source:'ma20',kind:'support',state:{armed:true}},
      {price:410,label:'最大痛点 + 整数关口 410',source:'max_pain',kind:'pivot',state:{armed:true}},
      {price:420,label:'上方持仓墙',source:'call_wall',kind:'resistance',state:{armed:true}},
      {price:425,label:'上方成交墙',source:'call_vol_wall',kind:'resistance',state:{armed:true}},
      {price:432.8,label:'60日线',source:'ma60',kind:'resistance',state:{armed:true}}]}];

const QUALITY = {
  max: 30,
  config: Q_CONFIG,
  monitor: {running:true, interval_ms:5000, ticks:812, last_at:null, last_ms:143, last_error:'', market_ref:true,
    session:'rth', connected:true, supported:true, note:''},
  stocks: [
    // 放量达档、急涨、大涨都报过的一只
    {id:'q1', created_at:'2026-08-18T14:00:00Z', updated_at:'2026-08-21T13:41:00Z', symbol:'RKLB',
     note:'火箭发射龙头,订单排到 2028 年', enabled:1, states:{},
     events:[
       qEvent('RKLB','day_move','up',1,1980,6.08,6.04,2.01,58.37,6.08,'hist_vol','RKLB 大涨 +6.08%','较昨收 +6.08%,约 2.0σ(第 1 档,阈值 6.04%),现价 58.37'),
       qEvent('RKLB','rvol',null,3,1260,3.12,3,null,58.1,5.62,'avg_volume','RKLB 放量 3.1×','当日成交量已达同时段常态的 3.1×(第 3× 档),现价 58.1(+5.62%)'),
       qEvent('RKLB','spike','up',null,420,2.91,1.44,8.1,58.42,6.12,'hist_vol','RKLB 5分钟急涨 +2.91%','5 分钟 +2.91%,约 8.1σ(阈值 1.44%),现价 58.42'),
       qEvent('RKLB','burst','up',null,140,6.3,4,null,58.42,6.12,'avg_volume','RKLB 5分钟放量 6.3×','近 5 分钟成交量是同时段常态的 6.3×,5 分钟 +2.91%,现价 58.42'),
     ],
     metrics: qMetrics({last:58.42, change_pct:6.12, rvol:3.4, burst:6.3, block_share:0.12, ret_window_pct:2.91, sigma_window_pct:0.36, sigma_day_pct:3.02})},
    // 平静的一只:所有数字都在,都没到档
    {id:'q2', created_at:'2026-08-18T14:01:00Z', updated_at:'2026-08-21T13:41:00Z', symbol:'NVDA',
     note:'AI 算力核心,数据中心收入占八成', enabled:1, states:{}, events:[],
     metrics: qMetrics({last:219.74, change_pct:0.42, rvol:1.08, burst:0.92, ret_window_pct:0.08, sigma_window_pct:0.21, sigma_day_pct:2.2})},
    // 大跌 + 放量;窗口量比看着 5.3× 却是一笔大宗撑起来的(去掉它只有 1.0×),引擎不会报,表里也不该橙
    {id:'q3', created_at:'2026-08-19T15:00:00Z', updated_at:'2026-08-21T13:41:00Z', symbol:'UBER',
     note:'出行平台,自由现金流转正', enabled:1, states:{},
     events:[
       qEvent('UBER','day_move','down',1,2400,-3.71,-3.66,-2.03,88.26,-3.71,'hist_vol','UBER 大跌 −3.71%','较昨收 −3.71%,约 2.0σ(第 1 档,阈值 3.66%),现价 88.26'),
       qEvent('UBER','rvol',null,2,900,2.05,2,null,88.2,-3.76,'avg_volume','UBER 放量 2.1×','当日成交量已达同时段常态的 2.1×(第 2× 档),现价 88.2(−3.76%)'),
     ],
     metrics: qMetrics({last:88.15, change_pct:-3.82, rvol:2.31, burst:5.3, block_share:0.82, ret_window_pct:-0.64, sigma_window_pct:0.19, sigma_day_pct:1.83})},
    // 停用的一只:不进循环,没有指标;事件是前一天的
    {id:'q4', created_at:'2026-08-19T15:05:00Z', updated_at:'2026-08-20T19:00:00Z', symbol:'AAPL',
     note:'', enabled:0, states:{},
     events:[qEvent('AAPL','day_move','down',1,86400 + 3600,-2.31,-2.28,-2.02,226.4,-2.31,'hist_vol','AAPL 大跌 −2.31%','较昨收 −2.31%,约 2.0σ(第 1 档,阈值 2.28%),现价 226.4')],
     metrics:null, metrics_at:null},
    // 延迟行情、流里没有均量也没有历史波动率:窗口量比按当日节奏估,急涨急跌按固定阈值
    {id:'q5', created_at:'2026-08-20T14:30:00Z', updated_at:'2026-08-21T13:41:00Z', symbol:'IREN',
     note:'矿企转 AI 数据中心', enabled:1, states:{},
     events:[qEvent('IREN','spike','up',null,600,1.62,1.5,null,14.27,2.35,'fixed','IREN 5分钟急涨 +1.62%','5 分钟 +1.62%(无历史波动率,按固定 1.5%),现价 14.27')],
     // 窗口不是按样本差算的(刚加进来):block_share 没有,这一格只作参考
     metrics: qMetrics({last:14.27, change_pct:2.35, rvol:null, burst:2.1, block_share:null, ret_window_pct:1.62, basis_volume:'session_pace', basis_sigma:'fixed', delayed:true})},
  ],
};

/** 一只在追踪的 SPX 蝴蝶(形状同引擎 combos.comboRow 给的组合行):持仓与追踪用同一份合约 */
const FLY_CONTRACT = {secType:'BAG', symbol:'SPX', exchange:'SMART', currency:'USD', multiplier:'100',
  combo_strategy:'BUTTERFLY', label:'买入看涨蝴蝶 7725/7750/7775',
  legs:[{lastTradeDateOrContractMonth:'20261008', strike:7725, right:'C', ratio:1},
        {lastTradeDateOrContractMonth:'20261008', strike:7750, right:'C', ratio:-2},
        {lastTradeDateOrContractMonth:'20261008', strike:7775, right:'C', ratio:1}]};

window.dafri = {
  platform: 'win32',
  status: async () => ({
    protocol:'1.0', now_et:'2026-08-21 09:42:11', market_status:'盘中',
    prompt_version:'v1.8.0', prompt_fingerprint:'a3f9', model:'claude-opus-5',
    breaker:{engaged:false, reason:''},
    protections:{paused:false, rule:'', reason:'', until_ms:null, cooldowns:[]},
    broker_provider:'ibkr', broker_connected:true, broker_upstream_ok:true,
    pending_count:1,
    accounts:[{alias:'模拟',account_masked:'DU***321',is_paper:true,connection:'paper',broker:'ibkr',default:true},
              {alias:'主账户',account_masked:'U1***567',is_paper:false,connection:'live',broker:'ibkr',default:false},
              {alias:'富途模拟',account_masked:'20***585',is_paper:true,connection:'opend',broker:'futu',default:false}],
    limits:{max_order_notional:5000,max_option_contracts:5,max_mkt_shares:200,
            min_confidence:0.9,max_spread_slippage:0.1,duplicate_window_minutes:10},
  }),
  selftest: async () => ({prompt_version:'v1.8.0', prompt_fingerprint:'a3f9c1', system_prompt_chars:8421,
    fewshot_pairs:7, symbol_aliases:{苹果:'AAPL',英伟达:'NVDA'}, accounts:[]}),
  listRecords: async () => ({records:RECORDS}),
  // 详情要拿完整记录(store 折叠事件之后的那份),不是列表里的摘要
  getRecord: async (id) => ({record:{
    id:id||'r1', created_at:'2026-08-21T13:41:02Z',
    input:{raw_instruction:'买2张英伟达周五180call 限价5.5', reason:'财报前布局', input_channel:'manual'},
    llm:{model:'claude-opus-5', prompt_version:'v1.8.0', prompt_fingerprint:'a3f9c1',
         intent_summary:'限价 5.5 买入 2 张 NVDA 20260821 180 Call', confidence:0.97,
         warnings:[], usage:{input_tokens:3120, output_tokens:210}},
    execution_type:'IMMEDIATE', trigger:null,
    account:{alias:'模拟', account_masked:'DU***321', is_paper:true},
    contract:{secType:'OPT', symbol:'NVDA', lastTradeDateOrContractMonth:'20260821',
              strike:180, right:'C', multiplier:'100'},
    order:{action:'BUY', orderType:'LMT', totalQuantity:2, price_mode:'EXPLICIT',
           lmtPrice:5.5, tif:'DAY', outsideRth:false},
    ibkr:{order_id:1, perm_id:1, avg_fill_price:5.52, total_commission:1.3,
      status_timeline:[{status:'PreSubmitted', at:'2026-08-21T13:41:03Z'},
                       {status:'Submitted', at:'2026-08-21T13:41:04Z'},
                       {status:'Filled', at:'2026-08-21T13:41:09Z'}],
      fills:[{exec_id:'D-1', time:'2026-08-21T13:41:09Z', qty:1, price:5.51, commission:0.65},
             {exec_id:'D-2', time:'2026-08-21T13:41:09Z', qty:1, price:5.53, commission:0.65}]},
    final_status:'filled',
    post_warnings:[{message:'AUTO_MID 定价:盘口中间价 ± 滑点上限', at:'2026-08-21T13:41:02Z'}]}}),
  listPending: async () => ({pending:[{record_id:'p1', intent_summary:'SPY 涨到 775 时买入 100 股',
    symbol:'SPY', operator:'>=', value:775, account:'模拟', account_masked:'DU***321', is_paper:true, created_at:'2026-08-21T13:30:00Z'}]}),
  pollPending: async () => ({fired:[], prices:{}, synced:0}),
  // 注意:引擎是**平铺**返回的,没有外层 settings 包装(见 rpc.settings_get)
  getSettings: async () => ({path:'config/settings.json',
    llm:{model:'claude-opus-5',effort:'high',max_tokens:8000},
    limits:{max_order_notional:5000,max_option_contracts:5,
      max_mkt_shares:200,min_confidence:0.9,max_spread_slippage:0.1,max_orders_per_input:5,
      duplicate_window_minutes:10,duplicate_qty_tolerance:0.2,
      max_open_risk_usd:3000,max_underlying_contracts:0,auto_mid_spread_share:0,by_account:{主账户:{max_order_notional:2000,max_option_contracts:2}}},
    policies:{require_trigger_price_verification:true,
      trigger_min_gap_bps:5,closed_market_policy:'reject_market_orders',
      review_feature_enabled:false},
    protections:{stoploss_guard:{enabled:false,lookback_minutes:120,trigger_count:3,pause_minutes:60},max_drawdown:{enabled:false,lookback_minutes:1440,max_drawdown_usd:500,pause_minutes:120},cooldown:{enabled:false,minutes:30,scope:'symbol'},daily_loss:{enabled:false,max_loss_usd:500,basis:'realized'}},
    symbol_aliases:{苹果:'AAPL',英伟达:'NVDA'},
    accounts:[{alias:'模拟',account_masked:'DU***321',is_paper:true,connection:'paper',broker:'ibkr',default:true},
      {alias:'主账户',account_masked:'U***567',is_paper:false,connection:'live',broker:'ibkr',default:false}], connections:{}}),
  breakerState: async () => ({engaged:false, reason:'', at:''}),
  listSectors: async () => ({sectors:[
    {id:'s1', name:'AI 算力', stocks:[{symbol:'NVDA',company:'英伟达',reason:'龙头',tag:'芯片'},
      {symbol:'AMD',company:'超威',reason:'追赶者'},{symbol:'AVGO',company:'博通',reason:'定制芯片',tag:'芯片'}]},
    {id:'s2', name:'核电', stocks:[{symbol:'CEG',company:'星座能源',reason:'数据中心供电',tag:'电力'},
      {symbol:'VST',company:'Vistra',reason:'同上'}]}]}),
  sectorQuotes: async () => ({connected:true, quotes:{
    NVDA:{last:219.74,close:219.74,change_pct:0}, AMD:{last:242.1,close:238.0,change_pct:1.72},
    AVGO:{last:388.5,close:392.2,change_pct:-0.94}, CEG:{last:341.2,close:335.5,change_pct:1.70},
    VST:{last:208.8,close:211.0,change_pct:-1.04}}}),
  addSector: async()=>({}), deleteSector: async()=>({}), pickSector: async()=>({}),
  addSectorStock: async()=>({}), removeSectorStock: async()=>({}), setSectorTag: async()=>({sector:{}}),
  appInfo: async () => ({version:'0.2.0', electron:'40.0.0', configPath:'config/settings.json',
    logPath:'~/Library/Logs/Datrix/main.log', enginePath:'src/ibkr_agent', engineRunning:true}),
  // 新版本检查(主进程 update-check.js 的返回形状):预览台摆一个"有新版"的样子,顶栏提示与「关于」页的下载按钮都看得到
  exportImage: async () => ({ ok: true }),
  checkUpdate: async () => ({current:'0.2.0', latest:'0.2.1', newer:true,
    url:'https://github.com/Dafrix69/IBKR-Assistant/releases/tag/v0.2.1',
    download:{name:'Datrix-0.2.1-mac-arm64.dmg', url:'https://github.com/Dafrix69/IBKR-Assistant/releases/download/v0.2.1/Datrix-0.2.1-mac-arm64.dmg', size:118000000},
    publishedAt:'2026-09-28T02:00:00Z',
    notes:'修复\n- 追价平仓:部分成交后改价不再缩量\n- 执行对账:重连后认领在途单\n\n新增\n- 关于页:新版本检查',
    checkedAt:Date.now()}),
  llmCatalog: async () => ({providers:[
    {key:'anthropic',label:'Anthropic(Claude)',default_model:'claude-opus-5',
     models:['claude-opus-5','claude-sonnet-5','claude-haiku-4-5'],supports_effort:true,
     supports_temperature:false,needs_base_url:false,default_base_url:'',key_hint:'sk-ant-...',
     docs:'https://platform.claude.com/'},
    {key:'openai_compatible',label:'OpenAI 兼容端点',default_model:'',
     models:['deepseek-chat','qwen-max','glm-4-plus'],supports_effort:false,
     supports_temperature:true,needs_base_url:true,default_base_url:'https://api.deepseek.com/v1',
     key_hint:'sk-...',docs:'填服务商给的 base_url'}],
    current:{provider:'anthropic',model:'claude-opus-5',base_url:'',effort:'high',temperature:null,
      max_tokens:8000,timeout_s:60,keychain_service:'dafri-llm-api-key',keychain_account:'anthropic'},
    key_configured:{anthropic:true, openai_compatible:false}}),
  llmPatch: async()=>({}), llmTest: async()=>({ok:true, latency_ms:820, structured_mode:'json_schema'}),
  setApiKeyFor: async()=>({ok:true}),
  scanTws: async () => ({ports:[
    {port:7496,label:'TWS 实盘',kind:'tws',paper:false,open:false,error:'端口未监听',configured_as:'live'},
    {port:7497,label:'TWS 模拟',kind:'tws',paper:true,open:true,latency_ms:3,configured_as:'paper'},
    {port:4001,label:'IB Gateway 实盘',kind:'gateway',paper:false,open:false,error:'端口未监听',configured_as:null},
    {port:4002,label:'IB Gateway 模拟',kind:'gateway',paper:true,open:false,error:'端口未监听',configured_as:null}],
    apps:[{key:'tws',name:'Trader Workstation',installed:true,paths:['/Applications/Trader Workstation/Trader Workstation.app'],running:true},
          {key:'gateway',name:'IB Gateway',installed:false,paths:[],running:false}],
    guide:[{step:1,title:'启动 TWS 或 IB Gateway 并登录',detail:'在 IBKR 自己的窗口里输入账号密码。本软件不接触、也不保存你的 IBKR 凭证。'},
           {step:2,title:'打开 API 开关',detail:'TWS:Configure(齿轮)→ API → Settings,勾选「Enable ActiveX and Socket Clients」。'},
           {step:3,title:'核对 Socket port',detail:'同一页的「Socket port」要和本软件配置里的端口一致(当前配置:7497、7496)。'}],
    connections:{paper:{host:'127.0.0.1',port:7497,client_id:11},live:{host:'127.0.0.1',port:7496,client_id:12}},
    connected:['paper']}),
  diagnoseTws: async () => ({results:[{connection:'paper',host:'127.0.0.1',port:7497,port_open:true,port_latency_ms:3,
    connected:true,server_version:193,server_time:'2026-08-21 09:42:03',managed_accounts:['DU***321'],
    accounts:[{alias:'模拟',account_masked:'DU***321',is_paper:true,connection:'paper',resolved:true,default:true}],
    unmapped_accounts:[],readonly:false,client_id:111,error:null,hint:null}]}),
  launchTws: async()=>({launched:true}),
  brokerCatalog: async () => ({current:'ibkr', connected:['paper'], providers:[
    {key:'ibkr',label:'盈透证券(IBKR / TWS)',current:true,
     connections:{paper:{host:'127.0.0.1',port:7497,client_id:11},live:{host:'127.0.0.1',port:7496,client_id:12}},
     accounts:[{alias:'模拟',account_masked:'DU***321',is_paper:true,connection:'paper',default:true},
               {alias:'主账户',account_masked:'U1***567',is_paper:false,connection:'live'}],
     config_snippet:null},
    {key:'futu',label:'富途证券(OpenD)',current:false,
     connections:{opend:{host:'127.0.0.1',port:11111,client_id:11}},
     accounts:[{alias:'富途模拟',account_masked:'20***585',is_paper:true,connection:'opend'}],
     config_snippet:null}],
    futu:{trd_market:'US',security_firm:'FUTUSECURITIES',symbol_map:{},unlock_password_saved:false}}),
  selectBroker: async()=>({current:'ibkr',connections:['paper','live']}),
  scanFutu: async () => ({ports:[
    {port:11111,label:'OpenD API',kind:'opend',paper:null,open:false,error:'端口未监听',configured_as:'opend'},
    {port:22222,label:'OpenD 控制台(telnet,仅供参考)',kind:'telnet',paper:null,open:false,error:'连接超时',configured_as:null}],
    apps:[{key:'opend',name:'富途 OpenD',installed:true,paths:['/Applications/FutuOpenD.app'],running:false}],
    guide:[{step:1,title:'下载并解压 OpenD',detail:'去富途 OpenAPI 官网下载 FutuOpenD(海外版叫 moomooOpenD)。'},
           {step:2,title:'启动 OpenD 并登录',detail:'在 OpenD 自己的窗口里输入富途账号密码。本软件不接触、也不保存你的富途凭证。'},
           {step:5,title:'确认行情权限',detail:'富途的美股行情要单独开通:LV1 够用报价与 K 线,多档盘口要 LV2,期权链还要单独的美股期权行情权限。'}],
    connections:{opend:{host:'127.0.0.1',port:11111}}, connected:[], active:false, sdk_installed:true}),
  diagnoseFutu: async () => ({results:[{connection:'opend',broker:'futu',host:'127.0.0.1',port:11111,
    port_open:false,connected:false,error:'端口 11111 拒绝连接',hint:'OpenD 没有在跑,或者它的 API 端口不是 11111。'}]}),
  // Discord 跟单:只观察了一上午,下午打开——一条跟了,一条超上限,一条没接住
  followStatus: async () => ({
    config:{enabled:true,channel_id:'1100000000000000001',author_ids:['220000000000000002'],accounts:[],max_age_seconds:30,max_orders_per_day:3,max_risk_usd:300,local_inbox:true,local_channel:'老王的策略',track_fly:true,track_exit_at:'15:45'},
    token_configured:true, link:{state:'ready',bot:'follow-bot',error:null,channel_known:true}, today:{sent:1,max:3},
    inbox:{enabled:true,path:'/Users/you/Library/Application Support/dafri/follow-inbox.jsonl',watching:true,last_at:null,received:0,error:null,reader:{state:'reading',title:'#老王的策略 | 示例服务器 - Discord',error:null}},
    tracks_pending:0,
    recent:[
      {at:new Date(Date.now()-6*60e3).toISOString(),message_id:'1400000000000000003',author_id:'220000000000000002',author_name:'老王',text:'1.6 挂15蝴蝶 15CM 2张',outcome:'capped',detail:'这一单最坏亏 $320,超过跟单的单笔上限 $300',summary:'买入 2 张当日到期的 SPX 6900/6915/6930 看涨蝴蝶(翼宽 15 点),净权利金上限 1.6',record_ids:[],
       quote:{side:'debit',leader:1.6,mid:1.6,natural:1.75,lag_s:3,paper:true}},
      {at:new Date(Date.now()-48*60e3).toISOString(),message_id:'1400000000000000002',author_id:'220000000000000002',author_name:'老王',text:'1.8 挂15蝴蝶 15CM',outcome:'sent',detail:'已发出 1 笔(模拟);成交后自动建持仓追踪(蝶式预设、到价自动平仓、美东 15:45 到点平仓)',summary:'买入 1 张当日到期的 SPX 6900/6915/6930 看涨蝴蝶(翼宽 15 点),净权利金上限 1.8',record_ids:['r-demo'],
       quote:{side:'debit',leader:1.8,mid:1.95,natural:2.1,lag_s:4,paper:true}},
      {at:new Date(Date.now()-3.2*3600e3).toISOString(),message_id:'1400000000000000001',author_id:'220000000000000002',author_name:'老王',text:'15蝴蝶 15cm 跌破 6880 就走',outcome:'unparsed',detail:'看着像蝴蝶单,但本地速记没有完整接住;跟单不交给大模型猜,没有发单',summary:'',record_ids:[]},
    ],
    seen:[
      {at:new Date(Date.now()-2*60e3).toISOString(),source:'discord',author_id:'330000000000000003',author_name:'路人甲',text:'今天这波拉得有点急',trusted:false},
      {at:new Date(Date.now()-6*60e3).toISOString(),source:'discord',author_id:'220000000000000002',author_name:'老王',text:'1.6 挂15蝴蝶 15CM 2张',trusted:true},
    ],
  }),
  setFollowToken: async()=>window.dafri.followStatus(), reconnectFollow: async()=>window.dafri.followStatus(),
  launchFutu: async()=>({launched:true}), setFutuPassword: async()=>({ok:true}),
  unlockFutu: async()=>({unlocked:[],failed:{opend:'OpenD 未连接'}}), installFutuSdk: async()=>({installed:[]}),
  submit: async () => ({submitted:[],queued:[],validated_only:[{intent_summary:'限价 1.8 买入 1 组 SPX 7600/7615/7630 看跌蝴蝶',account:'模拟',account_masked:'DU***321',is_paper:true,notional:180,ticket:{sec_type:'BAG',symbol:'SPX',action:'BUY',quantity:1,order_type:'LMT',price_mode:'EXPLICIT',limit_price:1.8,aux_price:null,trailing_percent:null,tif:'DAY',expiry:'20260821',strike:null,right:null,multiplier:100,combo_strategy:'BUTTERFLY',legs:[{action:'BUY',ratio:1,strike:7600,right:'P'},{action:'SELL',ratio:2,strike:7615,right:'P'},{action:'BUY',ratio:1,strike:7630,right:'P'}],trigger:null},warnings:[]},
    {intent_summary:'限价 316 买入 100 股 AAPL',ticket:{sec_type:'STK',symbol:'AAPL',action:'BUY',quantity:100,order_type:'LMT',price_mode:'EXPLICIT',limit_price:316,aux_price:null,trailing_percent:null,tif:'DAY',expiry:null,strike:null,right:null,multiplier:100,combo_strategy:null,legs:[],trigger:null},
    account:'模拟', account_masked:'DU***321', is_paper:true,notional:31600,warnings:['敞口 31600 USD 超过单笔上限 5000 USD']}],
    rejections:[],warnings:[],llm:{model:'claude-opus-5',prompt_version:'v1.8.0',latency_ms:2410,
    usage:{input_tokens:3120,output_tokens:210}},executed:false}),
  patchSettings: async()=>({}), setApiKey: async()=>({}),
  connectBroker: async()=>({provider:'ibkr',connected:['paper'],failed:{live:'端口 7496 未监听'},listeners:0}),
  disconnectBroker: async()=>({connected:[]}), halt: async()=>({engaged:true,cancelled:0}),
  resume: async()=>({engaged:false}), exportData: async()=>({}), restartEngine: async()=>({}),
  // 备份、诊断、条款(desktop/support-ipc.js 与引擎的 data.backups / data.backup)
  listBackups: async () => ({db_path:'~/Library/Application Support/dafri/trades.db', dir:'~/Library/Application Support/dafri/backups', schema_version:1,
    backups: [{name:'trades-20260928-010000-daily.db', reason:'daily', at:'2026-09-28T01:00:00Z', bytes:1843200},{name:'trades-20260927-010500-daily.db', reason:'daily', at:'2026-09-27T01:05:00Z', bytes:1810432},{name:'trades-20260926-143000-upgrade.db', reason:'upgrade', at:'2026-09-26T14:30:00Z', bytes:1790976}]}),
  backupNow: async () => ({backup:{name:'trades-20260928-013000-manual.db', reason:'manual', at:'2026-09-28T01:30:00Z', bytes:1843200}}),
  restoreBackup: async () => ({ok:false, canceled:true}),
  exportDiagnostics: async () => ({ok:false, canceled:true}), copyDiagnostics: async () => ({ok:true}),
  reveal: async () => ({ok:true}),
  // 地址后面加 ?consent=0 看首次启动时的条款确认页(平时当作已经同意过,不挡着截图)
  consentState: async () => (/[?&]consent=0/.test(location.search) ? {version:'2026-09-28', accepted:false, acceptedAt:null} : {version:'2026-09-28', accepted:true, acceptedAt:'2026-09-28T01:00:00.000Z'}),
  acceptConsent: async (version) => ({version, accepted:true, acceptedAt:'2026-09-28T01:00:00.000Z'}),
  quit: async () => ({}),
  accountsInfo: async () => ({placeholders:[], connections:[{name:'paper',broker:'ibkr',port:7497},{name:'live',broker:'ibkr',port:7496},{name:'futu',broker:'futu',port:11111}]}),
  changeAccount: async () => ({ok:false, canceled:true}),
  // 期权墙:引擎 optionwall.analyze 对一条合成的 SPY 链真算出来的一份(现价 766.74,10 个行权价),不随输入变
  optionWall: async () => ({"symbol":"SPY","expiry":"20260821","spot":766.74,"multiplier":100,"strike_count":10,"days_to_expiry":0.263,"strikes":[{"strike":745,"call_oi":300,"put_oi":679,"call_vol":126,"put_vol":251,"net_gex":0},{"strike":750,"call_oi":304,"put_oi":3140,"call_vol":128,"put_vol":1162,"net_gex":0},{"strike":755,"call_oi":337,"put_oi":4780,"call_vol":142,"put_vol":1769,"net_gex":-630},{"strike":760,"call_oi":817,"put_oi":10060,"call_vol":343,"put_vol":3722,"net_gex":-9479004},{"strike":765,"call_oi":1813,"put_oi":4780,"call_vol":761,"put_vol":1769,"net_gex":-231868662},{"strike":770,"call_oi":6411,"put_oi":3140,"call_vol":2693,"put_vol":1162,"net_gex":114481809},{"strike":775,"call_oi":5500,"put_oi":679,"call_vol":2310,"put_vol":251,"net_gex":387767},{"strike":780,"call_oi":6411,"put_oi":370,"call_vol":2693,"put_vol":137,"net_gex":7},{"strike":785,"call_oi":1813,"put_oi":303,"call_vol":761,"put_vol":112,"net_gex":0},{"strike":790,"call_oi":817,"put_oi":300,"call_vol":343,"put_vol":111,"net_gex":0}],"call_wall":{"strike":770,"size":6411,"distance_pct":0.43},"put_wall":{"strike":760,"size":10060,"distance_pct":-0.88},"call_vol_wall":{"strike":770,"size":2693,"distance_pct":0.43},"put_vol_wall":{"strike":760,"size":3722,"distance_pct":-0.88},"max_pain":{"strike":770,"pain":5351000},"net_gex":-126478714,"gamma_flip":767.49,"regime":"negative","total_call_oi":24523,"total_put_oi":28231,"pc_ratio_oi":1.151,"pc_ratio_volume":1.014,"has_greeks":true,"warnings":["OI 是隔夜存量:OCC 每天开盘前公布一次,盘中看到的不含当天的流。","GEX 的符号建立在「做市商多头 call、空头 put」这个假设上——真实持仓没人看得到,换个假设结论可能反过来。它适合判断波动会被压住还是放大,不适合判断方向。","当日/次日到期:0DTE 合约绝大多数当天开当天平,**OI 墙基本没有参考价值**,请以成交量墙为准。","最大痛点只是个统计量;「到期会被拉到那儿」这个因果没有可靠证据。"],"readout":["SPY 20260821:现价 766.74,链上 10 个行权价,距到期 0.26 天。","持仓量墙:上方 Call 墙 770.0(6411.0 张,距现价 +0.43%);下方 Put 墙 760.0(10060.0 张,距现价 -0.88%)。(0DTE 下参考价值有限)","成交量墙(今日真实流向):上方成交墙 770.0(2693.0 张,距现价 +0.43%);下方成交墙 760.0(3722.0 张,距现价 -0.88%)。","净 GEX -126.5 M(负):做市商空头 gamma,倾向于涨了追、跌了砍,放大波动。","Gamma 翻转位 767.49(现价上方):越过它,压波动与放大波动的性质会掉个个儿。","最大痛点 770.0(距现价 +0.43%)——参考位,不是预言。","Put/Call 比:持仓 1.15,成交 1.01。"],"expiries":["20260821","20260824","20260825","20260828","20260918"],"spot_source":"quote"}),
  // 蝴蝶测算:引擎 flyPlan.planFly 真算出来的一份(2026-09-28 10:12 美东,SPX 7718.4,7725/7750/7775 看涨蝶 × 2),不随输入变
  flyPlan: async () => ({"symbol":"SPX","expiry":"20260928","trading_class":"SPXW","right":"C","lower":7725,"center":7750,"upper":7775,"width":25,"quantity":2,"multiplier":100,"legs":[{"strike":7725,"right":"C","action":"BUY","ratio":1,"bid":10,"ask":10.2,"mid":10.1,"iv":0.158},{"strike":7750,"right":"C","action":"SELL","ratio":2,"bid":2.4,"ask":2.6,"mid":2.5,"iv":0.149},{"strike":7775,"right":"C","action":"BUY","ratio":1,"bid":0.25,"ask":0.45,"mid":0.35,"iv":0.144}],"spot":7718.4,"spot_source":"quote","spot_note":"","now_at":"2026-09-28 10:12","now_ms":1790604720000,"expiry_at":"2026-09-28 16:00","expiry_ms":1790625600000,"market":{"bid":5.05,"mid":5.45,"ask":5.85},"model_now":5.43,"anchored":true,"cost":5.5,"cost_source":"input","move":{"points":26.6,"pct":0.34,"minutes":258,"direction":"up","one_sigma":26.89,"sigmas":0.99,"pace":"calm","day_sigma":35.04,"day_sigmas":0.76},"iv":{"source":"ibkr","mode":"auto","now":0.158,"at_target":0.1493,"change_pct":-5.5,"seasonal_pct":1.3,"move_pct":-6.7,"range":{"low":0.1373,"high":0.1624},"model":{"version":"2026-09-28","period":"2023-12-11 → 2026-09-25","days":692,"proxy":"VIX1D","r2_out":0.322,"own":false}},"target":{"value":13.69,"pnl":1638,"pnl_pct":148.9,"spot":7745,"at":"2026-09-28 14:30","epoch_ms":1790620200000,"hours_left":1.5},"target_range":{"low":{"value":13.04,"pnl":1508,"pnl_pct":137.1},"high":{"value":14.32,"pnl":1764,"pnl_pct":160.4}},"target_flat":{"value":13.25,"pnl":1550,"pnl_pct":140.9},"instant":{"value":8.22,"pnl":544,"pnl_pct":49.5},"at_expiry":{"value":20,"pnl":2900,"pnl_pct":263.6},"peak":{"value":14.22,"pnl":1744,"pnl_pct":158.5,"spot":7750},"breakeven":{"low":7724.4,"high":7773.8},"expiry_breakeven":{"low":7730.5,"high":7769.5},"max_profit":3900,"max_loss":1100,"scenarios":[{"value":15.38,"pnl":1976,"pnl_pct":179.6,"iv_change_pct":-25,"iv":0.1185,"current":false},{"value":13.69,"pnl":1638,"pnl_pct":148.9,"iv_change_pct":-5.5,"iv":0.1493,"current":true},{"value":13.25,"pnl":1550,"pnl_pct":140.9,"iv_change_pct":0,"iv":0.158,"current":false},{"value":11.5,"pnl":1200,"pnl_pct":109.1,"iv_change_pct":25,"iv":0.1975,"current":false},{"value":10.11,"pnl":922,"pnl_pct":83.8,"iv_change_pct":50,"iv":0.237,"current":false},{"value":8.1,"pnl":520,"pnl_pct":47.3,"iv_change_pct":100,"iv":0.316,"current":false}],"curve":[{"spot":7704,"now":3.28,"target":0.83,"expiry":0},{"spot":7706,"now":3.56,"target":1.03,"expiry":0},{"spot":7708,"now":3.85,"target":1.28,"expiry":0},{"spot":7710,"now":4.15,"target":1.57,"expiry":0},{"spot":7712,"now":4.45,"target":1.91,"expiry":0},{"spot":7714,"now":4.76,"target":2.32,"expiry":0},{"spot":7716,"now":5.08,"target":2.78,"expiry":0},{"spot":7718,"now":5.39,"target":3.32,"expiry":0},{"spot":7720,"now":5.7,"target":3.92,"expiry":0},{"spot":7722,"now":6,"target":4.59,"expiry":0},{"spot":7724,"now":6.29,"target":5.33,"expiry":0},{"spot":7726,"now":6.58,"target":6.13,"expiry":1},{"spot":7728,"now":6.85,"target":6.98,"expiry":3},{"spot":7730,"now":7.1,"target":7.87,"expiry":5},{"spot":7732,"now":7.34,"target":8.78,"expiry":7},{"spot":7734,"now":7.55,"target":9.7,"expiry":9},{"spot":7736,"now":7.73,"target":10.59,"expiry":11},{"spot":7738,"now":7.9,"target":11.44,"expiry":13},{"spot":7740,"now":8.03,"target":12.22,"expiry":15},{"spot":7742,"now":8.13,"target":12.9,"expiry":17},{"spot":7744,"now":8.2,"target":13.46,"expiry":19},{"spot":7746,"now":8.24,"target":13.88,"expiry":21},{"spot":7748,"now":8.25,"target":14.14,"expiry":23},{"spot":7750,"now":8.22,"target":14.22,"expiry":25},{"spot":7752,"now":8.16,"target":14.13,"expiry":23},{"spot":7754,"now":8.07,"target":13.86,"expiry":21},{"spot":7756,"now":7.94,"target":13.42,"expiry":19},{"spot":7758,"now":7.79,"target":12.82,"expiry":17},{"spot":7760,"now":7.61,"target":12.09,"expiry":15},{"spot":7762,"now":7.4,"target":11.24,"expiry":13},{"spot":7764,"now":7.17,"target":10.31,"expiry":11},{"spot":7766,"now":6.92,"target":9.32,"expiry":9},{"spot":7768,"now":6.65,"target":8.31,"expiry":7},{"spot":7770,"now":6.37,"target":7.3,"expiry":5},{"spot":7772,"now":6.07,"target":6.32,"expiry":3},{"spot":7774,"now":5.76,"target":5.39,"expiry":1},{"spot":7776,"now":5.45,"target":4.53,"expiry":0},{"spot":7778,"now":5.13,"target":3.74,"expiry":0},{"spot":7780,"now":4.81,"target":3.05,"expiry":0},{"spot":7782,"now":4.49,"target":2.44,"expiry":0},{"spot":7784,"now":4.18,"target":1.93,"expiry":0},{"spot":7786,"now":3.87,"target":1.5,"expiry":0},{"spot":7788,"now":3.57,"target":1.14,"expiry":0}],"timeline":[{"value":9,"pnl":700,"pnl_pct":63.6,"at":"10:30","epoch_ms":1790605800000,"iv":0.1445,"is_target":false},{"value":9.49,"pnl":798,"pnl_pct":72.5,"at":"11:00","epoch_ms":1790607600000,"iv":0.1414,"is_target":false},{"value":9.98,"pnl":896,"pnl_pct":81.5,"at":"11:30","epoch_ms":1790609400000,"iv":0.1393,"is_target":false},{"value":10.41,"pnl":982,"pnl_pct":89.3,"at":"12:00","epoch_ms":1790611200000,"iv":0.1396,"is_target":false},{"value":10.82,"pnl":1064,"pnl_pct":96.7,"at":"12:30","epoch_ms":1790613000000,"iv":0.1413,"is_target":false},{"value":11.38,"pnl":1176,"pnl_pct":106.9,"at":"13:00","epoch_ms":1790614800000,"iv":0.142,"is_target":false},{"value":11.93,"pnl":1286,"pnl_pct":116.9,"at":"13:30","epoch_ms":1790616600000,"iv":0.1449,"is_target":false},{"value":12.7,"pnl":1440,"pnl_pct":130.9,"at":"14:00","epoch_ms":1790618400000,"iv":0.1469,"is_target":false},{"value":13.69,"pnl":1638,"pnl_pct":148.9,"at":"14:30","epoch_ms":1790620200000,"iv":0.1493,"is_target":true},{"value":14.94,"pnl":1888,"pnl_pct":171.6,"at":"15:00","epoch_ms":1790622000000,"iv":0.1546,"is_target":false},{"value":16.34,"pnl":2168,"pnl_pct":197.1,"at":"15:30","epoch_ms":1790623800000,"iv":0.1772,"is_target":false},{"value":20,"pnl":2900,"pnl_pct":263.6,"at":"16:00","epoch_ms":1790625600000,"iv":0.1474,"is_target":false}],"warnings":["中心 7750 高于现价 7718.4,按看涨蝶算。","到时的 IV 按 −5.5% 算(时段 +1.3%,走势 −6.7%);历史上同样的走势之后,半数情况落在 −13% ~ +3% 之间。"]}),
  ivRecorder: async () => ({enabled:true,running:true,symbol:'SPX',interval_seconds:300,dir:'~/Library/Application Support/dafri/fly-iv',days:12,samples:936,first_date:'2026-09-11',last_date:'2026-09-28',last_at:'2026-09-28T14:10:00.000Z',idle_reason:'',last_error:''}),
  setIvRecorder: async (enabled) => ({...{enabled:true,running:true,symbol:'SPX',interval_seconds:300,dir:'~/Library/Application Support/dafri/fly-iv',days:12,samples:936,first_date:'2026-09-11',last_date:'2026-09-28',last_at:'2026-09-28T14:10:00.000Z',idle_reason:'',last_error:''}, enabled, idle_reason: enabled ? '' : '已关闭'}),
  // 测算面板顶上的实时现价:和上面那份测算是同一个现价,不随时间变(截图要稳定)
  indexSpot: async (symbol) => ({symbol: symbol || 'SPX', price: 7718.4, source: 'quote', note: '', at: Date.now()}),
  // SPX 日内剧本:一份写死的样子(2026-09-28 10:10 美东,现价在两条线之间),不随时间变
  playbook: async () => ({symbol:'SPX',date:'2026-09-28',enabled:true,running:true,price:7718.4,price_at:Date.now(),
    bands:{prior:{at:1790367000000,anchor:7701.2,strike:7700,expiry:'20260928',call:14.05,put:12.1,em:32.77,lower:7668.43,upper:7733.97,source:'live'},
      open:{at:1790602500000,anchor:7709.6,strike:7710,expiry:'20260928',call:15.2,put:13.1,em:35.47,lower:7674.13,upper:7745.07,source:'live'},
      current:{at:1790604600000,anchor:7716.9,strike:7715,expiry:'20260928',call:11.4,put:9.5,em:26.19,lower:7690.71,upper:7743.09,source:'live'},
      day:{at:1790604600000,anchor:7709.6,strike:7715,expiry:'20260928',call:11.4,put:9.5,em:26.19,lower:7683.41,upper:7735.79,source:'live'}},
    state:'R',trigger:null,since:1790602500000,lines:{b2:7735.79,b3:7668.43},b2_lost:null,t1:null,t2:null,
    accel:{strike:7710,net_gex:-231868662},
    wall:{at:1790604600000,expiry:'20260928',call_wall:{strike:7750,size:6411,distance_pct:0.41},put_wall:{strike:7700,size:10060,distance_pct:-0.24},
      gamma_flip:7722.5,net_gex:-126478713,net_gex_ratio:-0.118,regime:'negative',strikes:[],
      coverage:{lower:7645,upper:7795,strikes:31,grid_strikes:31,thinned:false},oi_missing:0,warnings:[]},
    events:[{at:1790603100000,kind:'accel',state:'R',level:7710,price:7711.2}],
    notes:[],idle_reason:'',last_error:'',frame_seconds:300}),
  setPlaybook: async (enabled) => ({...{symbol:'SPX',date:'2026-09-28',enabled:true,running:true,price:7718.4,price_at:Date.now(),
    bands:{prior:{at:1790367000000,anchor:7701.2,strike:7700,expiry:'20260928',call:14.05,put:12.1,em:32.77,lower:7668.43,upper:7733.97,source:'live'},
      open:{at:1790602500000,anchor:7709.6,strike:7710,expiry:'20260928',call:15.2,put:13.1,em:35.47,lower:7674.13,upper:7745.07,source:'live'},
      current:{at:1790604600000,anchor:7716.9,strike:7715,expiry:'20260928',call:11.4,put:9.5,em:26.19,lower:7690.71,upper:7743.09,source:'live'},
      day:{at:1790604600000,anchor:7709.6,strike:7715,expiry:'20260928',call:11.4,put:9.5,em:26.19,lower:7683.41,upper:7735.79,source:'live'}},
    state:'R',trigger:null,since:1790602500000,lines:{b2:7735.79,b3:7668.43},b2_lost:null,t1:null,t2:null,
    accel:{strike:7710,net_gex:-231868662},
    wall:{at:1790604600000,expiry:'20260928',call_wall:{strike:7750,size:6411,distance_pct:0.41},put_wall:{strike:7700,size:10060,distance_pct:-0.24},
      gamma_flip:7722.5,net_gex:-126478713,net_gex_ratio:-0.118,regime:'negative',strikes:[],
      coverage:{lower:7645,upper:7795,strikes:31,grid_strikes:31,thinned:false},oi_missing:0,warnings:[]},
    events:[{at:1790603100000,kind:'accel',state:'R',level:7710,price:7711.2}],
    notes:[],idle_reason:'',last_error:'',frame_seconds:300}, enabled, idle_reason: enabled ? '' : '已关闭'}),
  listAlerts: async () => ({watches: WATCHES, cross_confirm: 'immediate'}),
  setCrossConfirm: async()=>({}),
  createAlert: async()=>({}), deleteAlert: async()=>({}), refreshAlert: async()=>({}),
  // 价位穿越:预览台里手动排一条,下一轮(10 秒内)报出来,看弹窗正文与「查看」落到哪一页:
  //   window.__mockFire = [{symbol:'SPX',trigger:'cross',price:7700,label:'下方持仓墙',source:'put_wall',kind:'support',
  //     direction:'down',from:7702.1,to:7698.6,at:Math.floor(Date.now()/1000),text:'下方持仓墙 下破 7700(现价 7698.6)'}]
  pollAlerts: async()=>({fired:(window.__mockFire || []).splice(0),checked:[]}),
  // 绩效体检:40 笔造的交易(SPX 蝴蝶为主、穿插股票)交给引擎 performance.ts 算出来的原样结果,不是手写的数
  reviewSignals: async () => ({"days": null, "total": 64, "groups": [{"source": "cross", "variant": null, "label": "价位穿越(押顺势)", "signals": 41, "horizons": [{"horizon": 1, "n": 39, "independent": 31, "mean_pct": 0.12, "median_pct": 0.05, "hit_rate": 51.3, "baseline_pct": 0.09, "edge_pct": 0.03, "t": 0.21}, {"horizon": 5, "n": 33, "independent": 21, "mean_pct": 0.41, "median_pct": 0.3, "hit_rate": 54.5, "baseline_pct": 0.44, "edge_pct": -0.03, "t": -0.08}, {"horizon": 20, "n": 18, "independent": 6, "mean_pct": 1.6, "median_pct": 1.2, "hit_rate": 61.1, "baseline_pct": 1.8, "edge_pct": -0.2, "t": -0.15}], "verdict": "5 天后和随手一天分不出来(差 -0.03 个百分点,t = -0.08,|t| 过 2.13 才算)", "tone": "warn"}, {"source": "spike", "variant": null, "label": "急涨急跌(押顺势)", "signals": 23, "horizons": [{"horizon": 1, "n": 22, "independent": 19, "mean_pct": -0.35, "median_pct": -0.2, "hit_rate": 40.9, "baseline_pct": 0.08, "edge_pct": -0.43, "t": -1.4}, {"horizon": 5, "n": 12, "independent": 7, "mean_pct": -0.9, "median_pct": -0.6, "hit_rate": 41.7, "baseline_pct": 0.4, "edge_pct": -1.3, "t": -1.1}, {"horizon": 20, "n": 4, "independent": 2, "mean_pct": null, "median_pct": null, "hit_rate": null, "baseline_pct": null, "edge_pct": null, "t": null}], "verdict": "互不重叠的 5 天持有期只有 7 段,不到 20 段,先攒着,不下结论", "tone": "info"}], "t_threshold": 2.13, "dropped": {"uncovered": 0, "no_baseline": 0}, "recent": [{"at": "2026-09-25T14:12:00.000Z", "source": "spike", "symbol": "NVDA", "expect": "down", "price": 176.2, "label": "急跌", "returns": [null, null, null], "variant": null}], "missing_symbols": [], "notes": ["收益从信号之后的第一个收盘算到那之后第 1 / 5 / 20 个交易日的收盘,按信号押的方向(押跌的,跌了是正);放量不带方向,看的是平均绝对涨跌。信号发出到当天收盘那一段不算:同一天里先押涨又押跌的两条,在这个口径下正好相抵", "基线 = 同一只标的在信号之前 250 个交易日里,任意一天持有同样天数的平均;只用信号发出时已经有的日线。信号要比它好才算有用", "每一段互不重叠的持有期一票:同一天进场的信号先并成一条(那天的平均),同一段持有期里的各天再并成一条。平均、押对、随手一天、t 都是按段算的,「走完的」只是条数;「不重叠」就是段数,满 20 段才下结论。相邻两段的持有期有重叠时,t 按相关算", "结论只看 5 天那一行,|t| 要过 2.13(刚满 20 段时是 2.14,段数越多越接近 2;同时判几类还要再抬)。表里每一类、每个持有期各是一次检验,格子多了碰巧有一两个过线很正常,别挑着最大的那个看", "只陈述历史上发生了什么,不是买卖建议;信号仍然只提醒、不下单"]}),
  reviewPerformance: async () => ({"scope":"all","kind":"all","days":null,"stats":{"trades":40,"wins":17,"losses":23,"flats":0,"win_rate":42.5,"win_rate_ci":{"lo":28.5,"hi":57.8},"net_pnl":5200.73,"gross_profit":12887.51,"gross_loss":7686.78,"avg_win":758.09,"avg_loss":-334.21,"payoff_ratio":2.27,"profit_factor":1.68,"expectancy":130.02,"expectancy_ci":{"lo":-69.07,"hi":329.11},"breakeven_win_rate":30.6,"largest_win":1173.86,"largest_loss":-1480,"max_consecutive_wins":4,"max_consecutive_losses":4},"r_stats":{"trades":34,"expectancy_r":0.47,"expectancy_ci":{"lo":0,"hi":0.94},"std_r":1.31,"win_rate":44.1,"payoff_ratio":2.94,"kelly":0.251,"sqn":2.07,"sqn_label":"平均"},"r_coverage":{"trades":40,"with_r":34,"flats":0,"max_loss":30,"stop":4,"stop_window_minutes":15,"missing":[{"reason":"no_stop","label":"股票,开仓后 15 分钟内没设止损","trades":4},{"reason":"late_stop","label":"股票,止损是开仓 15 分钟之后才设的","trades":2}]},"mix":{"live":28,"paper":12},"drawdown":{"max":1990.97,"peak_at":"2026-07-18T12:05:00.000Z","trough_at":"2026-07-20T01:52:00.000Z","current":1062.41,"recovery_factor":2.61},"streak":{"kind":"loss","count":4},"hold":{"win_median_minutes":172,"loss_median_minutes":146},"kelly":0.172,"recent":{"window":10,"stats":{"trades":10,"wins":4,"losses":6,"flats":0,"win_rate":40,"win_rate_ci":{"lo":16.8,"hi":68.7},"net_pnl":1897.94,"gross_profit":3706.47,"gross_loss":1808.53,"avg_win":926.62,"avg_loss":-301.42,"payoff_ratio":3.07,"profit_factor":2.05,"expectancy":189.79,"expectancy_ci":{"lo":-314.36,"hi":693.95},"breakeven_win_rate":24.5,"largest_win":1171.29,"largest_loss":-407.71,"max_consecutive_wins":3,"max_consecutive_losses":4}},"per_day":{"days":24,"green_days":15,"best_day":{"date":"2026-07-21","pnl":1890.38},"worst_day":{"date":"2026-07-19","pnl":-1604.89},"avg_losing_day":-561.44},"equity":[{"time":"2026-07-01T17:09:00.000Z","equity":859.8,"drawdown":0},{"time":"2026-07-01T18:06:00.000Z","equity":528.17,"drawdown":331.63},{"time":"2026-07-03T02:29:00.000Z","equity":1310.99,"drawdown":0},{"time":"2026-07-04T10:29:00.000Z","equity":990.09,"drawdown":320.9},{"time":"2026-07-04T14:15:00.000Z","equity":691.78,"drawdown":619.21},{"time":"2026-07-05T11:00:00.000Z","equity":471.41,"drawdown":839.58},{"time":"2026-07-05T22:00:00.000Z","equity":973.33,"drawdown":337.66},{"time":"2026-07-07T03:02:00.000Z","equity":674.55,"drawdown":636.44},{"time":"2026-07-07T05:26:00.000Z","equity":414.7,"drawdown":896.29},{"time":"2026-07-07T10:06:00.000Z","equity":848.96,"drawdown":462.03},{"time":"2026-07-08T17:48:00.000Z","equity":1520.53,"drawdown":0},{"time":"2026-07-10T02:44:00.000Z","equity":1936.36,"drawdown":0},{"time":"2026-07-10T02:55:00.000Z","equity":1636.69,"drawdown":299.67},{"time":"2026-07-10T04:27:00.000Z","equity":1248.01,"drawdown":688.35},{"time":"2026-07-11T12:01:00.000Z","equity":1054.08,"drawdown":882.28},{"time":"2026-07-12T20:18:00.000Z","equity":2031.16,"drawdown":0},{"time":"2026-07-12T23:37:00.000Z","equity":1808.21,"drawdown":222.95},{"time":"2026-07-12T23:46:00.000Z","equity":1694.89,"drawdown":336.27},{"time":"2026-07-14T07:41:00.000Z","equity":1221.14,"drawdown":810.02},{"time":"2026-07-15T16:08:00.000Z","equity":1001.5,"drawdown":1029.66},{"time":"2026-07-15T17:58:00.000Z","equity":1798.2,"drawdown":232.96},{"time":"2026-07-16T20:12:00.000Z","equity":2072.35,"drawdown":0},{"time":"2026-07-17T00:57:00.000Z","equity":3246.21,"drawdown":0},{"time":"2026-07-18T12:05:00.000Z","equity":3648.88,"drawdown":0},{"time":"2026-07-18T12:25:00.000Z","equity":3262.8,"drawdown":386.08},{"time":"2026-07-19T19:28:00.000Z","equity":3137.91,"drawdown":510.97},{"time":"2026-07-20T01:52:00.000Z","equity":1657.91,"drawdown":1990.97},{"time":"2026-07-21T07:58:00.000Z","equity":2604.28,"drawdown":1044.6},{"time":"2026-07-21T09:05:00.000Z","equity":3548.29,"drawdown":100.59},{"time":"2026-07-22T15:48:00.000Z","equity":3302.79,"drawdown":346.09},{"time":"2026-07-22T19:11:00.000Z","equity":2964.38,"drawdown":684.5},{"time":"2026-07-24T03:12:00.000Z","equity":4135.67,"drawdown":0},{"time":"2026-07-24T03:53:00.000Z","equity":3727.96,"drawdown":407.71},{"time":"2026-07-24T07:04:00.000Z","equity":4370.7,"drawdown":0},{"time":"2026-07-25T10:22:00.000Z","equity":5255.53,"drawdown":0},{"time":"2026-07-26T19:53:00.000Z","equity":6263.14,"drawdown":0},{"time":"2026-07-26T22:22:00.000Z","equity":6090.55,"drawdown":172.59},{"time":"2026-07-27T11:19:00.000Z","equity":5901.81,"drawdown":361.33},{"time":"2026-07-28T07:59:00.000Z","equity":5497.94,"drawdown":765.2},{"time":"2026-07-28T19:11:00.000Z","equity":5200.73,"drawdown":1062.41}],"groups":{"kind":[{"key":"butterfly","label":"蝴蝶","trades":30,"win_rate":46.7,"net_pnl":6804.84,"expectancy":226.83,"expectancy_ci":{"lo":-0.59,"hi":454.25},"profit_factor":2.43,"payoff_ratio":2.78,"kelly":0.275,"r_trades":30,"expectancy_r":0.55,"payoff_r":3.02,"kelly_r":0.29,"sqn":2.25},{"key":"stock","label":"股票","trades":10,"win_rate":30,"net_pnl":-1604.11,"expectancy":-160.41,"expectancy_ci":{"lo":-572.28,"hi":251.46},"profit_factor":0.45,"payoff_ratio":1.06,"kelly":-0.36,"r_trades":4,"expectancy_r":-0.17,"payoff_r":1.97,"kelly_r":null,"sqn":null}],"session":[{"key":"open30","label":"开盘半小时","trades":2,"win_rate":50,"net_pnl":640.16,"expectancy":320.08,"expectancy_ci":{"lo":-6537.71,"hi":7177.87},"profit_factor":3.91,"payoff_ratio":3.91,"kelly":null,"r_trades":2,"expectancy_r":0.81,"payoff_r":3.73,"kelly_r":null,"sqn":null},{"key":"morning","label":"上午","trades":2,"win_rate":50,"net_pnl":426.07,"expectancy":213.04,"expectancy_ci":{"lo":-5613.2,"hi":6039.27},"profit_factor":2.74,"payoff_ratio":2.74,"kelly":null,"r_trades":2,"expectancy_r":0.49,"payoff_r":2.98,"kelly_r":null,"sqn":null},{"key":"afternoon","label":"午后","trades":7,"win_rate":85.7,"net_pnl":4010.25,"expectancy":572.89,"expectancy_ci":{"lo":149.89,"hi":995.9},"profit_factor":13.09,"payoff_ratio":2.18,"kelly":null,"r_trades":6,"expectancy_r":1.39,"payoff_r":2.84,"kelly_r":null,"sqn":null},{"key":"close60","label":"尾盘一小时","trades":1,"win_rate":0,"net_pnl":-124.89,"expectancy":-124.89,"expectancy_ci":null,"profit_factor":0,"payoff_ratio":null,"kelly":null,"r_trades":1,"expectancy_r":-0.38,"payoff_r":null,"kelly_r":null,"sqn":null},{"key":"off","label":"盘外","trades":28,"win_rate":32.1,"net_pnl":249.14,"expectancy":8.9,"expectancy_ci":{"lo":-252.66,"hi":270.45},"profit_factor":1.04,"payoff_ratio":2.19,"kelly":0.011,"r_trades":23,"expectancy_r":0.23,"payoff_r":2.88,"kelly_r":0.122,"sqn":0.86}],"weekday":[{"key":"0","label":"周日","trades":8,"win_rate":37.5,"net_pnl":1328.99,"expectancy":166.12,"expectancy_ci":{"lo":-354.83,"hi":687.08},"profit_factor":2.15,"payoff_ratio":3.58,"kelly":0.2,"r_trades":7,"expectancy_r":0.57,"payoff_r":3.71,"kelly_r":null,"sqn":null},{"key":"2","label":"周二","trades":8,"win_rate":50,"net_pnl":1164.11,"expectancy":145.51,"expectancy_ci":{"lo":-626.23,"hi":917.26},"profit_factor":1.81,"payoff_ratio":1.81,"kelly":0.224,"r_trades":6,"expectancy_r":0.67,"payoff_r":2.92,"kelly_r":null,"sqn":null},{"key":"3","label":"周三","trades":8,"win_rate":62.5,"net_pnl":2589.87,"expectancy":323.73,"expectancy_ci":{"lo":-135.99,"hi":783.46},"profit_factor":4.25,"payoff_ratio":2.55,"kelly":0.478,"r_trades":7,"expectancy_r":0.67,"payoff_r":2.79,"kelly_r":null,"sqn":null},{"key":"4","label":"周四","trades":8,"win_rate":37.5,"net_pnl":331.54,"expectancy":41.44,"expectancy_ci":{"lo":-759.16,"hi":842.05},"profit_factor":1.12,"payoff_ratio":1.86,"kelly":0.039,"r_trades":7,"expectancy_r":0.44,"payoff_r":2.71,"kelly_r":null,"sqn":null},{"key":"6","label":"周六","trades":8,"win_rate":25,"net_pnl":-213.78,"expectancy":-26.72,"expectancy_ci":{"lo":-428.27,"hi":374.82},"profit_factor":0.86,"payoff_ratio":2.57,"kelly":-0.042,"r_trades":7,"expectancy_r":0.02,"payoff_r":2.59,"kelly_r":null,"sqn":null}],"symbol":[{"key":"SPX","label":"SPX","trades":30,"win_rate":46.7,"net_pnl":6804.84,"expectancy":226.83,"expectancy_ci":{"lo":-0.59,"hi":454.25},"profit_factor":2.43,"payoff_ratio":2.78,"kelly":0.275,"r_trades":30,"expectancy_r":0.55,"payoff_r":3.02,"kelly_r":0.29,"sqn":2.25},{"key":"RKLB","label":"RKLB","trades":4,"win_rate":0,"net_pnl":-969.31,"expectancy":-242.33,"expectancy_ci":{"lo":-399.77,"hi":-84.89},"profit_factor":0,"payoff_ratio":null,"kelly":null,"r_trades":2,"expectancy_r":-0.71,"payoff_r":null,"kelly_r":null,"sqn":null},{"key":"NVDA","label":"NVDA","trades":3,"win_rate":66.7,"net_pnl":618.11,"expectancy":206.04,"expectancy_ci":{"lo":-972.54,"hi":1384.61},"profit_factor":3.07,"payoff_ratio":1.53,"kelly":null,"r_trades":0,"expectancy_r":null,"payoff_r":null,"kelly_r":null,"sqn":null},{"key":"PLTR","label":"PLTR","trades":3,"win_rate":33.3,"net_pnl":-1252.91,"expectancy":-417.64,"expectancy_ci":{"lo":-2823.33,"hi":1988.05},"profit_factor":0.25,"payoff_ratio":0.5,"kelly":null,"r_trades":2,"expectancy_r":0.38,"payoff_r":2.39,"kelly_r":null,"sqn":null}]},"findings":[{"id":"expectancy","tone":"info","title":"平均每笔 $130.02,正负还没分清","text":"95% 区间 -$69.07 ~ $329.11。区间跨着 0:照这 40 笔,说它赚钱还是亏钱都早。胜率 42.5%、盈亏比 2.27,按这个盈亏比胜率至少要 30.6% 才不亏。这是按美元算的:蝴蝶、股票混着时,单笔金额大的那一类说了算,分开的数在「品种」表。","source":"Van Tharp · 期望值 = 胜率 × 平均盈利 − 败率 × 平均亏损"},{"id":"sqn","tone":"info","title":"SQN 2.07(平均)","text":"34 笔有 R、分了输赢的交易,平均每笔 0.47R,标准差 1.31R。有 R 的只是 40 笔里的 34 笔。其中 30 笔的 R 按最大可亏、4 笔按初始止损,两种分母混着,分品种的在「品种」表。SQN 量的是期望值相对波动有多稳;1.6 以下时,这点期望值和运气还分不开。","source":"Van Tharp · R 倍数与系统质量分 SQN"},{"id":"kelly","tone":"info","title":"凯利比例 25.1%,现在还不能当真","text":"按 34 笔有 R 的交易算。期望值的 95% 区间跨着 0,有没有优势还没分清;凯利公式把眼下的胜率与盈亏比当成确定的,这点样本撑不起它给的这个数。","source":"Larry Williams · 凯利 / optimal f 只当上限参照"},{"id":"tail_loss","tone":"bad","title":"有一笔亏得太多:-$1480.00,是平均亏损的 4.4 倍","text":"最大单笔亏损 -$1480.00,平均亏损 -$334.21;最大 3 笔占总亏损 31%。止损要在开仓前定好、到了就走,别让一笔单子变成一周的利润。","source":"Mark Minervini / William O'Neil · 小亏就走,绝不让亏损扩大"},{"id":"drawdown","tone":"good","title":"最大回撤 $1990.97,净盈利是它的 2.61 倍","text":"收益能盖过回撤,曲线是往上走的。","source":"期货实盘大赛的综合排名 · 收益与回撤一起看"}],"execution":{"samples":7,"paper":1,"missing":2,"total_usd":223.4,"avg_usd":31.91,"commission_usd":40.2,"median_pct":null,"avg_pct":null,"by_sec_type":[{"sec_type":"BAG","samples":6,"paper":0,"median_pct":5.1,"median_ci":{"lo":2.4,"hi":7.14},"avg_usd":36.4},{"sec_type":"STK","samples":1,"paper":1,"median_pct":0.08,"median_ci":null,"avg_usd":5}],"rows":[{"at":"2026-07-21T18:40:00.000Z","symbol":"SPX","path":"hosted_sweep","state":"take_profit","sec_type":"BAG","side":"SELL","mark":8.35,"fill":7.9,"qty":1,"cost_usd":45,"cost_pct":5.39,"paper":false,"commission_usd":5.6},{"at":"2026-07-19T15:10:00.000Z","symbol":"SPX","path":"auto_close","state":"stop_loss","sec_type":"BAG","side":"SELL","mark":2.1,"fill":1.95,"qty":2,"cost_usd":30,"cost_pct":7.14,"paper":false,"commission_usd":11.2},{"at":"2026-07-18T14:02:00.000Z","symbol":"RKLB","path":"auto_close","state":"profit_trail","sec_type":"STK","side":"SELL","mark":61.25,"fill":61.2,"qty":100,"cost_usd":5,"cost_pct":0.08,"paper":true,"commission_usd":1}]},"protection_advice":[{"rule":"daily_loss","suggested":{"enabled":true,"max_loss_usd":1130},"replay":{"days_hit":1,"skipped":0,"skipped_wins":0,"skipped_losses":0,"skipped_pnl":0,"unknown_open":0},"reason":"9 个亏钱日平均 -$561.44,最差一天 -$1604.89。线取亏钱日平均的 2 倍(-$1130.00)。放回这本账上走一遍:1 天净亏碰到过线,到线之后当天没有再开过新仓,这条线在这本账上一笔也没拦到。到线之前已经开着的仓照常走完,它们的亏损这条线管不着。线是拿这同一段历史定的,往后未必还合适;回放按整本账算,真规则只数经本软件发出的单。","source":"职业交易员与自营公司的日亏上限 · 坏日子不许变成灾难日"},{"rule":"stoploss_guard","suggested":{"enabled":true,"lookback_minutes":120,"trigger_count":3,"pause_minutes":60},"reason":"最长连亏 4 笔。两小时内止损 3 次就歇一小时,先把\"马上赚回来\"那一段挡掉。这本账上,两小时内接连了结 3 笔亏损、够它停一次的情形出现过 0 回:按亏损了结来数,这组参数一次也凑不够。它只数持仓追踪到价触发的止损类平仓;追踪上点的「立即平仓」、在 TWS 里直接下的单、指令框里手敲的平仓都不算。","source":"Mark Douglas / Brett Steenbarger · 报复性交易;freqtrade Protections"}],"trades":[{"id":"stk:p9039","kind":"stock","symbol":"RKLB","label":"RKLB 做多","opened_at":"2026-07-28T07:31:00.000Z","closed_at":"2026-07-28T19:11:00.000Z","pnl":-297.21,"net_of_commission":true,"risk":null,"r":null,"exposure":9491,"hold_minutes":700,"paper":false,"risk_basis":null,"r_missing":"late_stop"},{"id":"ib:9038","kind":"butterfly","symbol":"SPX","label":"SPX 7790/7815/7840 看跌蝴蝶 买入","opened_at":"2026-07-28T04:55:00.000Z","closed_at":"2026-07-28T07:59:00.000Z","pnl":-403.87,"net_of_commission":true,"risk":570,"r":-0.71,"exposure":570,"hold_minutes":184,"paper":false,"risk_basis":"max_loss","r_missing":null},{"id":"stk:p9035","kind":"stock","symbol":"PLTR","label":"PLTR 做多","opened_at":"2026-07-25T11:53:00.000Z","closed_at":"2026-07-27T11:19:00.000Z","pnl":-188.74,"net_of_commission":true,"risk":350,"r":-0.54,"exposure":8754,"hold_minutes":2846,"paper":false,"risk_basis":"stop","r_missing":null},{"id":"ib:9037","kind":"butterfly","symbol":"SPX","label":"SPX 7785/7810/7835 看涨蝴蝶 买入","opened_at":"2026-07-26T21:15:00.000Z","closed_at":"2026-07-26T22:22:00.000Z","pnl":-172.59,"net_of_commission":true,"risk":500,"r":-0.35,"exposure":500,"hold_minutes":67,"paper":false,"risk_basis":"max_loss","r_missing":null},{"id":"ib:9036","kind":"butterfly","symbol":"SPX","label":"SPX 7780/7805/7830 看跌蝴蝶 买入","opened_at":"2026-07-26T18:34:00.000Z","closed_at":"2026-07-26T19:53:00.000Z","pnl":1007.61,"net_of_commission":true,"risk":460,"r":2.19,"exposure":460,"hold_minutes":79,"paper":false,"risk_basis":"max_loss","r_missing":null},{"id":"ib:9034","kind":"butterfly","symbol":"SPX","label":"SPX 7770/7795/7820 看跌蝴蝶 买入","opened_at":"2026-07-25T09:25:00.000Z","closed_at":"2026-07-25T10:22:00.000Z","pnl":884.83,"net_of_commission":true,"risk":430,"r":2.06,"exposure":430,"hold_minutes":57,"paper":false,"risk_basis":"max_loss","r_missing":null},{"id":"stk:p9031","kind":"stock","symbol":"NVDA","label":"NVDA 做多","opened_at":"2026-07-22T16:53:00.000Z","closed_at":"2026-07-24T07:04:00.000Z","pnl":642.74,"net_of_commission":true,"risk":null,"r":null,"exposure":9971,"hold_minutes":2291,"paper":false,"risk_basis":null,"r_missing":"no_stop"},{"id":"ib:9033","kind":"butterfly","symbol":"SPX","label":"SPX 7765/7790/7815 看涨蝴蝶 买入","opened_at":"2026-07-24T01:54:00.000Z","closed_at":"2026-07-24T03:53:00.000Z","pnl":-407.71,"net_of_commission":true,"risk":470,"r":-0.87,"exposure":470,"hold_minutes":119,"paper":false,"risk_basis":"max_loss","r_missing":null},{"id":"ib:9032","kind":"butterfly","symbol":"SPX","label":"SPX 7760/7785/7810 看跌蝴蝶 买入","opened_at":"2026-07-23T23:58:00.000Z","closed_at":"2026-07-24T03:12:00.000Z","pnl":1171.29,"net_of_commission":true,"risk":580,"r":2.02,"exposure":580,"hold_minutes":194,"paper":false,"risk_basis":"max_loss","r_missing":null},{"id":"stk:p9027","kind":"stock","symbol":"RKLB","label":"RKLB 做多","opened_at":"2026-07-19T21:39:00.000Z","closed_at":"2026-07-22T19:11:00.000Z","pnl":-338.41,"net_of_commission":true,"risk":399,"r":-0.85,"exposure":9964,"hold_minutes":4172,"paper":false,"risk_basis":"stop","r_missing":null},{"id":"ib:9030","kind":"butterfly","symbol":"SPX","label":"SPX 7750/7775/7800 看跌蝴蝶 买入","opened_at":"2026-07-22T14:18:00.000Z","closed_at":"2026-07-22T15:48:00.000Z","pnl":-245.5,"net_of_commission":true,"risk":490,"r":-0.5,"exposure":490,"hold_minutes":90,"paper":false,"risk_basis":"max_loss","r_missing":null},{"id":"ib:9029","kind":"butterfly","symbol":"SPX","label":"SPX 7745/7770/7795 看涨蝴蝶 买入","opened_at":"2026-07-21T07:26:00.000Z","closed_at":"2026-07-21T09:05:00.000Z","pnl":944.01,"net_of_commission":true,"risk":370,"r":2.55,"exposure":370,"hold_minutes":99,"paper":false,"risk_basis":"max_loss","r_missing":null},{"id":"ib:9028","kind":"butterfly","symbol":"SPX","label":"SPX 7740/7765/7790 看跌蝴蝶 买入","opened_at":"2026-07-21T05:06:00.000Z","closed_at":"2026-07-21T07:58:00.000Z","pnl":946.37,"net_of_commission":true,"risk":430,"r":2.2,"exposure":430,"hold_minutes":172,"paper":false,"risk_basis":"max_loss","r_missing":null},{"id":"stk:p9023","kind":"stock","symbol":"PLTR","label":"PLTR 做多","opened_at":"2026-07-17T02:24:00.000Z","closed_at":"2026-07-20T01:52:00.000Z","pnl":-1480,"net_of_commission":true,"risk":null,"r":null,"exposure":9844,"hold_minutes":4288,"paper":false,"risk_basis":null,"r_missing":"no_stop"},{"id":"ib:9026","kind":"butterfly","symbol":"SPX","label":"SPX 7730/7755/7780 看跌蝴蝶 买入","opened_at":"2026-07-19T19:02:00.000Z","closed_at":"2026-07-19T19:28:00.000Z","pnl":-124.89,"net_of_commission":true,"risk":330,"r":-0.38,"exposure":330,"hold_minutes":26,"paper":false,"risk_basis":"max_loss","r_missing":null},{"id":"ib:9025","kind":"butterfly","symbol":"SPX","label":"SPX 7725/7750/7775 看涨蝴蝶 买入","opened_at":"2026-07-18T11:55:00.000Z","closed_at":"2026-07-18T12:25:00.000Z","pnl":-386.08,"net_of_commission":true,"risk":530,"r":-0.73,"exposure":530,"hold_minutes":30,"paper":false,"risk_basis":"max_loss","r_missing":null},{"id":"ib:9024","kind":"butterfly","symbol":"SPX","label":"SPX 7720/7745/7770 看跌蝴蝶 买入","opened_at":"2026-07-18T09:30:00.000Z","closed_at":"2026-07-18T12:05:00.000Z","pnl":402.67,"net_of_commission":true,"risk":380,"r":1.06,"exposure":380,"hold_minutes":155,"paper":false,"risk_basis":"max_loss","r_missing":null},{"id":"ib:9022","kind":"butterfly","symbol":"SPX","label":"SPX 7710/7735/7760 看跌蝴蝶 买入","opened_at":"2026-07-17T00:14:00.000Z","closed_at":"2026-07-17T00:57:00.000Z","pnl":1173.86,"net_of_commission":true,"risk":450,"r":2.61,"exposure":450,"hold_minutes":43,"paper":false,"risk_basis":"max_loss","r_missing":null},{"id":"stk:p9019","kind":"stock","symbol":"NVDA","label":"NVDA 做多","opened_at":"2026-07-14T07:28:00.000Z","closed_at":"2026-07-16T20:12:00.000Z","pnl":274.15,"net_of_commission":true,"risk":null,"r":null,"exposure":5380,"hold_minutes":3644,"paper":false,"risk_basis":null,"r_missing":"late_stop"},{"id":"ib:9021","kind":"butterfly","symbol":"SPX","label":"SPX 7705/7730/7755 看涨蝴蝶 买入","opened_at":"2026-07-15T16:51:00.000Z","closed_at":"2026-07-15T17:58:00.000Z","pnl":796.7,"net_of_commission":true,"risk":560,"r":1.42,"exposure":560,"hold_minutes":67,"paper":false,"risk_basis":"max_loss","r_missing":null},{"id":"ib:9020","kind":"butterfly","symbol":"SPX","label":"SPX 7700/7725/7750 看跌蝴蝶 买入","opened_at":"2026-07-15T13:45:00.000Z","closed_at":"2026-07-15T16:08:00.000Z","pnl":-219.64,"net_of_commission":true,"risk":370,"r":-0.59,"exposure":370,"hold_minutes":143,"paper":false,"risk_basis":"max_loss","r_missing":null},{"id":"ib:9018","kind":"butterfly","symbol":"SPX","label":"SPX 7690/7715/7740 看跌蝴蝶 买入","opened_at":"2026-07-14T04:17:00.000Z","closed_at":"2026-07-14T07:41:00.000Z","pnl":-473.75,"net_of_commission":true,"risk":570,"r":-0.83,"exposure":570,"hold_minutes":204,"paper":false,"risk_basis":"max_loss","r_missing":null},{"id":"stk:p9015","kind":"stock","symbol":"RKLB","label":"RKLB 做多","opened_at":"2026-07-11T11:41:00.000Z","closed_at":"2026-07-12T23:46:00.000Z","pnl":-113.32,"net_of_commission":true,"risk":null,"r":null,"exposure":9096,"hold_minutes":2165,"paper":false,"risk_basis":null,"r_missing":"no_stop"},{"id":"ib:9017","kind":"butterfly","symbol":"SPX","label":"SPX 7685/7710/7735 看涨蝴蝶 买入","opened_at":"2026-07-12T21:11:00.000Z","closed_at":"2026-07-12T23:37:00.000Z","pnl":-222.95,"net_of_commission":true,"risk":340,"r":-0.66,"exposure":340,"hold_minutes":146,"paper":false,"risk_basis":"max_loss","r_missing":null},{"id":"ib:9016","kind":"butterfly","symbol":"SPX","label":"SPX 7680/7705/7730 看跌蝴蝶 买入","opened_at":"2026-07-12T18:37:00.000Z","closed_at":"2026-07-12T20:18:00.000Z","pnl":977.08,"net_of_commission":true,"risk":350,"r":2.79,"exposure":350,"hold_minutes":101,"paper":false,"risk_basis":"max_loss","r_missing":null},{"id":"ib:9014","kind":"butterfly","symbol":"SPX","label":"SPX 7670/7695/7720 看跌蝴蝶 买入","opened_at":"2026-07-11T09:20:00.000Z","closed_at":"2026-07-11T12:01:00.000Z","pnl":-193.93,"net_of_commission":true,"risk":380,"r":-0.51,"exposure":380,"hold_minutes":161,"paper":false,"risk_basis":"max_loss","r_missing":null},{"id":"ib:9013","kind":"butterfly","symbol":"SPX","label":"SPX 7665/7690/7715 看涨蝴蝶 买入","opened_at":"2026-07-10T02:24:00.000Z","closed_at":"2026-07-10T04:27:00.000Z","pnl":-388.68,"net_of_commission":true,"risk":450,"r":-0.86,"exposure":450,"hold_minutes":123,"paper":false,"risk_basis":"max_loss","r_missing":null},{"id":"ib:9012","kind":"butterfly","symbol":"SPX","label":"SPX 7660/7685/7710 看跌蝴蝶 买入","opened_at":"2026-07-09T23:34:00.000Z","closed_at":"2026-07-10T02:55:00.000Z","pnl":-299.67,"net_of_commission":true,"risk":440,"r":-0.68,"exposure":440,"hold_minutes":201,"paper":false,"risk_basis":"max_loss","r_missing":null},{"id":"stk:p9011","kind":"stock","symbol":"PLTR","label":"PLTR 做多","opened_at":"2026-07-08T16:27:00.000Z","closed_at":"2026-07-10T02:44:00.000Z","pnl":415.83,"net_of_commission":true,"risk":323,"r":1.29,"exposure":8070,"hold_minutes":2057,"paper":true,"risk_basis":"stop","r_missing":null},{"id":"ib:9010","kind":"butterfly","symbol":"SPX","label":"SPX 7650/7675/7700 看跌蝴蝶 买入","opened_at":"2026-07-08T14:24:00.000Z","closed_at":"2026-07-08T17:48:00.000Z","pnl":671.57,"net_of_commission":true,"risk":450,"r":1.49,"exposure":450,"hold_minutes":204,"paper":true,"risk_basis":"max_loss","r_missing":null},{"id":"ib:9009","kind":"butterfly","symbol":"SPX","label":"SPX 7645/7670/7695 看涨蝴蝶 买入","opened_at":"2026-07-07T06:45:00.000Z","closed_at":"2026-07-07T10:06:00.000Z","pnl":434.26,"net_of_commission":true,"risk":320,"r":1.36,"exposure":320,"hold_minutes":201,"paper":true,"risk_basis":"max_loss","r_missing":null},{"id":"ib:9008","kind":"butterfly","symbol":"SPX","label":"SPX 7640/7665/7690 看跌蝴蝶 买入","opened_at":"2026-07-07T04:12:00.000Z","closed_at":"2026-07-07T05:26:00.000Z","pnl":-259.85,"net_of_commission":true,"risk":470,"r":-0.55,"exposure":470,"hold_minutes":74,"paper":true,"risk_basis":"max_loss","r_missing":null},{"id":"stk:p9007","kind":"stock","symbol":"NVDA","label":"NVDA 做多","opened_at":"2026-07-05T21:23:00.000Z","closed_at":"2026-07-07T03:02:00.000Z","pnl":-298.78,"net_of_commission":true,"risk":null,"r":null,"exposure":9389,"hold_minutes":1779,"paper":true,"risk_basis":null,"r_missing":"no_stop"},{"id":"ib:9006","kind":"butterfly","symbol":"SPX","label":"SPX 7630/7655/7680 看跌蝴蝶 买入","opened_at":"2026-07-05T18:53:00.000Z","closed_at":"2026-07-05T22:00:00.000Z","pnl":501.92,"net_of_commission":true,"risk":400,"r":1.25,"exposure":400,"hold_minutes":187,"paper":true,"risk_basis":"max_loss","r_missing":null},{"id":"stk:p9003","kind":"stock","symbol":"RKLB","label":"RKLB 做多","opened_at":"2026-07-03T02:28:00.000Z","closed_at":"2026-07-05T11:00:00.000Z","pnl":-220.37,"net_of_commission":true,"risk":384,"r":-0.57,"exposure":9612,"hold_minutes":3392,"paper":true,"risk_basis":"stop","r_missing":null},{"id":"ib:9005","kind":"butterfly","symbol":"SPX","label":"SPX 7625/7650/7675 看涨蝴蝶 买入","opened_at":"2026-07-04T12:00:00.000Z","closed_at":"2026-07-04T14:15:00.000Z","pnl":-298.31,"net_of_commission":true,"risk":570,"r":-0.52,"exposure":570,"hold_minutes":135,"paper":true,"risk_basis":"max_loss","r_missing":null},{"id":"ib:9004","kind":"butterfly","symbol":"SPX","label":"SPX 7620/7645/7670 看跌蝴蝶 买入","opened_at":"2026-07-04T09:45:00.000Z","closed_at":"2026-07-04T10:29:00.000Z","pnl":-320.9,"net_of_commission":true,"risk":450,"r":-0.71,"exposure":450,"hold_minutes":44,"paper":true,"risk_basis":"max_loss","r_missing":null},{"id":"ib:9002","kind":"butterfly","symbol":"SPX","label":"SPX 7610/7635/7660 看跌蝴蝶 买入","opened_at":"2026-07-03T00:02:00.000Z","closed_at":"2026-07-03T02:29:00.000Z","pnl":782.82,"net_of_commission":true,"risk":550,"r":1.42,"exposure":550,"hold_minutes":147,"paper":true,"risk_basis":"max_loss","r_missing":null},{"id":"ib:9001","kind":"butterfly","symbol":"SPX","label":"SPX 7605/7630/7655 看涨蝴蝶 买入","opened_at":"2026-07-01T16:41:00.000Z","closed_at":"2026-07-01T18:06:00.000Z","pnl":-331.63,"net_of_commission":true,"risk":530,"r":-0.63,"exposure":530,"hold_minutes":85,"paper":true,"risk_basis":"max_loss","r_missing":null},{"id":"ib:9000","kind":"butterfly","symbol":"SPX","label":"SPX 7600/7625/7650 看跌蝴蝶 买入","opened_at":"2026-07-01T13:45:00.000Z","closed_at":"2026-07-01T17:09:00.000Z","pnl":859.8,"net_of_commission":true,"risk":390,"r":2.2,"exposure":390,"hold_minutes":204,"paper":true,"risk_basis":"max_loss","r_missing":null}],"excluded":{"open":1,"unknown":0,"no_cost":2},"notes":["券商成交里认得出的是股票与三腿蝴蝶;别的期权结构要靠 Flex 导入才进得了账本"]}),
  macroBoard: async () => MACRO,
  macroExtras: async () => MACRO_EXTRAS,
  // ---- 重要事件:相对"现在"摆几条,预览台什么时候打开都能看见顶上那条 ----
  listEvents: async () => {
    const H = 3600_000;
    const now = Date.now();
    const et = (t) => ({
      date_et: new Date(t).toLocaleDateString('en-CA', { timeZone: 'America/New_York' }),
      time_et: new Date(t).toLocaleTimeString('en-GB', { timeZone: 'America/New_York', hour: '2-digit', minute: '2-digit', hour12: false }),
    });
    const mk = (id, kind, title, at, over) => ({ id, kind, title, at, ...et(at), stars: 4, impact: 'high', source: 'feed', linger_min: 90, ...(over || {}) });
    return {
      events: [
        mk('builtin:ppi:x', 'ppi', 'PPI(9月)', now - 2.5 * H, { source: 'builtin' }),
        mk('builtin:claims:x', 'claims', '初请失业金(截至 10-10 当周)', now + 2 * H + 13 * 60_000, { items: [{ title: 'Unemployment Claims', forecast: '199K', previous: '197K' }] }),
        mk('builtin:cpi:x', 'cpi', 'CPI(9月)', now + 2 * H + 13 * 60_000, { stars: 5,
          items: [
            { title: 'Core CPI m/m', forecast: '0.2%', previous: '0.3%' }, { title: 'Core CPI y/y', forecast: '2.5%', previous: '2.4%' },
            { title: 'CPI m/m', forecast: '0.6%', previous: '0.4%' }, { title: 'CPI y/y', forecast: '3.6%', previous: '3.4%' },
          ],
        }),
        mk('feed:fed_speech:x', 'fed_speech', '美联储讲话(Warsh)', now + 6 * H, { stars: 5, linger_min: 60, items: [{ title: 'Fed Chairman Warsh Speaks', forecast: '', previous: '' }] }),
        mk('custom:x', 'custom', 'CRWV 发债', now + 25 * H, { source: 'custom', note: '数据中心板块都要看' }),
        mk('builtin:fomc:x', 'fomc', 'FOMC 利率决议', now + 8 * 24 * H, { stars: 5, source: 'builtin', linger_min: 150 }),
      ],
      config: { enabled: true, feed: true, min_stars: 4, lead_minutes: [60, 15], sector_min_stocks: 3, sector_share: 0.6, sector_move_pct: 3, cross_market: true, cross_market_pct: 1.5, cross_lag_pct: 1 },
      cross: mk('cross:x:down', 'cross', '美股 −2.5%,韩股 ETF 没跟跌:开盘可能补跌', now + 3 * H, {
        source: 'builtin', linger_min: 150,
        note: '韩股 EWY −0.4%(差 2.1 点)。开盘前做空这些 ETF(EWY / KORU)是套利区间;3 倍杠杆的一天能走 10% 以上,先看 TWS 里的盘后价。',
        cross: { direction: 'down', us_pct: -2.5, markets: [{ key: 'kr', name: '韩股', symbol: 'EWY', etf_pct: -0.4, gap: 2.1, open_at: now + 3 * H, instruments: [{ symbol: 'EWY', change_pct: -0.4, last: 60.1 }, { symbol: 'KORU', change_pct: -1.3, last: 28.6 }] }] },
      }),
      cross_status: { in_window: true, at: now - 30_000, error: null },
      feed: { at: now - 40 * 60_000, error: null, count: 2 },
      at: now,
    };
  },
  setEventsConfig: async (config) => ({ config: { enabled: true, feed: true, min_stars: 4, lead_minutes: [60, 15], sector_min_stocks: 3, sector_share: 0.6, sector_move_pct: 3, cross_market: true, cross_market_pct: 1.5, cross_lag_pct: 1, ...config } }),
  addEvent: async (spec) => ({ event: { id: 'custom:new', kind: 'custom', title: spec.title, at: Date.now() + 3600_000, date_et: spec.date_et, time_et: spec.time_et, impact: 'high', source: 'custom', linger_min: 90 } }),
  removeEvent: async (id) => ({ deleted: id }),
  // 持仓追踪:一多一空、一个正股一个期权、一只在追踪的 SPX 蝴蝶,覆盖盈亏正负两侧
  listPositions: async () => ({positions:[
    {key:'模拟|SPX|BAG|20261008|+1x7725C,-2x7750C,+1x7775C', account:'模拟', symbol:'SPX', sec_type:'BAG',
     leg:'20261008|+1x7725C,-2x7750C,+1x7775C', label:'买入看涨蝴蝶 7725/7750/7775', kind:'butterfly', net_side:'debit',
     quantity:1, avg_cost:450.0, multiplier:100, currency:'USD',
     market_price:5.23, market_value:523, unrealized_pnl:73, tracked:true, contract:FLY_CONTRACT},
    {key:'模拟|NVDA|STK', account:'模拟', symbol:'NVDA', sec_type:'STK',
     quantity:100, avg_cost:180.0, multiplier:1, currency:'USD',
     market_price:219.74, market_value:21974, unrealized_pnl:3974, tracked:true,
     contract:{secType:'STK',symbol:'NVDA',exchange:'SMART',currency:'USD'}},
    {key:'模拟|TSLA|STK', account:'模拟', symbol:'TSLA', sec_type:'STK',
     quantity:-50, avg_cost:400.0, multiplier:1, currency:'USD',
     market_price:412.30, market_value:-20615, unrealized_pnl:-615, tracked:false,
     contract:{secType:'STK',symbol:'TSLA',exchange:'SMART',currency:'USD'}},
    {key:'模拟|AAPL|OPT', account:'模拟', symbol:'AAPL', sec_type:'OPT',
     quantity:2, avg_cost:550.0, multiplier:100, currency:'USD',
     market_price:6.20, market_value:1240, unrealized_pnl:140, tracked:false,
     contract:{secType:'OPT',symbol:'AAPL',exchange:'SMART',currency:'USD',
               lastTradeDateOrContractMonth:'20260918',strike:320,right:'C',multiplier:'100'}}]}),
  listTrackers: async () => ({tracks:[
    {id:'tk1', created_at:'2026-08-21T13:00:00Z', updated_at:'2026-08-21T13:30:00Z',
     account:'IBKR模拟', symbol:'NVDA', sec_type:'STK',
     contract:{secType:'STK',symbol:'NVDA'},
     targets:{take_profit:240.0, stop_loss:200.0, trail_pct:5},
     auto_close:{enabled:true, order_type:'MKT', slippage_pct:0.3, host_at_broker:true},
     enabled:true, peak:225.0, fired_at:null, fired_state:'', fired_record:'', note:''},
    // 蝶式预设($450 的蝶:$100 起算 = 0.2222 倍,$200 收紧 = 0.4444 倍)+ 两条标的止损线
    {id:'tk2', created_at:'2026-10-08T14:02:00Z', updated_at:'2026-10-08T14:02:00Z',
     account:'模拟', symbol:'SPX', sec_type:'BAG', leg:'20261008|+1x7725C,-2x7750C,+1x7775C', contract:FLY_CONTRACT,
     targets:{take_profit:null, stop_loss:null, trail_pct:null, profit_drawdown_pct:null,
              profit_drawdown_tiers:[{above:0,pct:40},{above:0.444444,pct:30},{above:3,pct:20}],
              profit_drawdown_late:{after:'15:00',factor:0.5}, profit_drawdown_arm:0.222222, profit_drawdown_floor:0.2,
              spot_target:null, spot_stop_below:7700, spot_stop_above:7790},
     auto_close:{enabled:true, order_type:'LMT', slippage_pct:0.3, close_fraction_pct:100, host_at_broker:false, chase_max_pct:10},
     enabled:true, peak:5.4, fired_at:null, fired_state:'', fired_record:'', note:''}]}),
  addTracker: async()=>({}), updateTracker: async()=>({}),
  deleteTracker: async()=>({}), closePositionNow: async()=>({fired:{reason:'手动平仓'}}),
  // 标的目标价试算:标的走到目标价时值多少、赚多少(只读,不建追踪也不发单)
  previewSpotTarget: async (_key, spotTarget) => ({
    spot_target: {
      spot_target: spotTarget, spot: 219.74, price: spotTarget,
      pnl: (spotTarget - 180) * 100, pnl_pct: ((spotTarget - 180) / 180) * 100,
      sigma: null, sigma_source: 'none', structure: '正股', reason: '',
    },
    structure: { kind: 'stock', label: '正股' },
  }),
  pollTrackers: async () => ({rows:[
    {id:'tk1', state:'holding', price:219.74, peak:225.0, trail_stop:213.75,
     unrealized_pnl:3974, unrealized_pct:22.08, reason:'', stop_effective:213.75},
    {id:'tk2', state:'holding', price:5.23, peak:5.4, trail_stop:null, cost_basis:450,
     unrealized_pnl:73, unrealized_pct:16.22, reason:'', stop_effective:null,
     profit_peak:90, profit_drawdown_pct:18.89, profit_drawdown_threshold:null, profit_trail_stop:null,
     spot_stop:{below:7700, above:7790, spot:7722.35, spot_note:'', hit:null, reason:''}}],
    fired:[], blocked:[],
    loop:{running:true, interval_ms:1000, ticks:1287, slow_ticks:0, last_ms:86, max_ms:240, age_ms:320, last_error:''}}),
  reconcileTrackers: async () => ({hosted:[
    {id:'tk1', symbol:'NVDA', orders:[
      {kind:'tp', label:'托管止盈 240.0', quantity:100, lmt_price:240.0, order_id:901},
      {kind:'sl', label:'托管止损 200.0', quantity:100, aux_price:200.0, order_id:902},
      {kind:'trail', label:'托管跟踪止损 5%', quantity:100, trailing_percent:5, order_id:903}]}],
    blocked:[], quote_maybe_delayed:true}),
  // 优质股追踪:增删改就地改 QUALITY,预览台里点一点也有反应
  listQuality: async () => {
    const at = new Date(Date.now() - 2000).toISOString();
    return {...QUALITY, monitor: {...QUALITY.monitor, last_at: at},
      stocks: QUALITY.stocks.map((s) => ({...s, metrics_at: s.metrics ? at : null}))};
  },
  addQuality: async (symbol, note) => {
    const sym = String(symbol || '').trim().toUpperCase();
    if (QUALITY.stocks.some((s) => s.symbol === sym)) throw new Error(`已经在追踪 ${sym} 了`);
    const now = new Date().toISOString();
    const stock = {id:'q' + Date.now(), created_at:now, updated_at:now, symbol:sym, note:String(note || '').slice(0, 60),
      enabled:1, states:{}, events:[], metrics:null, metrics_at:null};
    QUALITY.stocks.push(stock);
    return {stock};
  },
  updateQuality: async (spec) => {
    const s = QUALITY.stocks.find((x) => x.id === spec.id);
    if (!s) throw new Error('没有这条追踪');
    if (spec.enabled !== undefined) s.enabled = spec.enabled ? 1 : 0;
    if (spec.note !== undefined) s.note = String(spec.note).slice(0, 60);
    return {stock: s};
  },
  removeQuality: async (id) => {
    const n = QUALITY.stocks.length;
    QUALITY.stocks = QUALITY.stocks.filter((x) => x.id !== id);
    return {deleted: n - QUALITY.stocks.length};
  },
  // 股票池的两个开关:盯价位 = alert_watches 里有这一行,盯异动 = quality_stocks 里有。
  // 上限(各 30 只)由引擎判,开不上的在 skipped 里说原因——预览台照同一套演一遍。
  setPoolWatch: async (symbol, patch) => {
    const sym = String(symbol || '').trim().toUpperCase();
    const skipped = [];
    if (patch && patch.anomaly !== undefined) {
      if (patch.anomaly) {
        if (QUALITY.stocks.length >= (QUALITY.max || 30)) skipped.push('异动已达 ' + (QUALITY.max || 30) + ' 只上限,' + sym + ' 没打开');
        else if (!QUALITY.stocks.some((s) => s.symbol === sym)) {
          const now = new Date().toISOString();
          QUALITY.stocks.push({id:'q' + Date.now(), created_at:now, updated_at:now, symbol:sym, note:'', enabled:1, states:{}, events:[], metrics:null, metrics_at:null, levels_status:'pending'});
        }
      } else QUALITY.stocks = QUALITY.stocks.filter((s) => s.symbol !== sym);
    }
    if (patch && patch.price !== undefined) {
      if (patch.price) {
        if (!WATCHES.some((w) => w.symbol === sym)) WATCHES.push({id:'w' + Date.now(), symbol:sym, step:5, enabled:1, levels:[], events:[], last_price:null, wall:null});
      } else WATCHES = WATCHES.filter((w) => w.symbol !== sym);
    }
    return {symbol: sym, price_on: WATCHES.some((w) => w.symbol === sym), anomaly_on: QUALITY.stocks.some((s) => s.symbol === sym), skipped};
  },
  setQualityConfig: async (config) => { QUALITY.config = {...QUALITY.config, ...config}; return {config: QUALITY.config}; },
  // 置顶弹窗在主进程里,预览台没有:记下来就好(window.__dafriPopups 可在控制台里看)。
  // 单次上限照主进程的 MAX_INCOMING:超出的如实报成 dropped,界面要把这几条退回系统通知
  showPopup: async (items, updown) => {
    (window.__dafriPopups = window.__dafriPopups || []).push({items, updown});
    const n = Array.isArray(items) ? items.length : 0;
    return {shown: Math.min(n, 20), dropped: Math.max(0, n - 20)};
  },
  setTheme: async()=>({}), pickExportPath: async()=>null,
  confirm: async()=>true, notify: async()=>({}),
  // 预览台里也把事件通道接起来:主进程发来的跳页(弹窗的「查看」)、引擎事件都能在控制台里手动发一条,
  //   window.__dafriEmit('menu', {action:'navigate', page:'quality', symbol:'UBER'})
  // ——不然"从弹窗跳回某一行"这条路在预览台里根本走不到,只能等真机才发现它坏了。
  on: (channel, handler) => {
    const list = (MOCK_LISTENERS[channel] = MOCK_LISTENERS[channel] || []);
    list.push(handler);
    return () => {
      const i = list.indexOf(handler);
      if (i >= 0) list.splice(i, 1);
    };
  },
};

const MOCK_LISTENERS = {};
window.__dafriEmit = (channel, payload) => {
  (MOCK_LISTENERS[channel] || []).forEach((h) => h(payload));
};

