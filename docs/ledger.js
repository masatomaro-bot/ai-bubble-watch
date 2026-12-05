/* 懸念台帳と逆行日カウント (2026-12-05 追加)。週間ウォッチのタブの最上部に出す。
   データ:
     data/concern_ledger.json … 銘柄ごとの懸念・言い訳・言い訳が消える事実（Claudeが週末に更新）
     data/divergence.json     … 逆行日カウント（technical-practice/divergence_watch.py が毎営業日更新）
   ねらい: ニュースを毎日読めなくても、①市場がまだ無視できている懸念の「言い訳」が消えたか、
           ②指数が上がる日に下がる「逆行日」が重なっていないか、の2つで先回りする。
   仕様と判定のたたき台は docs/LEDGER.md。 */
(function (root) {
'use strict';

const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const sg = (v, u = '') => (v == null || !isFinite(v) ? '-' : `${v > 0 ? '+' : ''}${v}${u}`);
const md = (d) => String(d || '').slice(5).replace('-', '/');

const JUDGE = { '静かな売り': 'err', '注意': 'warn', '底堅い': 'ok', '平常': 'muted', '不明': 'muted' };
const REACT = { '確定寸前': 'err', '反応し始め': 'warn', '反応済み': 'muted', '無反応': 'ok' };

// 直近の日ごとの印を小さな升目で並べる（赤＝逆行、緑＝底堅い）
function strip(days) {
  if (!days || !days.length) return '';
  const cells = days.slice(-10).map((d) => {
    const bg = d.flag === '逆行' ? 'var(--err)' : d.flag === '底堅い' ? 'var(--ok)' : 'var(--off)';
    const tip = `${md(d.date)} 銘柄 ${sg(d.ret_pct, '%')} ／ 指数 ${sg(d.bench_ret_pct, '%')}${d.flag ? `（${d.flag}）` : ''}`;
    return `<span title="${esc(tip)}" style="display:inline-block;width:14px;height:14px;border-radius:3px;margin-right:2px;background:${bg}"></span>`;
  }).join('');
  return `<span aria-label="直近10営業日の逆行・底堅い">${cells}</span>`;
}

function divLine(v) {
  if (!v) return '<span class="sub">逆行日：未計算</span>';
  return `<span class="badge ${JUDGE[v.judge] || 'muted'}">${esc(v.judge)}</span>
    <span class="sub" style="margin-left:6px">対${esc(v.bench)}：逆行 ${v.inverse_days}日 ／ 底堅い ${v.firm_days}日 ／ 10日相対 ${sg(v.rel10_pct, '%')}</span>
    <span style="margin-left:8px">${strip(v.days)}</span>`;
}

function concernRow(c) {
  return `<tr>
    <td style="vertical-align:top"><b>${esc(c.title)}</b>${c.view ? `<div class="sub">見立て：${esc(c.view)}</div>` : ''}</td>
    <td style="vertical-align:top">${esc(c.excuse)}</td>
    <td style="vertical-align:top">${esc(c.kill_fact)}${c.next_date ? `<div class="sub">次の日付：${esc(c.next_date)}</div>` : ''}</td>
    <td style="vertical-align:top"><span class="badge ${REACT[c.reaction] || 'muted'}">${esc(c.reaction)}</span>${c.reaction_note ? `<div class="sub" style="margin-top:4px">${esc(c.reaction_note)}</div>` : ''}</td>
  </tr>`;
}

function itemCard(it, v) {
  const worst = (it.concerns || []).some((c) => c.reaction === '確定寸前');
  return `<div class="card" style="margin-bottom:var(--s3)">
    <div style="display:flex;flex-wrap:wrap;gap:8px;align-items:center">
      <div class="card-title" style="margin:0">${esc(it.ticker)}</div>
      <span class="badge ${it.status === '保有' ? 'warn' : 'muted'}">${esc(it.status)}・${esc(it.role)}</span>
      ${worst ? '<span class="badge err">確定寸前の懸念あり</span>' : ''}
    </div>
    <div class="sub" style="margin-top:4px">${esc(it.business)}</div>
    <div style="margin-top:8px">${divLine(v)}</div>
    ${it.rule_note ? `<div class="macro-read" style="margin-top:6px">${esc(it.rule_note)}</div>` : ''}
    ${it.ackman ? `<div class="sub" style="margin-top:4px">アックマン：${esc(it.ackman)}</div>` : ''}
    ${it.action_zone ? `<div class="sub">行動価格帯：${esc(it.action_zone)}</div>` : ''}
    <div style="overflow-x:auto;margin-top:8px"><table>
      <thead><tr><th style="min-width:140px">懸念</th><th style="min-width:180px">今の言い訳（市場がまだ無視できている理由）</th><th style="min-width:180px">言い訳が消える事実</th><th style="min-width:120px">価格の反応</th></tr></thead>
      <tbody>${(it.concerns || []).map(concernRow).join('')}</tbody>
    </table></div>
  </div>`;
}

function summaryRow(items, div) {
  const v = (div && div.items) || {};
  const quiet = items.filter((it) => v[it.ticker] && v[it.ticker].judge === '静かな売り').map((it) => it.ticker);
  const near = items.filter((it) => (it.concerns || []).some((c) => c.reaction === '確定寸前')).map((it) => it.ticker);
  const firm = items.filter((it) => it.status === '候補' && v[it.ticker] && v[it.ticker].judge === '底堅い').map((it) => it.ticker);
  return { quiet, near, firm };
}

function page(ledger, div) {
  if (!ledger) return '<div class="error">懸念台帳(data/concern_ledger.json)がありません。</div>';
  const items = ledger.items || [];
  const v = (div && div.items) || {};
  const s = summaryRow(items, div);
  const head = `<div class="card">
    <div class="card-title">懸念台帳と逆行日（週末にここから読む）</div>
    <div class="sub">株価が急に悪材料に反応し始めるのは、市場がそれまで使っていた「言い訳」が消えたとき。逆行日＝指数が上がった日にその銘柄が下がった日。ニュースを読まなくても「誰かが静かに売っている」ことが分かる。</div>
    <div style="margin-top:8px;display:flex;flex-wrap:wrap;gap:8px">
      <span class="badge ${s.near.length ? 'err' : 'ok'}">確定寸前の懸念：${s.near.length ? esc(s.near.join('・')) : 'なし'}</span>
      <span class="badge ${s.quiet.length ? 'err' : 'ok'}">静かな売り：${s.quiet.length ? esc(s.quiet.join('・')) : 'なし'}</span>
      <span class="badge ${s.firm.length ? 'ok' : 'muted'}">底堅い候補：${s.firm.length ? esc(s.firm.join('・')) : 'なし'}</span>
    </div>
    <div class="sub" style="margin-top:6px">台帳の更新：${esc(ledger.asof || '-')} ／ 逆行日の計算：${esc((div && div.asof) || '-')}まで</div>
    <details class="guide"><summary>判定のしかた（たたき台）</summary><div class="guide-body">
      <div><b>静かな売り</b>：直近10営業日で逆行日が3日以上、かつ指数に対して−3%以上負けている。</div>
      <div><b>注意</b>：逆行日が3日以上で指数に負けている、または指数に−3%以上負けている。</div>
      <div><b>底堅い</b>：指数が下がった日に上がった日が3日以上、かつ指数に勝っている。候補銘柄なら買いの確認（2回目）に使う。</div>
      <div style="margin-top:6px">低ベータの銘柄（MAなど）は指数と逆に動く日が多いので、逆行日の数だけでは判定しない。数字はたたき台で、結果を見て直す。</div>
      <div style="margin-top:6px"><b>価格の反応</b>：無反応 → 反応し始め → 確定寸前 の順に危険。反応済み＝一度大きく下げて価格に入った。</div>
    </div></details>
  </div>`;
  const order = items.slice().sort((a, b) => (a.status === b.status ? 0 : a.status === '保有' ? -1 : 1));
  return head + order.map((it) => itemCard(it, v[it.ticker])).join('');
}

async function getJSON(path) {
  try { const r = await fetch(path, { cache: 'no-cache' }); return r.ok ? await r.json() : null; } catch { return null; }
}

async function mount() {
  const el = document.getElementById('ledger');
  if (!el) return;
  const [l, d] = await Promise.all([getJSON('data/concern_ledger.json'), getJSON('data/divergence.json')]);
  el.innerHTML = page(l, d);
}

const api = { page, itemCard, divLine, summaryRow, strip };
if (typeof module !== 'undefined' && module.exports) module.exports = api;
else { root.ConcernLedger = api; root.addEventListener('DOMContentLoaded', mount); }
})(typeof window !== 'undefined' ? window : globalThis);
