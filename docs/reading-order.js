// 今日の読み順 (2026-11-29 追加)
// 旧・慈愛の観察台v4の「マクロ → セクター → ミクロの因果の順番で読む」を、このサイトの実データで再現する帯。
// どのタブを開いていても最上部に出す。数字はすべて既存のデータファイルから読むだけで、AIは使わない。
//   地合い      : data/history/latest.json(総合判定・均等加重のステージ・警戒フラグ)
//   信用・金利  : data/weekly.json(ハイイールドの上乗せ金利・イールドカーブ)＋latest.json(HYG/IEF)
//   セクター    : latest.json(半導体SOXXの1か月・RRGの位置)
//   保有銘柄    : data/per_watch.json(織り込みの地図の段階・織り込み度・今日の動き)
//   懸念台帳    : data/concern_ledger.json＋data/divergence.json(確定寸前の懸念・静かな売り。2026-12-05 追加)
(function (root) {
  const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const sg = (v, u = '') => (v == null || !isFinite(v) ? '-' : `${v > 0 ? '+' : ''}${v}${u}`);

  const TREND = {
    confirmed_uptrend: ['確認された上昇トレンド', 'ok'],
    uptrend_under_pressure: ['圧力下の上昇トレンド', 'warn'],
    correction: ['調整局面', 'err'],
  };
  const QUAD = { '主導': 'ok', '改善': 'ok', '鈍化': 'warn', '遅行': 'err' };
  const LAMP = { on: 'err', watch: 'warn', off: 'ok', unknown: 'muted' };

  function climateRow(l) {
    if (!l) return null;
    const [label, cls] = TREND[l.overall_trend_state] || ['判定不能', 'muted'];
    const flags = (l.warning_flags || []).filter((f) => f.active).length;
    const ew = l.equal_weight || {};
    return { n: '①', name: '地合い', cls, href: '#climate', text: `${label}${ew.stage_label ? ` ／ 均等加重 ${ew.stage_label}` : ''} ／ 警戒フラグ ${flags}件点灯` };
  }

  function creditRow(w, l) {
    const parts = [];
    let cls = 'muted';
    const cr = w && w.lamps && w.lamps.credit;
    if (cr) { cls = LAMP[cr.state] || 'muted'; if (w.hy_oas) parts.push(`ハイイールド ${w.hy_oas.latest}%（5年平均 ${w.hy_oas.avg_5y}%）`); }
    const c = w && w.curve;
    if (c) {
      parts.push(`10年−2年 ${sg(c.latest, 'pt')}（13週前比 ${sg(c.chg_13w, 'pt')}）`);
      if (c.latest < 0 && cls === 'ok') cls = 'warn';
    }
    const hy = l && l.stress_gauges && l.stress_gauges.credit_hyg_ief;
    if (hy) parts.push(`HYG/IEF 10日 ${sg(hy.change_10d_pct, '%')}`);
    if (!parts.length) return null;
    return { n: '②', name: '信用・金利', cls, href: '#weekly', text: parts.join(' ／ ') };
  }

  function sectorRow(l) {
    const s = l && l.themes && l.themes.SOXX;
    if (!s) return null;
    const xlk = l.sectors && l.sectors.XLK;
    return { n: '③', name: 'セクター', cls: QUAD[s.quadrant] || 'muted', href: '#climate',
      text: `半導体(SOXX) 1か月 ${sg(s.one_month_pct, '%')}・${esc(s.quadrant || '-')}${xlk ? ` ／ 情報技術 ${esc(xlk.temperature || '-')}` : ''}` };
  }

  function holdingsRow(p) {
    const hs = ((p && p.holdings) || []).filter((h) => h.map);
    if (!hs.length) return null;
    const own = hs.filter((h) => h.move && h.move.judge === '個別');
    const text = hs.map((h) => {
      const f = h.frame || {};
      const mv = h.move ? `・今日 ${h.move.judge}${h.move.judge === '個別' ? `(${sg(h.move.resid_pct, '%')})` : ''}` : '';
      return `${esc(h.ticker)} ${esc(h.map.phase)}・織り込み${f.priced_pct_mid ?? '-'}%${mv}`;
    }).join(' ／ ');
    return { n: '④', name: '保有銘柄', cls: own.length ? 'warn' : 'muted', href: '#portfolio', text };
  }

  function ledgerRow(lg, dv) {
    const items = (lg && lg.items) || [];
    if (!items.length) return null;
    const v = (dv && dv.items) || {};
    const near = items.filter((it) => (it.concerns || []).some((c) => c.reaction === '確定寸前')).map((it) => it.ticker);
    const quiet = items.filter((it) => v[it.ticker] && v[it.ticker].judge === '静かな売り').map((it) => it.ticker);
    const firm = items.filter((it) => it.status === '候補' && v[it.ticker] && v[it.ticker].judge === '底堅い').map((it) => it.ticker);
    const cls = near.length || quiet.length ? 'err' : 'muted';
    const text = `確定寸前 ${near.length ? esc(near.join('・')) : 'なし'} ／ 静かな売り ${quiet.length ? esc(quiet.join('・')) : 'なし'} ／ 底堅い候補 ${firm.length ? esc(firm.join('・')) : 'なし'}`;
    return { n: '⑤', name: '懸念台帳', cls, href: '#weekly', text };
  }

  function render(rows) {
    const ok = rows.filter(Boolean);
    if (!ok.length) return '';
    return `<div class="card reading-order" aria-label="今日の読み順">
      <div class="card-title" style="margin-bottom:6px">今日の読み順：地合い → 信用・金利 → セクター → 保有銘柄 → 懸念台帳</div>
      ${ok.map((r) => `<a class="ro-row" href="${r.href}"><span class="badge ${r.cls}">${r.n} ${esc(r.name)}</span><span class="ro-text">${r.text}</span></a>`).join('')}
      <div class="sub" style="margin-top:4px">上から順に、外側（相場全体）から内側（自分の銘柄）へ読む。行を押すと該当の画面へ移る。</div>
    </div>`;
  }

  async function getJSON(path) {
    try { const r = await fetch(path, { cache: 'no-cache' }); return r.ok ? await r.json() : null; } catch { return null; }
  }

  async function mount() {
    const el = document.getElementById('reading-order');
    if (!el) return;
    const [l, w, p, lg, dv] = await Promise.all([getJSON('data/history/latest.json'), getJSON('data/weekly.json'), getJSON('data/per_watch.json'), getJSON('data/concern_ledger.json'), getJSON('data/divergence.json')]);
    el.innerHTML = render([climateRow(l), creditRow(w, l), sectorRow(l), holdingsRow(p), ledgerRow(lg, dv)]);
  }

  const api = { climateRow, creditRow, sectorRow, holdingsRow, ledgerRow, render };
  if (typeof module !== 'undefined' && module.exports) module.exports = api;
  else { root.ReadingOrder = api; root.addEventListener('DOMContentLoaded', mount); }
})(typeof window !== 'undefined' ? window : globalThis);
