/* 米国市場の休場日を数えて「データが何営業日遅れているか」を出す。2026-12-28追加。
   以前は平日だけを数えていたため、クリスマスなどの休場明けに誤警報が出ていた。
   臨時休場(国葬など)は入っていない。 */
(function (root) {
'use strict';

const iso = (d) => d.toISOString().slice(0, 10);
const utc = (y, m, d) => new Date(Date.UTC(y, m - 1, d));
const nth = (y, m, wd, n) => utc(y, m, 1 + ((wd - utc(y, m, 1).getUTCDay() + 7) % 7) + (n - 1) * 7);
const lastMon = (y, m) => { const e = utc(y, m + 1, 0); return utc(y, m, e.getUTCDate() - ((e.getUTCDay() + 6) % 7)); };
// 土曜の祝日は前日の金曜、日曜の祝日は翌日の月曜が休場
const observed = (d) => { const w = d.getUTCDay(); return new Date(d.getTime() + (w === 6 ? -1 : w === 0 ? 1 : 0) * 86400000); };

function easter(y) {
  const a = y % 19, b = Math.floor(y / 100), c = y % 100, d = Math.floor(b / 4), e = b % 4;
  const f = Math.floor((b + 8) / 25), g = Math.floor((b - f + 1) / 3), h = (19 * a + b - d - g + 15) % 30;
  const i = Math.floor(c / 4), k = c % 4, l = (32 + 2 * e + 2 * i - h - k) % 7, m = Math.floor((a + 11 * h + 22 * l) / 451);
  const n = h + l - 7 * m + 114;
  return utc(y, Math.floor(n / 31), (n % 31) + 1);
}

const cache = {};
function usHolidays(y) {
  if (cache[y]) return cache[y];
  const s = new Set([
    nth(y, 1, 1, 3), nth(y, 2, 1, 3), new Date(easter(y).getTime() - 2 * 86400000), lastMon(y, 5),
    observed(utc(y, 6, 19)), observed(utc(y, 7, 4)), nth(y, 9, 1, 1), nth(y, 11, 4, 4), observed(utc(y, 12, 25)),
  ].map(iso));
  // 元日が土曜の年は、前年12/31は休場にならない(NYSEの規則)
  if (utc(y, 1, 1).getUTCDay() !== 6) s.add(iso(observed(utc(y, 1, 1))));
  return (cache[y] = s);
}

function countDays(from, to, skip) {
  const d = new Date(from + 'T00:00:00Z'), end = new Date(to + 'T00:00:00Z');
  let n = 0;
  while (d < end) {
    d.setUTCDate(d.getUTCDate() + 1);
    const w = d.getUTCDay();
    if (w !== 0 && w !== 6 && !skip(d)) n++;
  }
  return n;
}
const nyToday = () => new Intl.DateTimeFormat('en-CA', { timeZone: 'America/New_York' }).format(new Date());
const usTradingDaysBehind = (date, today) => countDays(date, today || nyToday(), (d) => usHolidays(d.getUTCFullYear()).has(iso(d)));
const weekdaysBehind = (date, today) => countDays(date, today || nyToday(), () => false);

// 予定の日付(YYYY-MM-DD または YYYY-MM)が過ぎたか
function isPast(date, today) {
  const t = today || nyToday(), s = String(date || '');
  return s !== '' && s < t.slice(0, s.length);
}

const api = { usHolidays, usTradingDaysBehind, weekdaysBehind, isPast };
if (typeof module !== 'undefined' && module.exports) module.exports = api;
else root.MarketDays = api;
})(typeof window !== 'undefined' ? window : globalThis);
