/* 観測画面の切り替え（地合い・機会・ポートフォリオ・週間）。2026-12-20、旧・機会ウォッチ（opportunity.js）から切り出した。 */
(function () {
'use strict';
function view(name) {
  const set = (id, show) => { const el = document.getElementById(id); if (el) el.hidden = !show; };
  const active = ['opportunity', 'portfolio', 'weekly'].includes(name) ? name : 'climate';
  set('opportunity-wrap', active === 'opportunity');
  set('portfolio-wrap', active === 'portfolio');
  set('weekly-wrap', active === 'weekly');
  set('content', active === 'climate');
  document.querySelectorAll('[data-view]').forEach((b) => b.setAttribute('aria-pressed', String(b.dataset.view === active)));
}
function viewFromHash() {
  const h = location.hash;
  if (h === '#weekly') return 'weekly';
  if (h === '#portfolio' || h.startsWith('#pf-')) return 'portfolio';
  if (h === '#opportunity') return 'opportunity';
  return 'climate';
}
document.querySelectorAll('[data-view]').forEach((b) => { b.onclick = () => { location.hash = b.dataset.view; view(b.dataset.view); }; });
window.addEventListener('hashchange', () => view(viewFromHash()));
view(viewFromHash());
})();
