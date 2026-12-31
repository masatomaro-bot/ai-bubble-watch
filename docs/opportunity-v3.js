/* 機会ウォッチ v3（2026-12-20）。2026-12-19〜20のAntigravity検証で根拠が出た「買いの合図の4段のふるい」を毎日表示する。
   1 局面（信用×金利） → 2 グループ（金利で動く／動かない） → 3 安さとRS → 4 物語（マサトの判定）
   入力：data/opportunity_v3.json（日次処理 technical-practice/opportunity_v3.py が作る）と
         data/story_judgment.json（マサトの物語の判定。Claudeがチャットで頼まれて書き換える）。外部送信なし。
   売買の指示は出さない。「過去にこの欄で合図が出たときの傾向」を並べるだけ。 */
(function (root) {
'use strict';

const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const num = (v, d = 1) => (v === null || v === undefined || Number.isNaN(v) ? '-' : Number(v).toFixed(d));
const signed = (v, d = 1) => (v === null || v === undefined || Number.isNaN(v) ? '-' : `${v > 0 ? '+' : ''}${Number(v).toFixed(d)}`);
const col = (v) => (v === null || v === undefined ? 'var(--muted)' : v > 0 ? 'var(--ok)' : v < 0 ? 'var(--err)' : 'var(--muted)');
const tv = (t) => `https://www.tradingview.com/chart/?symbol=${encodeURIComponent(t)}`;
const TONE = { good: 'ok', ok: 'ok', warn: 'warn', bad: 'err', muted: 'muted' };
const GROUP = { rate: '金利で動く', moat: '金利で動かない' };

const REGIME_TEXT = {
  healthy: '市場は落ち着いている。金利で動かない堀の会社は、市場とも同業とも比べて弱い（RS両方崩れ）なら罠になりやすい。',
  broken_falling: '市場は不安だが、金利が下がり始めている（過去に一番成績の良かった局面）。金利で動く成長株が戻りやすい。金利で動かない会社でRSが強いものは避難先として買われている可能性がある。',
  broken_rising: '市場が不安なうえに金利が上がっている。成長株には逆風で、過去の成績は弱い。',
};

const RULES = [
  ['金利で動く', '信用崩れ×金利低下', 'RS保持', '一番強い欄'],
  ['金利で動く', '信用崩れ×金利低下', 'RS両方崩れ', 'SPYに勝ちやすいが幅は小さい。対SPYが−20より弱いと過去の範囲外'],
  ['金利で動く', '信用健全', 'RS保持', '強い'],
  ['金利で動く', '信用崩れ×金利上昇', '問わず', '弱い（金利上昇は成長株の逆風）'],
  ['金利で動かない', '信用健全', 'RS両方崩れ', '罠（物語が疑われている）'],
  ['金利で動かない', '信用健全', 'RS保持・片方崩れ', '戻りやすい'],
  ['金利で動かない', '信用崩れ×金利低下', 'RS両方保持', '避難先（不安が晴れると負けやすい）'],
  ['金利で動かない', '信用崩れ×金利低下', 'RS両方崩れ', '戻りやすい'],
];

function regimeCard(d) {
  const r = d.regime || {};
  const c = r.credit || {}, t = r.rate || {};
  return `<div class="card">
    <div class="card-title">1. 今の局面（信用×金利）</div>
    <div class="hero-state">${esc(r.label || '不明')}</div>
    <div style="margin-bottom:8px">${esc(REGIME_TEXT[r.key] || '')}</div>
    <div class="pill-row" style="margin-bottom:6px">
      <span class="badge ${c.broken ? 'err' : 'ok'}">信用 ${c.broken ? '崩れ' : '健全'}：HYG÷IEF ${num(c.ratio, 4)}（200日線から ${signed(c.gap_pct, 2)}%）</span>
      <span class="badge ${t.falling ? 'ok' : 'warn'}">金利 ${t.falling ? '低下' : '上昇'}：10年債 ${num(t.tnx, 2)}%（50日線 ${num(t.sma50, 2)}%、差 ${signed(t.gap_pt, 2)}）</span>
    </div>
    ${(t.gap_pt !== undefined && Math.abs(t.gap_pt) < 0.05) || (c.gap_pct !== undefined && Math.abs(c.gap_pct) < 0.5) ? `<div class="sub" style="margin-bottom:6px;color:var(--warn)">${Math.abs(t.gap_pt) < 0.05 ? '金利が50日線のすぐそば（差0.05ポイント未満）。局面が「信用崩れ×金利上昇」に変わりやすい。' : ''}${Math.abs(c.gap_pct) < 0.5 ? '信用が200日線のすぐそば（差0.5%未満）。局面が「信用健全」に変わりやすい。' : ''}</div>` : ''}
    <div class="sub" style="margin-bottom:6px">ここの「信用崩れ」は、検証した買い条件の区分（HYG÷IEFが200日線の下）。今日の信用が悪くなったかどうかは、地合いウォッチの「1段目の中身」で読む。</div>
    <div class="sub">この局面になった日 ${esc(r.since || '-')} ／ データ日 ${esc(d.date || '-')}（米国市場の終値）／ 作成 ${esc(d.generated_at || '-')}</div>
  </div>`;
}

function labelCell(lp) {
  if (!lp) return '<td class="num" style="color:var(--muted)">計算できず</td><td style="color:var(--muted)">-</td>';
  const st = lp.state === '下位20%圏内' ? 'ok' : lp.state === '50%未満で継続中' ? 'warn' : 'muted';
  const dec = lp.decomposition || {};
  const decText = dec.kind === '価格主導' || dec.kind === '利益主導' || dec.kind === '混合'
    ? `${dec.kind}（株価${num(dec.price_share, 0)}%・利益${num(dec.profit_share, 0)}%）` : (dec.kind || '-');
  const decCls = dec.kind === '利益主導' ? 'warn' : dec.kind === '価格主導' ? 'ok' : 'muted';
  return `<td class="num" title="自分${esc(num(lp.mult))}倍 ÷ 同業${esc(num(lp.floor))}倍 = ${esc(num(lp.rel, 2))}（${esc(lp.basis || '')}、最終提出 ${esc(lp.last_filed || '-')}）">${esc(num(lp.position, 0))}% <span class="badge ${st}">${esc(lp.state)}</span>${lp.single_peer ? ' <span class="sub">同業1社</span>' : ''}</td>
    <td><span class="badge ${decCls}">${esc(decText)}</span></td>`;
}

function storyCell(story, t) {
  const s = (story && story[t]) || null;
  if (!s || !s.judgment || s.judgment === '未判定') return '<td style="color:var(--muted)">未判定</td>';
  return `<td title="${esc(s.note || '')}">${esc(s.judgment)}${s.date ? ` <span class="sub">${esc(s.date)}</span>` : ''}</td>`;
}

function rowHtml(r, story) {
  const rs = r.rs || {};
  const h = r.history;
  const hist = h && h.excess_12m !== null && h.excess_12m !== undefined
    ? `<span style="color:${col(h.excess_12m)}">${signed(h.excess_12m)}%</span> <span class="sub">（${esc(h.phases)}局面${h.few ? '・回数少' : ''}）</span>` : '<span class="sub">記録なし</span>';
  const lp = r.label_per;
  const flagged = (lp && lp.state === '下位20%圏内') || r.below_sma200;
  return `<tr${flagged ? ' style="background:var(--off)"' : ''}>
    <td><a href="${tv(r.ticker)}" target="_blank" rel="noopener">${esc(r.ticker)}</a><div class="sub">${esc(r.label_name)}</div></td>
    <td>${esc(GROUP[r.group] || '')}</td>
    <td class="num" style="color:${col(r.sma200_gap_pct)}">${signed(r.sma200_gap_pct)}%</td>
    <td class="num"><span style="color:${col(rs.spy63)}">${signed(rs.spy63)}</span> / <span style="color:${col(rs.peer63)}">${signed(rs.peer63)}</span></td>
    <td>${esc(rs.combo_label || '-')}</td>
    ${labelCell(lp)}
    <td><span class="badge ${TONE[(r.reading || {}).tone] || 'muted'}">${esc((r.reading || {}).text || '-')}</span></td>
    <td class="num">${hist}</td>
    ${storyCell(story, r.ticker)}
  </tr>`;
}

function sortRows(rows) {
  const g = { rate: 0, moat: 1 };
  return rows.slice().sort((a, b) => (g[a.group] - g[b.group])
    || ((a.label_per?.position ?? 999) - (b.label_per?.position ?? 999)));
}

function tableCard(d, story) {
  const rows = sortRows(d.rows || []);
  return `<div class="card">
    <div class="card-title">2〜4. 銘柄ごとの判定（グループ → 安さとRS → 物語）</div>
    <div class="ol-table-wrap"><table class="ol-table">
      <thead><tr><th>銘柄</th><th>グループ</th><th class="num">200日線から</th><th class="num">RS 対SPY / 対同業（63日・pt）</th><th>RSの組み合わせ</th><th class="num">レッテルPERの位置（直近5年）</th><th>安さの理由（6か月）</th><th>過去の読み</th><th class="num">過去12か月の対SPY差</th><th>物語の判定（マサト）</th></tr></thead>
      <tbody>${rows.map((r) => rowHtml(r, story)).join('')}</tbody>
    </table></div>
    <div class="sub" style="margin-top:8px"><b>レッテルPERの位置</b>＝同業と比べた倍率が、過去5年のどこか（0%＝同業に比べて最も安い）。ポートフォリオウォッチの「位置」は自分の過去のPERとの比較なので、同じ銘柄でも値が違う。</div>
    <div class="sub" style="margin-top:8px">色の付いた行＝200日線の下、またはレッテルPERが下位20%（合図A）。「過去の読み」と「過去12か月の対SPY差」は、過去にこの欄で200日線割れ・合図Aが出た日に買った場合の傾向で、今日の売買の指示ではない。安さの理由が「利益主導」（利益が伸びたのに株価がついてこない）のときは、過去に戻りが鈍かった。${esc(d.deep_rs_note || '')}</div>
  </div>`;
}

function rulesCard(d) {
  const errs = (d.errors || []).map((e) => `<li>${esc(e)}</li>`).join('');
  return `<div class="card">
    <div class="card-title">判定表（2026-12-20の検証から）</div>
    <div class="ol-table-wrap"><table class="ol-table"><thead><tr><th>グループ</th><th>局面</th><th>RS</th><th>過去の読み</th></tr></thead>
      <tbody>${RULES.map((r) => `<tr>${r.map((c) => `<td>${esc(c)}</td>`).join('')}</tr>`).join('')}</tbody></table></div>
    <div class="sub" style="margin-top:8px">物語（堀が崩れたか）は過去の決算の数字では測れなかったので、ここではマサトが判定する。どの欄も4〜16局面しかなく、勝ち残った大型株だけで検証した偏りがある。出典：${esc(d.history_source || '')}</div>
    ${errs ? `<div class="sub" style="margin-top:8px">データの注意：<ul>${errs}</ul></div>` : ''}
  </div>`;
}

function render(target, d, story) {
  if (!target) return;
  if (!d) { target.innerHTML = '<div class="card"><div class="loading">機会ウォッチのデータはまだありません。次回の日次更新で作られます。</div></div>'; return; }
  target.innerHTML = regimeCard(d) + tableCard(d, story) + rulesCard(d);
}

const api = { render, sortRows, rowHtml, regimeCard, RULES };
if (typeof module !== 'undefined' && module.exports) { module.exports = api; return; }
root.OpportunityV3 = api;

if (typeof document === 'undefined') return;
const load = (u) => fetch(u, { cache: 'no-store' }).then((r) => (r.ok ? r.json() : null)).catch(() => null);
function draw() {
  Promise.all([load('data/opportunity_v3.json'), load('data/story_judgment.json')])
    .then(([d, s]) => render(document.getElementById('op-lanes'), d, s && s.tickers));
}
if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', draw); else draw();
})(typeof window !== 'undefined' ? window : globalThis);
