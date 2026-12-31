(() => {
  const dialog = document.getElementById('consoleSearchDialog');
  const open = document.getElementById('consoleSearchOpen');
  const input = document.getElementById('consoleSearchInput');
  const results = document.getElementById('consoleSearchResults');
  const status = document.getElementById('consoleSearchStatus');
  if (!dialog || !open || !input || !results || !status) return;
  const pages = [...document.querySelectorAll('#adminSidebar .nav-item[href]')]
    .map(a => ({name:a.textContent.trim(), href:a.getAttribute('href')}));
  let timer, controller, revision = 0;
  function group(title, items) {
    if (!items.length) return;
    const section = document.createElement('section');
    const heading = document.createElement('h3'); heading.textContent = title; section.append(heading);
    for (const item of items) {
      const link = document.createElement('a'); link.href = item.href; link.textContent = item.name;
      if (item.note) { const note = document.createElement('small'); note.textContent = item.note; link.append(note); }
      section.append(link);
    }
    results.append(section);
  }
  function render(term, data = {videos:[], series:[]}) {
    results.replaceChildren();
    const matches = pages.filter(p => !term || p.name.toLocaleLowerCase().includes(term.toLocaleLowerCase()));
    group('الأقسام', matches);
    group('المسلسلات', data.series.map(name => ({name, href:'/admin/series/detail?s=' + encodeURIComponent(name)})));
    group('الفيديوهات', data.videos.map(v => ({name:v.title, note:v.series || v.status,
      href:'/admin/videos/detail?v=' + encodeURIComponent(v.id)})));
    status.textContent = results.children.length ? '' : 'لا توجد نتائج مطابقة.';
  }
  async function search() {
    const term = input.value.trim(), id = ++revision;
    clearTimeout(timer); controller?.abort();
    if (term.length < 2) { render(term); return; }
    render(term); status.textContent = 'جارٍ البحث…';
    controller = new AbortController();
    try {
      const response = await fetch('/api/v1/admin/console-search?q=' + encodeURIComponent(term),
        {credentials:'same-origin', cache:'no-store', signal:controller.signal});
      if (!response.ok) throw new Error();
      const data = await response.json();
      if (id === revision) render(term, data);
    } catch (error) {
      if (id === revision && error.name !== 'AbortError') status.textContent = 'تعذر البحث في المحتوى. حاول مرة أخرى.';
    }
  }
  function show() {
    if (dialog.open) return;
    dialog.showModal(); input.focus(); search();
  }
  open.addEventListener('click', show);
  document.getElementById('consoleSearchClose').addEventListener('click', () => dialog.close());
  document.addEventListener('keydown', event => {
    if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === 'k') {
      event.preventDefault(); show();
    }
  });
  input.addEventListener('input', () => {
    clearTimeout(timer); controller?.abort(); revision++; timer = setTimeout(search, 250);
  });
  dialog.addEventListener('close', () => { clearTimeout(timer); controller?.abort(); revision++; });
})();
