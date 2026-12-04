(function () {
  // discourage casual saving of artwork images
  document.addEventListener('contextmenu', function (e) { if (e.target && e.target.tagName === 'IMG') e.preventDefault(); });
  document.addEventListener('dragstart', function (e) { if (e.target && e.target.tagName === 'IMG') e.preventDefault(); });
  // mobile menu
  var btn = document.querySelector('.menu-btn'), nav = document.getElementById('nav');
  if (btn && nav) btn.addEventListener('click', function () {
    var open = nav.classList.toggle('open');
    btn.setAttribute('aria-expanded', open ? 'true' : 'false');
  });

  // gallery: filter + load more
  var gal = document.querySelector('[data-gallery]');
  if (gal) {
    var items = Array.prototype.slice.call(gal.querySelectorAll('[data-collection]'));
    var pills = Array.prototype.slice.call(document.querySelectorAll('[data-filter]'));
    var more = document.querySelector('[data-more]');
    var count = document.querySelector('[data-count]');
    var STEP = 12, shown = STEP, current = 'all';
    function render() {
      var match = items.filter(function (el) { return current === 'all' || el.getAttribute('data-collection') === current; });
      items.forEach(function (el) { el.hidden = true; });
      match.forEach(function (el, i) { el.hidden = i >= shown; });
      if (more) more.hidden = match.length <= shown;
      if (count) count.textContent = match.length;
    }
    pills.forEach(function (p) {
      p.addEventListener('click', function (e) {
        e.preventDefault();
        current = p.getAttribute('data-filter'); shown = STEP;
        pills.forEach(function (x) { x.setAttribute('aria-pressed', x === p ? 'true' : 'false'); });
        var url = current === 'all' ? location.pathname : location.pathname + '?collection=' + current;
        history.replaceState(null, '', url);
        render();
      });
    });
    if (more) more.addEventListener('click', function () { shown += STEP; render(); });
    var q = new URLSearchParams(location.search).get('collection');
    if (q && pills.some(function (p) { return p.getAttribute('data-filter') === q; })) {
      current = q;
      pills.forEach(function (x) { x.setAttribute('aria-pressed', x.getAttribute('data-filter') === q ? 'true' : 'false'); });
    }
    render();
  }

  // painting viewer
  var main = document.querySelector('[data-viewer]');
  if (main) {
    var img = main.querySelector('img'), src = main.querySelector('source');
    var thumbs = Array.prototype.slice.call(document.querySelectorAll('[data-view]'));
    var note = document.querySelector('[data-view-note]');
    thumbs.forEach(function (t) {
      t.addEventListener('click', function () {
        thumbs.forEach(function (x) { x.setAttribute('aria-current', x === t ? 'true' : 'false'); });
        if (src) src.srcset = t.getAttribute('data-webp');
        img.src = t.getAttribute('data-jpg');
        img.alt = t.getAttribute('data-alt');
        main.setAttribute('data-full', t.getAttribute('data-full'));
        if (note) note.hidden = t.getAttribute('data-kind') !== 'room';
      });
    });
    var dlg = document.querySelector('dialog.lightbox');
    if (dlg && dlg.showModal) {
      var big = dlg.querySelector('img');
      main.addEventListener('click', function () { big.src = main.getAttribute('data-full'); big.alt = img.alt; dlg.showModal(); });
      main.addEventListener('keydown', function (e) { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); main.click(); } });
      dlg.addEventListener('click', function () { dlg.close(); });
    }
    // sticky CTA on mobile once the main button scrolls away
    var cta = document.querySelector('.sticky-cta'), anchor = document.querySelector('[data-cta-anchor]');
    if (cta && anchor && 'IntersectionObserver' in window) {
      document.body.classList.add('has-sticky');
      new IntersectionObserver(function (en) {
        var e = en[0]; cta.classList.toggle('show', !e.isIntersecting && e.boundingClientRect.top < 0);
      }).observe(anchor);
    }
  }

  // contact form
  var form = document.querySelector('[data-contact]');
  if (form) {
    var ts = form.querySelector('[name=ts]'); if (ts) ts.value = String(Date.now());
    var params = new URLSearchParams(location.search);
    var slug = params.get('painting');
    var data = window.PAINTINGS || {};
    if (slug && data[slug]) {
      var p = data[slug];
      form.querySelector('[name=painting]').value = p.title;
      var box = document.querySelector('.chosen');
      if (box) {
        box.querySelector('img').src = p.thumb; box.querySelector('img').alt = p.title;
        box.querySelector('strong').textContent = p.title;
        box.querySelector('span').textContent = p.size;
        box.classList.add('on');
      }
      var msg = form.querySelector('[name=message]');
      var tpl = form.getAttribute('data-msg') || '';
      if (msg && !msg.value && tpl) msg.value = tpl.replace('{title}', p.title);
    }
    var err = params.get('error'), al = document.querySelector('.alert');
    if (err && al) { al.hidden = false; }
  }
})();
