/* 地合い回復ラダー 1段目「外側のストレス」の数値版(2026-12-13追加)。
   データ: data/stress_ladder.json(technical-practice/stress_ladder.py が毎朝作る)。
   線は機械的に決めた2本だけ:
     悪化線 … 直近60営業日の安値/高値(当日除く)。割れたら「もう一段」の線
     回復線 … 50日線
   各指標は「チャート → 今の状態 → 過去5年の検証 → 説明」の順に並べる。 */
(function (root) {
'use strict';

const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const isNum = (v) => v !== null && v !== undefined && Number.isFinite(Number(v));
const signed = (v, suf = '') => (isNum(v) ? `${v > 0 ? '+' : ''}${v}${suf}` : '-');

const ST = {
  break: { label: '悪化線の外(もう一段の警戒)', short: '割れ', color: 'var(--err)', bg: 'var(--err-h)' },
  between: { label: '未回復(悪化線と回復線の間)', short: '未回復', color: 'var(--gold)', bg: 'var(--gold-h)' },
  recovered: { label: '回復線の内側', short: '回復', color: 'var(--ok)', bg: 'var(--ok-h)' },
  na: { label: 'データなし', short: '-', color: 'var(--muted)', bg: 'var(--off)' },
  info: { label: '参考(向きは文脈次第)', short: '参考', color: 'var(--pri)', bg: 'var(--off)' },
};
const stOf = (it) => (it.dir === 'info' && it.value !== undefined ? ST.info : ST[it.status] || ST.na);

const UNIT_SUF = { pct: 'bp', level: 'pt', price: '%', ratio: '%', index: '%' };
function fmtVal(v, unit) {
  if (!isNum(v)) return '-';
  const n = Number(v);
  if (unit === 'pct') return `${n.toFixed(2)}%`;
  if (unit === 'ratio') return n.toFixed(n < 2 ? 3 : 2);
  if (unit === 'index') return n.toFixed(1);
  return n.toFixed(2);
}

// 説明文。what=何か / why=機関投資家がなぜ見るか / read=2本の線の読み方
const GUIDE = {
  ccc_oas: {
    what: '格付けが一番低い(CCC格)社債の利回りが、同じ期間の米国債よりどれだけ高いか。',
    why: '資金繰りが苦しい企業から先に資金が引くため、信用不安はまずここで開く。ハイイールド全体や株より先に動きやすい「炭鉱のカナリア」。',
    read: '上に行くほど悪い。点線の悪化線(直近60日の高値)を上に抜けると、弱い企業への資金の出し渋りが一段進んだ合図。50日線より下に戻れば落ち着き。',
  },
  hy_oas: {
    what: 'ハイイールド債(投資不適格の社債)全体の利回りと米国債の差。',
    why: '機関投資家が「景気後退を織り込み始めたか」を測る代表的な物差し。株の下落が信用に広がっているかを確かめるのに使う。',
    read: '上に行くほど悪い。株が下げてもここが直近の高値を抜けなければ、株だけの調整にとどまっていると読む。',
  },
  hyg_ief: {
    what: 'ハイイールド債ETF(HYG)を7〜10年米国債ETF(IEF)で割った比率。',
    why: 'HYGの値段は金利が上がるだけでも下がる。米国債で割ると金利の影響が消え、信用リスクを取る意欲だけが残る。',
    read: '下に行くほど悪い。HYGが下げてもこの比率が下げていなければ、原因は金利で信用ではない。',
  },
  hyg: {
    what: 'ハイイールド債ETF。日々売買される、一番見られている信用の値段。',
    why: '株と同じ時間に値段が付くので、スプレッド(翌日公表)より早く信用の変化が見える。「HYGが直近安値を割ると株はもう一段」はこの指標の定番の見方。',
    read: '下に行くほど悪い。点線の悪化線(直近60日の安値)を割るかが「もう一段」の分かれ目。50日線を取り戻せば信用面の回復。',
  },
  ig_oas: {
    what: '投資適格(BBB格以上)の社債の利回りと米国債の差。',
    why: '大企業の資金調達コスト。ここまで開くと、ハイテク大手の社債発行(AI投資の資金源)にも響く深い調整になる。',
    read: '上に行くほど悪い。開くのは信用の崩れの最後の段階であることが多い。',
  },
  vix_term: {
    what: '1か月先の恐怖(VIX)を3か月先の恐怖(VIX3M)で割った比率。',
    why: '普段は先の不安の方が大きく、1未満。1を超える(逆転)のは「今が一番怖い」状態で、売りのクライマックスの目印として使われる。',
    read: '悪化線は1.0で固定。1を超えている間は売りの中心。1未満に戻り50日平均も下回ると、恐怖のピークは過ぎたと読む。',
  },
  vix: {
    what: 'S&P500オプションから計算される、今後30日の予想変動率(恐怖指数)。',
    why: '変動率を基準に持ち高を決める運用(リスク・パリティ、ボラティリティ目標型)は、VIXが上がると機械的に株を減らす。上昇そのものが売りを呼ぶ。',
    read: '上に行くほど悪い。直近60日の高値を抜けると、機械的な売りがもう一段出やすい。',
  },
  move: {
    what: '米国債オプションから計算される、債券の予想変動率(債券版VIX)。',
    why: '債券が荒れると、株の評価に使う割引率が定まらず、成長株の評価倍率が戻りにくい。担保価値も不安定になり、レバレッジが縮む。',
    read: '上に行くほど悪い。VIXが落ち着いてもMOVEが高いままなら、回復は弱いままになりやすい。',
  },
  usdjpy: {
    what: '1ドルが何円か。',
    why: '低金利の円で借りて高利回り資産を買う「円キャリー取引」が世界中にある。急な円高はその巻き戻し(借りた円の返済のための換金売り)を引き起こす。2024年8月の急落がその例。',
    read: 'ここでは下(円高)を悪い向きとして見る。直近60日の安値(円高側)を割ると巻き戻しが一段進んだ合図。',
  },
  dxy: {
    what: '主要通貨に対するドルの強さ。',
    why: 'ドル高は世界のドル建て借入の負担を重くし、新興国や海外売上の多い米企業の重しになる。世界の資金繰りの逼迫度の目安。',
    read: '上に行くほど悪い。直近60日の高値を抜けるドル高は、世界的なリスク縮小が進んでいる合図。',
  },
  liquidation: {
    what: '株(SPY)・金(GLD)・BTCを半年前=100にそろえて並べたもの。',
    why: '本来逃げ場になる金まで一緒に下がるのは、損失の穴埋めや証拠金のために「売れる物を何でも売る」換金売り。2026年11月の急落でも出ていた。',
    read: '3つとも50日線の下＝換金売り(赤)。1つでも50日線を取り戻せば、売る物を選ぶ段階に戻りつつある。',
  },
  us10y: {
    what: '米国の10年国債の利回り。',
    why: '株の価値を計算するときの割引率の土台。利回りが速く上がると、先の利益に頼るグロース株ほど評価が下がる。',
    read: '上に行くほど悪い(株の評価にとって)。直近60日の高値を抜けると評価倍率への圧力が一段強まる。',
  },
  real10y: {
    what: '10年債利回りから期待インフレ率を引いた実質金利(物価連動債の利回り)。',
    why: 'お金の本当の借り賃。グロース株や金は名目金利より実質金利に強く反応する。',
    read: '上に行くほど悪い。10年債の上昇が実質金利によるものか、期待インフレによるものかを分けて見る。',
  },
  us2y: {
    what: '米国の2年国債の利回り。FRBの利下げ・利上げの見通しをいちばん素直に映す。',
    why: '下がれば利下げを織り込み始めた合図だが、景気悪化の織り込みでもある。良し悪しの向きは文脈次第なので判定はせず参考表示にしている。',
    read: '2年債が急に下がり、同時に信用(上の欄)が悪化しているなら「景気が悪いから利下げ」＝悪い利下げの織り込み。',
  },
  bizd: {
    what: 'BDC(Business Development Company＝中堅企業に直接お金を貸す会社)を集めたETF。BDCは貸付の利息で稼ぎ、利益の大半を配当に回す。',
    why: '銀行の外で行われる貸付(プライベートクレジット)の健康状態が、上場株の値段で毎日見える数少ない窓。AIデータセンター投資もこの資金に頼る部分が増えている。',
    read: '下に行くほど悪い。直近60日の安値を割ると、銀行外の貸付で損失が意識され始めた合図。',
  },
  alt_managers: {
    what: 'Blackstone(BX)・Apollo(APO)・Ares(ARES)・Blue Owl(OWL)の株価を均等に平均したもの。4社とも預かり資産に対する運用報酬で稼ぎ、プライベートクレジットとインフラ投資が成長の柱。',
    why: 'データセンターの建設資金やリース契約の出し手になっている会社群。ここが崩れると、AI投資の資金が細るという「中身」の問題になる。',
    read: '下に行くほど悪い。株全体より先に悪化線を割るなら、AI関連の資金調達に固有の不安が出ていると読む。',
  },
};

function chartFor(it) {
  const draw = root.JiaiLadder && root.JiaiLadder.priceChart;
  if (!draw || !it.chart) return '';
  if (it.key === 'liquidation') {
    return draw(it.chart, {
      aria: '株・金・BTC', width: 420, height: 200, mainColor: 'var(--pri)',
      lines: [
        { key: 'GLD', color: 'var(--gold)', label: '金(GLD)' },
        { key: 'BTC-USD', color: 'var(--warn)', label: 'BTC' },
      ],
      fmt: (v) => v.toFixed(0), note: '太線＝株(SPY)、半年前=100',
    });
  }
  const refs = [];
  if (isNum(it.fixed_bad)) refs.push({ value: it.fixed_bad, label: `悪化線 ${it.fixed_bad}(逆転)`, short: String(it.fixed_bad), color: 'var(--err)' });
  return draw(it.chart, {
    aria: it.label, width: 420, height: 200, mainColor: 'var(--tx)',
    lines: [
      ...(isNum(it.fixed_bad) ? [] : [{ key: 'bad', color: 'var(--err)', dash: '4 3', width: 1.4, step: true, label: '悪化線(直近60日の' + (it.dir === 'up_good' ? '安値)' : '高値)') }]),
      { key: 'sma50', color: 'var(--ok)', width: 1.6, label: '回復線(50日線)' },
      { key: 'sma200', color: 'var(--faint)', dash: '6 3', width: 1.2, label: '200日線' },
    ],
    refs,
    fmt: (v) => fmtVal(v, it.unit),
    note: it.chart.o ? '日足ローソク' : '',
  });
}

function stateLine(it) {
  if (it.key === 'liquidation') {
    if (!it.below_50) return '';
    const parts = Object.entries(it.below_50).map(([k, v]) => `${k} ${v ? '50日線の下' : '50日線の上'}(10日 ${signed(it.change_10d_each?.[k], '%')})`);
    return `<div class="sl-nums">${esc(parts.join(' ／ '))}</div>`;
  }
  const suf = UNIT_SUF[it.unit] || '%';
  const pos = it.dir === 'info' ? '' :
    `悪化線 ${fmtVal(it.bad_line, it.unit)}(今との差 ${signed(it.dist_to_bad, suf)}) ／ 回復線 ${fmtVal(it.rec_line, it.unit)}(今との差 ${signed(it.dist_to_rec, suf)})`;
  return `<div class="sl-nums"><b>${esc(fmtVal(it.value, it.unit))}</b> <span class="sub">${esc(it.as_of || '')}</span><br>
    ${esc(pos)}${pos ? '<br>' : ''}10日の変化 ${esc(signed(it.change_10d, suf))} ／ 過去5年の中で下から${esc(it.pct_rank_5y ?? '-')}%の位置${it.dir !== 'info' && it.days_in_state ? ` ／ この状態が${esc(it.days_in_state)}営業日` : ''}</div>`;
}

function checkLine(c) {
  if (!c) return '';
  if (!c.events) return `<div class="sl-check">過去${esc(c.years)}年で悪化線割れ(10営業日ぶりの割れ)は0回。</div>`;
  const weaker = isNum(c.avg_fwd) && c.avg_fwd < c.base_avg_fwd;
  const few = c.events < 5;
  const verdict = few ? '回数が少なく参考程度。' : weaker ? '割れた後のSPYは平均より弱い＝この線は「もう一段」の線として効いてきた。' : '割れた後のSPYは平均より弱くない＝この線だけで「もう一段」とは言えない。';
  return `<div class="sl-check">過去${esc(c.years)}年の検証：悪化線を割ったのは${esc(c.events)}回。その後${esc(c.fwd_days)}営業日のSPYは平均 ${esc(signed(c.avg_fwd, '%'))}(下げた割合 ${esc(c.neg_share)}%)。全営業日の平均は ${esc(signed(c.base_avg_fwd, '%'))}(${esc(c.base_neg_share)}%)。<b>${esc(verdict)}</b>${c.last_events?.length ? `<span class="sub"> 直近の割れ：${esc(c.last_events.join('、'))}</span>` : ''}</div>`;
}

function cell(it) {
  const s = stOf(it);
  const g = GUIDE[it.key] || {};
  return `<div class="sl-cell">
    <div class="sl-head"><span class="sl-name">${esc(it.label)}</span><span>${it.near ? '<span class="sl-badge sl-near" title="悪化線までの距離が、直近10日の変化幅か、ふだんの1日の動きより小さい">接近</span> ' : ''}<span class="sl-badge" style="color:${s.color};background:${s.bg};border-color:${s.color}">${esc(s.short)}</span></span></div>
    ${it.status === 'na' && it.dir !== 'info' ? `<div class="sub">${esc(it.error || 'データなし')}。次回の日次更新で再取得します。</div>` : chartFor(it)}
    <div class="sl-state" style="border-color:${s.color}">${esc(s.label)}${it.status === 'na' && it.dir !== 'info' ? '' : stateLine(it)}</div>
    ${checkLine(it.check)}
    <div class="sl-guide"><div><b>何か</b>${esc(g.what || '')}</div><div><b>なぜ見るか</b>${esc(g.why || '')}</div><div><b>線の読み方</b>${esc(g.read || '')}</div></div>
    <div class="sub" style="font-size:10.5px">出典：${esc(it.source || '')}</div>
  </div>`;
}

function changesLine(d, name) {
  const c = d.changes;
  if (!c || !c.prev_date) return '';
  const parts = [];
  if ((c.new_break || []).length) parts.push(`新たに割れ：${c.new_break.map(name).join('、')}`);
  if ((c.new_near || []).length) parts.push(`新たに接近：${c.new_near.map(name).join('、')}`);
  if ((c.cleared || []).length) parts.push(`解消：${c.cleared.map(name).join('、')}`);
  return `<div class="sub" style="margin-top:4px">前回(${esc(c.prev_date)})からの変化：${parts.length ? esc(parts.join(' ／ ')) : 'なし'}</div>`;
}

function summaryBlock(d) {
  const s = d.summary || {};
  const label = { ok: 'すべて回復線の内側', partial: '割れはなく、半分以上が回復', ng: '悪化線の外の指標あり、または回復が半分未満', na: 'データなし' }[s.state] || '-';
  const color = { ok: 'var(--ok)', partial: 'var(--gold)', ng: 'var(--err)' }[s.state] || 'var(--muted)';
  const name = (k) => d.items?.[k]?.label || k;
  const groups = Object.entries(d.groups || {}).map(([gk, gl]) => {
    const g = s.groups?.[gk] || {};
    return `<span class="sl-gchip">${esc(gk)} ${esc(gl.split('(')[0])}：回復 ${esc(g.recovered ?? 0)}/${esc(g.total ?? 0)}${g.break ? `・<b style="color:var(--err)">割れ ${esc(g.break)}</b>` : ''}</span>`;
  }).join('');
  return `<div class="sl-summary">
    <div class="hero-state" style="margin:0;color:${color}">${esc((s.recovered || []).length)} / ${esc(s.judged ?? 0)} 指標が回復<span class="sub" style="font-size:13px;font-weight:600"> ${esc(label)}</span></div>
    <div class="sl-gchips">${groups}</div>
    ${s.watch ? `<div class="sl-watch sl-watch-${s.watch === '毎朝' ? 'daily' : 'weekly'}"><b>今の見る頻度：${esc(s.watch)}</b><span class="sub">${s.watch === '毎朝' ? '　悪化線の外か、悪化線に接近している指標がある。離れるまでは毎朝(5分の読み順)。' : '　どの指標も悪化線から離れている。週末に1回で十分。'}</span></div>` : ''}
    ${(s.break || []).length ? `<div class="sub" style="margin-top:6px"><b style="color:var(--err)">悪化線の外：</b>${esc(s.break.map(name).join('、'))}</div>` : ''}
    ${(s.near || []).length ? `<div class="sub" style="margin-top:4px"><b style="color:var(--warn)">接近(10日分の動き、またはふだんの1日の動きで悪化線に届く距離)：</b>${esc(s.near.map(name).join('、'))}</div>` : ''}
    ${changesLine(d, name)}
    ${(d.reads || []).length ? `<div class="macro-link" style="margin-top:var(--s3)"><b>指標どうしの突き合わせ：</b><ul style="margin:4px 0 0 18px;padding:0">${d.reads.map((r) => `<li>${esc(r)}</li>`).join('')}</ul></div>` : ''}
  </div>`;
}

function render(d) {
  if (!d || !d.items) return '<div class="sub">1段目の数値は次回の日次更新から表示されます。</div>';
  const byGroup = {};
  (d.order || Object.keys(d.items)).forEach((k) => { const it = d.items[k]; if (it) (byGroup[it.group] = byGroup[it.group] || []).push(it); });
  const sections = Object.entries(d.groups || {}).map(([gk, gl]) => `
    <div class="sl-group">
      <div class="stage-sec">${esc(gk)}. ${esc(gl)}${gk === 'A' ? '<span class="sub">(左から、崩れるとき先に動きやすい順)</span>' : ''}</div>
      <div class="sl-grid">${(byGroup[gk] || []).map(cell).join('')}</div>
    </div>`).join('');
  const errs = d.fetch_errors && Object.keys(d.fetch_errors).length
    ? `<details class="guide"><summary>取得できなかったデータ(${Object.keys(d.fetch_errors).length}件)</summary><div class="guide-body">${Object.entries(d.fetch_errors).map(([k, v]) => `<div class="mono" style="font-size:11px">${esc(k)}：${esc(v)}</div>`).join('')}</div></details>` : '';
  return `${summaryBlock(d)}${sections}
    <div class="sub" style="margin-top:var(--s3)">線の決め方：悪化線＝${esc(d.rules?.bad || '')}、回復線＝${esc(d.rules?.rec || '')}。すべてデータから機械的に計算。検証＝${esc(d.rules?.check || '')}。データ日 ${esc(d.date || '-')}。</div>
    ${errs}`;
}

const CSS = `
.sl-summary{margin-bottom:var(--s4)}
.sl-gchips{display:flex;flex-wrap:wrap;gap:6px;margin-top:6px}
.sl-gchip{font-size:11.5px;padding:3px 8px;border:1px solid var(--div);border-radius:var(--r-full);background:var(--surf)}
.sl-group{margin-top:var(--s4)}
.sl-grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(340px,1fr));gap:var(--s4)}
.sl-near{color:var(--warn);background:var(--warn-h);border-color:var(--warn)}
.sl-watch{margin-top:8px;padding:6px 10px;border-radius:6px;font-size:12.5px}
.sl-watch-daily{background:var(--warn-h);border-left:3px solid var(--warn)}
.sl-watch-weekly{background:var(--ok-h);border-left:3px solid var(--ok)}
.sl-cell{border:1px solid var(--div);border-radius:var(--r-md);padding:10px;background:var(--surf);display:flex;flex-direction:column;gap:6px}
.sl-head{display:flex;justify-content:space-between;align-items:center;gap:8px}
.sl-name{font-weight:800;font-size:13px}
.sl-badge{font-size:11px;font-weight:800;padding:2px 8px;border:1px solid;border-radius:var(--r-full);white-space:nowrap}
.sl-state{border-left:3px solid;padding:4px 8px;font-size:12px;font-weight:700}
.sl-nums{font-weight:500;font-size:11.5px;line-height:1.6;margin-top:2px}
.sl-check{font-size:11.5px;line-height:1.6;background:var(--off);border-radius:6px;padding:6px 8px}
.sl-guide{font-size:11.5px;line-height:1.65;display:flex;flex-direction:column;gap:3px}
.sl-guide b{display:inline-block;min-width:5.5em;color:var(--pri)}
`;

function mount(el, url) {
  if (!el) return;
  if (typeof document !== 'undefined' && !document.getElementById('sl-css')) {
    const st = document.createElement('style'); st.id = 'sl-css'; st.textContent = CSS; document.head.appendChild(st);
  }
  fetch(`${url || 'data/stress_ladder.json'}?t=${Date.now()}`)
    .then((r) => (r.ok ? r.json() : null))
    .then((d) => { el.innerHTML = render(d); })
    .catch(() => { el.innerHTML = render(null); });
}

const api = { render, mount, cell, checkLine, changesLine, GUIDE };
if (typeof module !== 'undefined' && module.exports) module.exports = api;
else root.StressLadder = api;
})(typeof window !== 'undefined' ? window : globalThis);
