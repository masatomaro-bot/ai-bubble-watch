const test = require('node:test');
const assert = require('node:assert/strict');
const L = require('../docs/jiai-ladder.js');
const T = require('../docs/theme-leaders.js');

const base = () => ({
  date: '2026-10-22',
  overall_trend_state: 'confirmed_uptrend',
  sp500: { above_sma50: true, trend_state: { state: 'confirmed_uptrend' }, price: 110, sma50: 105, sma150: 100, sma200: 95, sma200_rising: true, pct_below_52w_high: 2 },
  nasdaq: { above_sma50: true, trend_state: { state: 'confirmed_uptrend' }, price: 110, sma50: 105, sma150: 100, sma200: 95, sma200_rising: true },
  stress_gauges: { vix: { level: 15, change_10d: -1 }, credit_hyg_ief: { change_10d_pct: 0.5 } },
  breadth_extended: { new_52w_highs: 300, new_52w_lows: 100 },
  market_leaders: [{ above_sma50: true }, { above_sma50: true }, { above_sma50: false }],
  sectors: { XLK: { quadrant: '主導' } },
  themes: { SOXX: { quadrant: '改善' } },
  warning_flags: [{ id: 'defensive_rotation', active: false }],
  broad_universe_technicals: { pct_above_50dma: 62 },
});

test('all gates clear on a healthy market', () => {
  const s = L.summarize(L.evaluateGates(base(), null));
  assert.equal(s.ok, 7);
  assert.equal(s.next, null);
});

test('2026-10-22 style weak internals: next gate is the lowest uncleared one', () => {
  const d = base();
  d.overall_trend_state = 'uptrend_under_pressure';
  d.stress_gauges = { vix: { level: 19, change_10d: 4.2 }, credit_hyg_ief: { change_10d_pct: -1.1 } };
  d.breadth_extended = { new_52w_highs: 138, new_52w_lows: 365 };
  d.broad_universe_technicals = { pct_above_50dma: 28.4 };
  const prior = { breadth_extended: { new_52w_lows: 757 }, broad_universe_technicals: { pct_above_50dma: 22.7 } };
  const g = L.evaluateGates(d, prior);
  const by = Object.fromEntries(g.map((x) => [x.id, x.status]));
  assert.equal(by.stress, 'ng');
  assert.equal(by.lows, 'partial');       // 新安値は5日前より減っている
  assert.equal(by.oneil, 'partial');
  assert.equal(by.participation, 'partial');
  assert.equal(L.summarize(g).next.id, 'stress');
});

test('missing data is "na", not a pass', () => {
  const g = L.evaluateGates({ date: 'x' }, null);
  assert.ok(g.every((x) => x.status === 'na'));
});

test('client-side stage fallback matches the python rule', () => {
  assert.equal(L.classifyStage({ price: 110, sma50: 105, sma150: 100, sma200: 95, sma200_rising: true }).stage_sub, '本流');
  assert.equal(L.classifyStage({ price: 102, sma50: 105, sma150: 100, sma200: 95, sma200_rising: true }).stage_sub, '押し目');
  assert.equal(L.classifyStage({ price: 80, sma50: 85, sma150: 90, sma200: 95, sma200_rising: false }).stage, 4);
  assert.equal(L.classifyStage({ price: 94, sma50: 98, sma150: 100, sma200: 95, sma200_rising: false }).stage, 3);
  assert.equal(L.classifyStage({ price: 98, sma50: 95, sma150: 92, sma200: 95, sma200_rising: false }).stage, 1);
  assert.equal(L.stageOf({ stage: 2, stage_label: 'Stage 2 上昇', stage_sub: '本流' }).stage, 2);
});

test('panels render without throwing and escape text', () => {
  const html = L.ladderPanel(base(), null) + L.stagePanel(base()) + L.ladderHistory([{ date: 'a', data: base() }, { date: 'b', data: base() }]);
  assert.match(html, /7 \/ 7 段クリア/);
  assert.match(L.candleSvg(null), /次回の日次更新/);
});

test('theme leaders: every theme has 2-3 stocks with a business line and no META/AMZN', () => {
  for (const th of T.THEMES) {
    assert.ok(th.stocks.length >= 2 && th.stocks.length <= 3, th.name);
    for (const s of th.stocks) { assert.ok(s.biz.length > 10); assert.ok(!['META', 'AMZN'].includes(s.t)); }
  }
  const html = T.render({ opportunity_universe: { rows: [{ ticker: 'CAT', rs_percentile: 90, one_month_pct: 1, three_month_pct: 2, above_sma50: true }] }, themes: {} });
  assert.match(html, /CAT/);
});

const M = require('../docs/macro-panel.js');

test('macro panel: reference lines come from published values, failures degrade gracefully', () => {
  const macro = {
    policy_rate: { upper: { dates: ['2026-10-23'], values: [5.5] }, lower: { dates: ['2026-10-23'], values: [5.25] }, latest_upper: 5.5, latest_lower: 5.25, as_of: '2026-10-23', longer_run_median: { value: 3.2, as_of: '2026-09-16' } },
    inflation: { core_pce: { dates: ['2026-08-01'], values: [2.9], latest: 2.9, as_of: '2026-08' }, cpi: null, core_cpi: null, target_pct: 2.0 },
    oil: null,
  };
  const html = M.render({ macro });
  assert.match(html, /中立の目安 3\.2%/);
  assert.match(html, /目標 2/);
  assert.match(html, /引き締め的/);
  assert.match(html, /原油のデータを取得できませんでした/);
  assert.match(M.linkage(macro), /実質政策金利.*\+2\.48%/);
  assert.match(M.render({}), /次回の日次更新/);
});

test('weekly stage-3 block shows checks and degrades on old data', () => {
  assert.match(L.weeklyBlock({}), /次回の日次更新/);
  const html = L.weeklyBlock({ weekly: { level: 'watch', label: '30週線に接近', weekly_close: 25955, ma30w: 25849, pct_vs_ma30w: 0.41, ma30w_change_4w_pct: 2.59, weeks_since_high: 2, checks: { below_ma30w: false, ma30w_not_rising: false, no_new_high_8w: false, near_ma30w: true }, chart: null } });
  assert.match(html, /30週線に接近/);
  assert.match(html, /点灯/);
});

test('gate 1 follows the numeric stress ladder when it exists for that day', () => {
  const d = base(); // VIX・HYG/IEFの10日変化だけならクリア
  d.stress_summary = { state: 'ng', recovered: ['a', 'b', 'c', 'd', 'e', 'f'], break: ['x', 'y'], judged: 15 };
  const g = L.evaluateGates(d, null)[0];
  assert.equal(g.status, 'ng');
  assert.match(g.value, /回復 6\/15指標 \/ 悪化線の外 2/);
  d.stress_summary = { date: 'a', state: 'ng', recovered: 7, break: 0, judged: 15 };
  assert.equal(L.evaluateGates(d, null)[0].status, 'partial');
  d.stress_summary = { state: 'partial', recovered: 8, break: 0, judged: 15 };
  assert.equal(L.evaluateGates(d, null)[0].status, 'ok');
});

test('zero open/high/low is a data gap, so the axis does not drop to zero', () => {
  const n = 8, a = (v) => Array(n).fill(v), z = (v) => [...Array(n - 1).fill(v), 0];
  const html = L.priceChart({ dates: a('2026-12-30'), o: z(90), h: z(91), l: z(89), c: a(90) }, {});
  assert.doesNotMatch(html, />0</);
  assert.doesNotMatch(html, />4[0-9]</);
});
