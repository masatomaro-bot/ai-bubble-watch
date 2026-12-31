const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const R = require('../docs/reading-order.js');
const read = (f) => JSON.parse(fs.readFileSync(path.join(__dirname, '../docs/data', f), 'utf8'));

const hyg = (over) => ({ items: { hyg: { value: 76.08, bad_line: 75.95, rec_line: 76.66, dist_to_bad: -0.17, status: 'between', ...over }, hy_oas: { value: 3.51, status: 'recovered' }, us10y: { value: 5.07, status: 'between' } }, summary: { groups: { A: { recovered: 2, total: 5 } } } });

test('信用カードは線までの距離で結論が変わる', () => {
  assert.equal(R.creditCard(hyg()).big, '悪化線のすぐ手前');
  assert.equal(R.creditCard(hyg({ value: 76.5 })).big, '回復の途中');
  assert.equal(R.creditCard(hyg({ value: 76.5, near: true })).big, '悪化線に接近');
  assert.equal(R.creditCard(hyg({ value: 75.5, status: 'break' })).cls, 'err');
  assert.equal(R.creditCard(hyg({ value: 77, status: 'recovered' })).cls, 'ok');
});

test('一番上の一文は地合いと信用の組み合わせで作る', () => {
  assert.equal(R.headline({ cls: 'ok' }, R.creditCard(hyg())), '株は上向きだが、信用は悪化線のすぐ手前。');
  assert.equal(R.headline(null, null), '');
});

test('実データで描け、欠けたデータでも NaN や undefined を出さない', () => {
  const l = read('history/latest.json');
  const html = R.render([R.climateCard(l), R.creditCard(read('stress_ladder.json')), R.sectorCard(l), R.holdingsCard(read('per_watch.json'), read('concern_ledger.json')), R.ledgerCard(read('concern_ledger.json'), read('divergence.json'))], { date: l.date });
  for (const n of ['①', '②', '③', '④', '⑤']) assert.ok(html.includes(n), n);
  assert.doesNotMatch(html, /NaN|undefined/);
  assert.equal(R.render([null, null]), '');
  const first = read('history/2026-09-14.json');
  assert.doesNotMatch(R.render([R.climateCard(first), R.sectorCard(first)], {}), /NaN|undefined/);
});
