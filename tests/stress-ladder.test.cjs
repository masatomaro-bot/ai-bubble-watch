const test = require('node:test');
const assert = require('node:assert');
global.JiaiLadder = require('../docs/jiai-ladder.js');
const SL = require('../docs/stress-ladder.js');

const series = (n, f) => Array.from({ length: n }, (_, i) => f(i));
const item = (over) => ({
  key: 'hyg', group: 'A', label: 'HYG', dir: 'up_good', unit: 'price', source: 'Yahoo Finance HYG',
  as_of: '2026-12-11', value: 79.1, bad_line: 78.5, rec_line: 80.2, dist_to_bad: -0.76, dist_to_rec: 1.39,
  change_10d: -0.8, pct_rank_5y: 40, status: 'between', days_in_state: 3,
  chart: { dates: series(10, (i) => `2026-12-${String(i + 1).padStart(2, '0')}`), values: series(10, (i) => 79 + i * 0.1), sma50: series(10, () => 80), sma200: series(10, () => 79), bad: series(10, () => 78.5) },
  check: { events: 12, avg_fwd: -1.2, neg_share: 60, base_avg_fwd: 1.0, base_neg_share: 38, last_events: ['2026-11-05'], fwd_days: 20, years: 5 },
  ...over,
});

test('セルにチャート・線までの差・検証・説明が出る', () => {
  const html = SL.cell(item());
  assert.match(html, /<svg/);
  assert.match(html, /悪化線 78\.50\(今との差 -0\.76%\)/);
  assert.match(html, /この線は「もう一段」の線として効いてきた/);
  assert.match(html, /なぜ見るか/);
});

test('データなしは数値行を出さない', () => {
  const html = SL.cell(item({ status: 'na', chart: null, error: '取得失敗' }));
  assert.doesNotMatch(html, /今との差/);
  assert.match(html, /取得失敗/);
});

test('検証の回数が少ないと参考程度と書く', () => {
  assert.match(SL.checkLine({ events: 3, avg_fwd: -2, neg_share: 67, base_avg_fwd: 1, base_neg_share: 40, fwd_days: 20, years: 5 }), /参考程度/);
});

test('全体の描画と未取得時', () => {
  const d = { groups: { A: '信用' }, order: ['hyg'], items: { hyg: item() }, summary: { state: 'ng', recovered: [], break: [], between: ['hyg'], judged: 1, groups: { A: { recovered: 0, break: 0, total: 1 } } }, reads: ['テスト'], rules: {} };
  assert.match(SL.render(d), /0 \/ 1 指標が回復/);
  assert.match(SL.render(null), /次回の日次更新/);
});

test('すべての指標に説明がある', () => {
  for (const k of ['ccc_oas','hy_oas','hyg_ief','hyg','ig_oas','vix_term','vix','move','usdjpy','dxy','liquidation','us10y','real10y','us2y','bizd','alt_managers']) {
    assert.ok(SL.GUIDE[k] && SL.GUIDE[k].what && SL.GUIDE[k].why && SL.GUIDE[k].read, k);
  }
});
