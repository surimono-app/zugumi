"""Accessible enlarged comparisons for the measured RC26 reader."""

CSS = """
.zoom-open{border:1px solid var(--green);border-radius:4px;background:white;color:var(--green);font:inherit;padding:.4rem .7rem;cursor:pointer}
.figure-viewer{box-sizing:border-box;width:min(72rem,calc(100% - 2rem));max-width:none;max-height:92vh;padding:1rem;border:1px solid var(--line);border-radius:6px;color:var(--ink);background:white;overflow:auto}
.figure-viewer::backdrop{background:rgb(15 32 26 / .68)}
.zoom-head,.zoom-controls,.zoom-links{display:flex;align-items:center;gap:.65rem;flex-wrap:wrap}
.zoom-head{justify-content:space-between}.zoom-head h2{flex:1 1 15rem;overflow-wrap:anywhere}
.figure-viewer button{font:inherit;font-size:1rem;line-height:1.4;padding:.5rem .75rem;border:1px solid var(--green);border-radius:4px;background:white;color:var(--green);cursor:pointer;max-width:100%;overflow-wrap:anywhere}
.figure-viewer button[aria-pressed="true"]{background:var(--green);color:white}.figure-viewer button:disabled{opacity:.55;cursor:default}
.zoom-controls{margin:1rem 0}.zoom-controls [role="group"]{display:flex;flex-wrap:wrap;gap:.35rem}.zoom-measure{margin:.5rem 0;font-size:.95rem;overflow-wrap:anywhere}
.zoom-canvas{height:min(60vh,38rem);min-height:10rem;overflow:auto;border:1px solid var(--line);background:#f5f7f5;overscroll-behavior:contain;scrollbar-gutter:stable}
.zoom-canvas img{display:block;width:100%;max-width:none;height:auto;background:white}.zoom-canvas.expanded img{width:200%}
.zoom-diagnostic{margin:1rem 0;white-space:pre-line;overflow-wrap:anywhere;color:var(--warning)}
.zoom-help{font-size:.9rem;margin:.8rem 0;overflow-wrap:anywhere}.zoom-links a{font-size:1rem}
@media print{.figure-viewer{display:none}}
"""

MARKUP = """
<dialog id="figure-viewer" class="figure-viewer" aria-labelledby="zoom-title" aria-describedby="zoom-help">
  <div class="zoom-head"><h2 id="zoom-title"></h2><button type="button" id="zoom-close" aria-label="拡大表示を閉じる">閉じる</button></div>
  <div class="zoom-controls">
    <div role="group" aria-label="拡大表示の版"><button type="button" data-zoom-version="current" aria-pressed="true">RC26</button><button type="button" data-zoom-version="before" aria-pressed="false">RC25</button></div>
    <div role="group" aria-label="拡大表示の用紙"><button type="button" data-zoom-paper="A5" aria-pressed="true">A5</button><button type="button" data-zoom-paper="A4" aria-pressed="false">A4</button></div>
    <button type="button" id="zoom-scale" aria-pressed="false">さらに拡大</button>
  </div>
  <p id="zoom-measure" class="zoom-measure" aria-live="polite"></p>
  <p id="zoom-diagnostic" class="zoom-diagnostic" hidden></p>
  <div id="zoom-canvas" class="zoom-canvas" tabindex="0" role="region" aria-label="拡大した図"><img id="zoom-image" alt="" hidden></div>
  <p id="zoom-help" class="zoom-help">画面で拡大した表示です。実寸PDFはRC26の図を収録しています。閉じると元の一覧へ戻ります。</p>
  <div class="zoom-links"><a id="zoom-svg" href="#">表示中の単独SVG</a><a id="zoom-pdf" href="paper-A5.pdf">RC26・A5の実寸PDF</a></div>
</dialog>
"""

JS = r"""
(() => {
  const dialog = document.getElementById('figure-viewer');
  const canvas = document.getElementById('zoom-canvas');
  const image = document.getElementById('zoom-image');
  const diagnostic = document.getElementById('zoom-diagnostic');
  const scale = document.getElementById('zoom-scale');
  const svgLink = document.getElementById('zoom-svg');
  const pdfLink = document.getElementById('zoom-pdf');
  let active, size = 'A5', version = 'current', trigger, previousOverflow;

  function render(keepPosition = false) {
    const record = records[active];
    if (!record) return;
    const before = record.baselineFigures[size];
    if (version === 'before' && !before) version = 'current';
    const selected = version === 'before' ? before : record.papers[size];
    const release = version === 'before' ? 'RC25' : 'RC26';
    const position = keepPosition ? [canvas.scrollLeft, canvas.scrollTop] : [0, 0];
    document.getElementById('zoom-title').textContent = record.title;
    document.getElementById('zoom-measure').textContent = [release, size, selected.state, selected.size, selected.font].filter(Boolean).join(' ・ ');
    for (const button of dialog.querySelectorAll('[data-zoom-version]')) {
      button.disabled = button.dataset.zoomVersion === 'before' && !before;
      button.setAttribute('aria-pressed', String(button.dataset.zoomVersion === version));
    }
    for (const button of dialog.querySelectorAll('[data-zoom-paper]'))
      button.setAttribute('aria-pressed', String(button.dataset.zoomPaper === size));
    image.hidden = !selected.image;
    diagnostic.hidden = !!selected.image && !selected.diagnostics?.length;
    diagnostic.textContent = [selected.state, ...(selected.diagnostics || [])].filter(Boolean).join('\n');
    svgLink.hidden = !selected.image;
    scale.disabled = !selected.image;
    if (selected.image) {
      image.alt = release + '・' + size + 'の' + record.title;
      image.onload = () => canvas.scrollTo(position[0], position[1]);
      image.src = selected.image;
      svgLink.href = selected.image;
    } else {
      image.onload = null;
      image.removeAttribute('src');
      svgLink.removeAttribute('href');
    }
    pdfLink.href = 'paper-' + size + '.pdf';
    pdfLink.textContent = 'RC26・' + size + 'の実寸PDF';
    canvas.scrollTo(position[0], position[1]);
  }

  for (const card of cards) {
    const button = card.querySelector('.zoom-open');
    button.addEventListener('click', () => {
      active = card.id; size = paper.value; version = 'current'; trigger = button;
      scale.setAttribute('aria-pressed', 'false');
      scale.textContent = 'さらに拡大';
      canvas.classList.remove('expanded');
      render();
      previousOverflow = document.documentElement.style.overflow;
      document.documentElement.style.overflow = 'hidden';
      dialog.showModal();
    });
  }
  for (const button of dialog.querySelectorAll('[data-zoom-version]'))
    button.addEventListener('click', () => { version = button.dataset.zoomVersion; render(true); });
  for (const button of dialog.querySelectorAll('[data-zoom-paper]'))
    button.addEventListener('click', () => { size = button.dataset.zoomPaper; render(); });
  scale.addEventListener('click', () => {
    const enlarged = canvas.classList.toggle('expanded');
    scale.setAttribute('aria-pressed', String(enlarged));
    scale.textContent = enlarged ? '幅に合わせる' : 'さらに拡大';
  });
  document.getElementById('zoom-close').addEventListener('click', () => dialog.close());
  dialog.addEventListener('close', () => {
    document.documentElement.style.overflow = previousOverflow;
    trigger?.focus({preventScroll:true});
  });
})();
"""
