const test = require('node:test');
const assert = require('node:assert/strict');
const W = require('../docs/weekly-watch.js');

const d = (over = {}) => ({
  week: '2026-11-27',
  aaii: [{ date: '2026-11-25', bull: 37.1, neutral: 17.5, bear: 45.4 }],
  factset: { rows: [{ week: '2026-11-20' }] },
  ...over,
});

test('AAII 403 は手入力が直近にあれば想定どおり', () => {
  assert.equal(W.classifyError(d(), 'AAII', 'HTTP 403').ok, true);
});
test('AAII 403 で手入力も止まっていれば本当の失敗', () => {
  assert.equal(W.classifyError(d({ aaii: [{ date: '2026-11-04', bull: 1, bear: 2 }] }), 'AAII', 'HTTP 403').ok, false);
});
test('FactSet は1週だけ号なしなら想定どおり、2週以上なら失敗', () => {
  assert.equal(W.classifyError(d(), 'FactSet:最新号', 'x').ok, true);
  assert.equal(W.classifyError(d({ factset: { rows: [{ week: '2026-11-13' }] } }), 'FactSet:最新号', 'x').ok, false);
});
test('未知のエラーは本当の失敗', () => {
  assert.equal(W.classifyError(d(), 'CFTC', 'timeout').ok, false);
});
global.window = global.window || {};
test('ページに想定どおり2件が出て、本当の失敗欄は出ない', () => {
  const html = W.page({ ...d(), lamps: {}, fetch_errors: { AAII: '403', 'FactSet:最新号': 'x' } });
  assert.match(html, /想定どおりの取得エラー\(2件\)/);
  assert.doesNotMatch(html, /本当の取得失敗/);
});
