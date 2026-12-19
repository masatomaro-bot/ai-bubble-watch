const test = require('node:test');
const assert = require('node:assert/strict');
const V = require('../docs/opportunity-v3.js');

const data = {
  date: '2026-12-18', generated_at: '2026-12-19T08:00:00Z',
  regime: { key: 'broken_falling', label: '信用崩れ×金利低下', since: '2026-12-03', credit: { ratio: 0.81, gap_pct: -2.1, broken: true }, rate: { tnx: 4.9, sma50: 5.06, gap_pt: -0.16, falling: true } },
  rows: [
    { ticker: 'LLY', label_name: '医薬', group: 'moat', sma200_gap_pct: 5, below_sma200: false, rs: { spy63: 18.9, peer63: 18.6, combo_label: '両方保持' },
      label_per: { position: 2.1, state: '下位20%圏内', mult: 33.8, floor: 35.1, rel: 0.96, decomposition: { kind: '倍率低下なし' } },
      history: { excess_12m: -9.8, phases: 7, few: false }, reading: { tone: 'warn', text: '避難先（不安が晴れると負けやすい）' } },
    { ticker: 'NVDA', label_name: '半導体', group: 'rate', sma200_gap_pct: -30, below_sma200: true, rs: { spy63: -31.9, peer63: -24.8, combo_label: '両方崩れ' },
      label_per: null, history: { excess_12m: 10.3, phases: 16, few: false }, reading: { tone: 'warn', text: '過去の範囲外' } },
  ],
  errors: ['SEC_USER_AGENT が未設定'],
};

test('v3 renders regime, rows in group order, and escapes text', () => {
  const el = { innerHTML: '' };
  V.render(el, data, { NVDA: { judgment: '生きている<b>', date: '2026-12-20' } });
  assert.match(el.innerHTML, /信用崩れ×金利低下/);
  assert.ok(el.innerHTML.indexOf('NVDA') < el.innerHTML.indexOf('LLY'), '金利で動くグループが先');
  assert.match(el.innerHTML, /避難先/);
  assert.match(el.innerHTML, /生きている&lt;b&gt;/);
  assert.match(el.innerHTML, /計算できず/);
  assert.match(el.innerHTML, /SEC_USER_AGENT/);
});

test('v3 shows a waiting message without data', () => {
  const el = { innerHTML: '' };
  V.render(el, null, null);
  assert.match(el.innerHTML, /次回の日次更新/);
});
