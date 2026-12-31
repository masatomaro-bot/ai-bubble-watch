// 今日の読み順 (2026-11-29 追加)
// 旧・慈愛の観察台v4の「マクロ → セクター → ミクロの因果の順番で読む」を、このサイトの実データで再現する帯。
// どのタブを開いていても最上部に出す。数字はすべて既存のデータファイルから読むだけで、AIは使わない。
//   地合い      : data/history/latest.json(総合判定・均等加重のステージ・警戒フラグ)
//   信用・金利  : data/stress_ladder.json(HYGの悪化線/回復線・上乗せ金利・10年債・換金売り)
//   セクター    : latest.json(半導体SOXXの1か月・RRGの位置)
//   保有銘柄    : data/per_watch.json(織り込みの地図の段階・織り込み度・今日の動き)
//   懸念台帳    : data/concern_ledger.json＋data/divergence.json(確定寸前の懸念・静かな売り。2026-12-05 追加)
(function (root) {
  const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));

  const TREND = {
    confirmed_uptrend: ['確認された上昇トレンド', 'ok'],
    uptrend_under_pressure: ['圧力下の上昇トレンド', 'warn'],
    correction: ['調整局面', 'err'],
  };
  const QUAD = { '主導': 'ok', '改善': 'ok', '鈍化': 'warn', '遅行': 'err' };

  // ---- 一目で読むカード (2026-12-31) ----
  // 1枚＝「大きい結論 → 数字1つ → 線までの距離の図 → 文章」。文章はデータから決まった規則で組み立てる(AIは使わない)。
  // 信用の判定は stress_ladder.json の1か所に揃える。
  const CLS_RANK = { ok: 0, muted: 0, warn: 1, err: 2 };
  const num = (v, d = 2) => (v == null || !isFinite(v) ? '-' : Number(v).toLocaleString('en-US', { minimumFractionDigits: d, maximumFractionDigits: d }));
  const pct = (v, d = 1) => (v == null || !isFinite(v) ? '-' : `${v > 0 ? '+' : ''}${(Math.round(v * 10 ** d) / 10 ** d).toFixed(d)}%`);
  const gapOf = (a, b) => (a && b ? (a / b - 1) * 100 : null);
  const clamp = (x) => Math.max(0, Math.min(1, x));

  // 横棒の図。zones=[{to:0〜1, cls}]、marks=[{at, label}]、now=0〜1
  function gauge({ zones, marks, now, nowLabel }) {
    let from = 0;
    const z = zones.map((q) => { const h = `<span class="rg-zone ${q.cls}" style="left:${from * 100}%;width:${(q.to - from) * 100}%"></span>`; from = q.to; return h; }).join('');
    const m = marks.map((q) => `<span class="rg-tick" style="left:${q.at * 100}%"></span><span class="rg-mark" style="left:${q.at * 100}%">${q.label}</span>`).join('');
    const side = now > 0.8 ? ' right' : now < 0.2 ? ' left' : '';
    return `<div class="rg"><div class="rg-now${side}" style="left:${now * 100}%">${nowLabel}</div><div class="rg-bar">${z}<span class="rg-dot" style="left:${now * 100}%"></span></div><div class="rg-marks">${m}</div></div>`;
  }

  function climateCard(l) {
    if (!l || !l.sp500) return null;
    const [label, base] = TREND[l.overall_trend_state] || ['判定不能', 'muted'];
    const s = l.sp500, q = l.nasdaq || {}, b = l.breadth_extended || {}, t = l.broad_universe_technicals || {};
    const g200 = gapOf(s.price, s.sma200), g50 = gapOf(s.price, s.sma50);
    const below = [s, q].every((i) => i.price < i.sma50 && i.price < i.sma200);
    const weakInside = b.new_52w_lows > b.new_52w_highs && t.pct_above_50dma < 50;
    const big = base === 'err' ? '調整の中' : below ? '名前は上昇、中身は弱い' : base === 'warn' ? '持ち直しの途中' : weakInside ? '指数だけ強い' : '上向き';
    const st = (i) => ({ confirmed_uptrend: '上昇を確認', correction: '調整中', uptrend_under_pressure: '圧力下' }[(i.trend_state || {}).state] || '不明');
    const text = `判定は「${label}」。NASDAQは${st(q)}、S&P500は${st(s)}です。`
      + (below ? 'ただし指数は2つとも50日線と200日線の下にいます。' : '')
      + `50日線より上にいる銘柄は${t.pct_above_50dma ?? '-'}%、1年の安値をつけた銘柄は${b.new_52w_lows ?? '-'}で、高値の${b.new_52w_highs ?? '-'}より${b.new_52w_lows > b.new_52w_highs ? '多い' : '少ない'}状態です。`;
    return { n: '①', name: '地合い', cls: below && base === 'ok' ? 'warn' : base, href: '#climate', big, key: 'S&P500と200日線の差', val: pct(g200),
      fig: gauge({ zones: [{ to: 0.5, cls: 'err' }, { to: 1, cls: 'ok' }], marks: [{ at: 0, label: '−10%' }, { at: 0.5, label: '200日線' }, { at: 1, label: '+10%' }], now: clamp((g200 + 10) / 20), nowLabel: '今' }),
      text, watch: g50 < 0 ? `S&P500が50日線 ${num(s.sma50, 0)} を取り戻すか（あと${pct(-g50)}）` : `S&P500が50日線 ${num(s.sma50, 0)} を守るか` };
  }

  function creditCard(st) {
    const it = st && st.items; const h = it && it.hyg;
    if (!h || h.bad_line == null || h.rec_line == null) return null;
    const w = h.rec_line - h.bad_line; // 悪化線〜回復線の幅
    const p = w > 0 ? (h.value - h.bad_line) / w : null;
    const state = h.status === 'break' ? 'err' : h.status === 'recovered' ? 'ok' : 'warn';
    const close = h.status === 'between' && p != null && p < 0.25;
    const big = state === 'err' ? '悪化線を割った' : state === 'ok' ? '落ち着いた' : close ? '悪化線のすぐ手前' : h.near ? '悪化線に接近' : '回復の途中';
    const oas = it.hy_oas, y = it.us10y, liq = it.liquidation;
    const a = (st.summary && st.summary.groups && st.summary.groups.A) || {};
    let text = `信用の${a.total ?? '-'}指標のうち回復は${a.recovered ?? '-'}つ。ハイイールド債ETF（HYG）は${num(h.value)}ドル。${h.status === 'break' ? `悪化線${num(h.bad_line)}ドルを割っています。` : `悪化線${num(h.bad_line)}ドルまで${Math.abs(h.dist_to_bad).toFixed(2)}%です。`}`;
    if (oas && y) {
      if (state !== 'ok' && oas.status === 'recovered' && y.status !== 'recovered') text += `社債の上乗せ金利は${num(oas.value)}%で回復側、10年債利回りは${num(y.value)}%で50日線より上。信用の悪化より、金利の高さが重しと読めます。`;
      else if (state !== 'ok' && oas.status !== 'recovered') text += `社債の上乗せ金利も${num(oas.value)}%で回復していません。信用そのものが弱っています。`;
      else text += `社債の上乗せ金利は${num(oas.value)}%、10年債利回りは${num(y.value)}%です。`;
    }
    if (liq && liq.status === 'break') text += '株・金・ビットコインはそろって50日線の下で、売れる物から売る動きが残っています。';
    const lo = h.bad_line - w * 0.6, span = w * 2.2;
    const at = (v) => clamp((v - lo) / span);
    return { n: '②', name: '信用・金利', cls: state, href: '#climate', big, key: 'HYG', val: `$${num(h.value)}`,
      fig: gauge({ zones: [{ to: at(h.bad_line), cls: 'err' }, { to: at(h.rec_line), cls: 'warn' }, { to: 1, cls: 'ok' }], marks: [{ at: at(h.bad_line), label: `悪化線 ${num(h.bad_line)}` }, { at: at(h.rec_line), label: `回復線 ${num(h.rec_line)}` }], now: at(h.value), nowLabel: '今' }),
      text, watch: h.status === 'break' ? `HYGが悪化線 ${num(h.bad_line)}ドルを取り戻すか` : `HYGが ${num(h.bad_line)}ドルを割るか（あと${Math.abs(h.dist_to_bad).toFixed(2)}%）` };
  }

  const QUAD_ORDER = ['遅行', '改善', '主導', '鈍化'];
  const QUAD_BIG = { 遅行: '半導体は置いていかれている', 改善: '半導体は戻り始め', 主導: '半導体が引っ張っている', 鈍化: '半導体は息切れ' };
  function sectorCard(l) {
    const s = l && l.themes && l.themes.SOXX;
    if (!s) return null;
    const th = Object.entries(l.themes).filter(([, v]) => v.one_month_pct != null).sort((a, b) => b[1].one_month_pct - a[1].one_month_pct);
    const top = th[0], low = th[th.length - 1];
    const cls = QUAD[s.quadrant] === 'ok' && s.one_month_pct < 0 ? 'warn' : QUAD[s.quadrant] || 'muted';
    const steps = `<div class="rq">${QUAD_ORDER.map((q) => `<span class="${q === s.quadrant ? `on ${cls}` : ''}">${q}</span>`).join('<i>→</i>')}</div>`;
    const text = `半導体（SOXX）は1か月で${pct(s.one_month_pct)}、1週間で${pct(s.one_week_pct)}。`
      + (s.quadrant === '改善' ? '市場に負けてはいますが、負け方は小さくなっています。' : s.quadrant === '主導' ? '市場より強く、勢いも増しています。' : s.quadrant === '鈍化' ? 'まだ市場より強いものの、勢いは落ちています。' : '市場に負け、勢いも落ちています。')
      + (!top ? '' : `${th.length}テーマで1か月の一番上は${esc(top[1].name_jp)}（${pct(top[1].one_month_pct)}）、一番下は${esc(low[1].name_jp)}（${pct(low[1].one_month_pct)}）です。`);
    return { n: '③', name: 'セクター', cls, href: '#climate', big: QUAD_BIG[s.quadrant] || '判定できず', key: 'SOXX 1か月', val: pct(s.one_month_pct), fig: steps, text, watch: null };
  }

  function spark(rows, cls) {
    const W = 220, H = 58, c = rows.map((r) => r[4]), m = rows.map((r) => r[6]);
    const all = c.concat(m).filter((v) => v != null), lo = Math.min(...all), hi = Math.max(...all);
    const xy = (v, i) => `${(i / (rows.length - 1) * (W - 6) + 1).toFixed(1)},${(H - 4 - (v - lo) / (hi - lo || 1) * (H - 8)).toFixed(1)}`;
    const line = (a) => a.map((v, i) => (v == null ? null : xy(v, i))).filter(Boolean).join(' ');
    const [ex, ey] = xy(c[c.length - 1], c.length - 1).split(',');
    return `<svg class="rh-svg" viewBox="0 0 ${W} ${H}" role="img" aria-label="週足の終値と40週線"><polyline points="${line(m)}" fill="none" stroke="var(--faint)" stroke-width="1.5" stroke-dasharray="4 3"/><polyline points="${line(c)}" fill="none" stroke="var(--${cls})" stroke-width="2.2" stroke-linejoin="round"/><circle cx="${ex}" cy="${ey}" r="3.2" fill="var(--${cls})"/></svg>`;
  }

  function holdingsCard(p, lg) {
    const hs = ((p && p.holdings) || []).filter((h) => h.map && (h.weekly || []).length > 1);
    if (!hs.length) return null;
    const led = Object.fromEntries(((lg && lg.items) || []).map((i) => [i.ticker, i]));
    const infos = hs.map((h) => {
      const wk = h.weekly.slice(-60), last = wk[wk.length - 1], g = gapOf(h.price, last[6]);
      const cls = g == null ? 'muted' : g >= 0 ? 'ok' : g > -20 ? 'warn' : 'err';
      const big = g == null ? '判定できず' : g >= 0 ? '40週線の上' : g > -5 ? '40週線のすぐ下' : g > -20 ? '40週線の下' : '40週線の大きく下';
      const mv = h.move || {};
      const start = ((led[h.ticker] || {}).concerns || []).filter((c) => c.reaction === '反応し始め' || c.reaction === '確定寸前');
      const r = h.percentile_now, md = String(mv.date || '').slice(5).replace('-', '/');
      const note = (r == null ? '' : r < 1 ? '今のPERは過去5年で最も安い水準。' : `今のPERは過去5年の安い方から${r}%の位置。`)
        + (mv.judge ? `${md}は${pct(mv.ret_pct)}で、${mv.judge === '個別' ? '<b>この会社だけの理由</b>で動いた' : '相場全体の動き'}。` : '')
        + (start.length ? `懸念「${esc(start[0].title)}」が${esc(start[0].reaction)}。` : '');
      return { h, g, cls, big, wk, note, own: mv.judge === '個別', start };
    });
    const html = `<div class="rh">${infos.map((x) => `<div class="rh-item ${x.cls}"><div class="rh-top"><b>${esc(x.h.ticker)}</b><span>${num(x.h.price)}</span></div>${spark(x.wk, x.cls)}<div class="rh-big ${x.cls}">${x.big} ${pct(x.g)}</div><div class="rh-note">${x.note}</div></div>`).join('')}</div>`;
    const own = infos.filter((x) => x.own), up = infos.filter((x) => x.g >= 0);
    return { n: '④', name: '保有銘柄', cls: own.length ? 'err' : infos.some((x) => x.cls === 'err') ? 'warn' : 'ok', href: '#portfolio', wide: true,
      big: own.length ? `${own.map((x) => esc(x.h.ticker)).join('・')}が自分の理由で動いた` : '動いた理由は相場全体',
      key: '40週線（約200日線）の上', val: `${up.length}／${infos.length}銘柄`, fig: html, text: '', watch: null };
  }

  function ledgerCard(lg, dv) {
    const items = (lg && lg.items) || [];
    if (!items.length) return null;
    const v = (dv && dv.items) || {};
    const of = (r) => items.flatMap((it) => (it.concerns || []).filter((c) => c.reaction === r).map((c) => ({ t: it.ticker, own: it.status === '保有', c })));
    const near = of('確定寸前'), start = of('反応し始め'), all = items.reduce((n, i) => n + (i.concerns || []).length, 0);
    const quiet = items.filter((it) => v[it.ticker] && v[it.ticker].judge === '静かな売り').map((it) => it.ticker);
    const cls = near.length || quiet.length ? 'err' : start.length ? 'warn' : 'ok';
    const ls = (a) => a.map((x) => `${esc(x.t)}「${esc(x.c.title)}」`).join('、');
    const text = (near.length ? `確定寸前は${ls(near)}。` : '確定寸前の懸念はありません。')
      + (start.length ? `株価が反応し始めたのは${ls(start)}。` : '')
      + (quiet.length ? `${esc(quiet.join('・'))}は指数が上がる日に下げる「静かな売り」が出ています。` : '指数が上がる日に下げる「静かな売り」は出ていません。');
    return { n: '⑤', name: '懸念台帳', cls, href: '#weekly', big: near.length ? '確定寸前がある' : quiet.length ? '静かに売られている' : start.length ? '新しい反応に注意' : '新しい動きなし',
      key: `懸念${all}件のうち動いたもの`, val: `${near.length + start.length}件`, fig: '', text, watch: null };
  }

  function headline(c, k) {
    if (!c || !k) return '';
    const a = { ok: '株は上向き', warn: '株はまだ立ち直っていない', err: '株は調整の中', muted: '株の判定は不明' }[c.cls];
    const b = { ok: '信用は落ち着いている', warn: `信用は${k.big}`, err: '信用は悪化線を割った' }[k.cls];
    const join = CLS_RANK[c.cls] >= 1 && CLS_RANK[k.cls] >= 1 ? '。' : (CLS_RANK[c.cls] >= 1) !== (CLS_RANK[k.cls] >= 1) ? (c.cls === 'ok' ? 'だが、' : 'が、') : '。';
    return `${a}${join}${b}。`;
  }

  function render(cards, meta) {
    const ok = cards.filter(Boolean);
    if (!ok.length) return '';
    const by = Object.fromEntries(ok.map((c) => [c.n, c]));
    const watch = ok.map((c) => c.watch).filter(Boolean);
    const card = (c) => `<a class="ro-card ${c.cls}${c.wide ? ' wide' : c.n === '⑤' ? ' half' : ''}" href="${c.href}">
        <div class="ro-top"><span class="ro-name">${c.n} ${esc(c.name)}</span><span class="ro-kv"><small>${esc(c.key)}</small><b>${c.val}</b></span></div>
        <div class="ro-big">${c.big}</div>${c.fig || ''}${c.text ? `<p>${c.text}</p>` : ''}</a>`;
    return `<section class="card reading-order" aria-label="今日の読み順">
      <div class="ro-head"><span>今日の読み</span><small>${esc((meta && meta.date) || '')} 米国市場の終値</small></div>
      <div class="ro-headline">${headline(by['①'], by['②'])}</div>
      <div class="ro-grid">${ok.map(card).join('')}${watch.length ? `<div class="ro-watch"><b>次に見る線</b><ul>${watch.map((w) => `<li>${w}</li>`).join('')}</ul></div>` : ''}</div>
    </section>`;
  }

  async function getJSON(path) {
    try { const r = await fetch(path, { cache: 'no-cache' }); return r.ok ? await r.json() : null; } catch { return null; }
  }

  async function mount() {
    const el = document.getElementById('reading-order');
    if (!el) return;
    // ?card を付けて開くと「今日の読み」だけを出す(毎朝の配信で、画面と同じ図を画像にするため)
    if (new URLSearchParams(root.location.search).has('card')) root.document.body.classList.add('card-only');
    const [l, st, p, lg, dv] = await Promise.all([getJSON('data/history/latest.json'), getJSON('data/stress_ladder.json'), getJSON('data/per_watch.json'), getJSON('data/concern_ledger.json'), getJSON('data/divergence.json')]);
    el.innerHTML = render([climateCard(l), creditCard(st), sectorCard(l), holdingsCard(p, lg), ledgerCard(lg, dv)], { date: l && l.date });
  }

  const api = { climateCard, creditCard, sectorCard, holdingsCard, ledgerCard, headline, render };
  if (typeof module !== 'undefined' && module.exports) module.exports = api;
  else { root.ReadingOrder = api; root.addEventListener('DOMContentLoaded', mount); }
})(typeof window !== 'undefined' ? window : globalThis);
