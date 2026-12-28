const test = require('node:test');
const assert = require('node:assert/strict');
const M = require('../docs/market-days.js');

test('NYSE holidays 2026-2027', () => {
  assert.deepEqual([...M.usHolidays(2026)].sort(), ['2026-01-01', '2026-01-19', '2026-02-16', '2026-04-03', '2026-05-25', '2026-06-19', '2026-07-03', '2026-09-07', '2026-11-26', '2026-12-25']);
  assert.deepEqual([...M.usHolidays(2027)].sort(), ['2027-01-01', '2027-01-18', '2027-02-15', '2027-03-26', '2027-05-31', '2027-06-18', '2027-07-05', '2027-09-06', '2027-11-25', '2027-12-24']);
  assert.ok(!M.usHolidays(2028).has('2027-12-31') && !M.usHolidays(2028).has('2028-01-01'));
});

test('holiday is not counted as a missed update, real gaps still are', () => {
  assert.equal(M.usTradingDaysBehind('2026-12-24', '2026-12-28'), 1);
  assert.equal(M.weekdaysBehind('2026-12-24', '2026-12-28'), 2);
  assert.equal(M.usTradingDaysBehind('2026-12-31', '2027-01-04'), 1);
  assert.equal(M.usTradingDaysBehind('2026-12-24', '2026-12-29'), 2);
});

test('past events: full dates and month-only dates', () => {
  assert.equal(M.isPast('2026-12-09', '2026-12-28'), true);
  assert.equal(M.isPast('2026-12-28', '2026-12-28'), false);
  assert.equal(M.isPast('2027-02', '2027-02-10'), false);
  assert.equal(M.isPast('2027-01', '2027-02-10'), true);
});
