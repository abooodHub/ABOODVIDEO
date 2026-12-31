document.addEventListener('DOMContentLoaded', () => {
  const panel = document.getElementById('work-library');
  if (!panel) return;
  const frame = document.getElementById('work-library-frame');
  const open = document.getElementById('work-library-open');
  const back = document.getElementById('work-library-back');
  let title = '', active = false;
  function show(name) {
    if (!name) return;
    active = true;
    title = name;
    open.hidden = false;
    frame.contentWindow.location.replace('/admin/series/detail?embed=1&s=' + encodeURIComponent(name));
    panel.hidden = false;
    document.body.classList.add('work-library-active');
    window.scrollTo(0,0);
  }
  document.addEventListener('library-scope', e => {
    if (active) return;
    const {scope, data, isTrash} = e.detail;
    const current = data.current_scope || {};
    const entries = data.series || [];
    const names = [...new Set((data.videos || []).map(v => v.series_name).filter(Boolean))];
    const parent = data.breadcrumbs?.find(c => c.type === 'series');
    title = !isTrash && scope === 'series' ? current.name :
      !isTrash && scope === 'season' ? parent?.name :
      !isTrash && scope === 'folder' && entries.length === 1 ? entries[0].name :
      !isTrash && scope === 'folder' && entries.length === 0 && names.length === 1 ? names[0] : '';
    open.hidden = !title;

  });
  document.addEventListener('work-open', e => show(e.detail));
  open.addEventListener('click', () => show(title));
  back.addEventListener('click', () => {
    active = false;
    panel.hidden = true;
    frame.contentWindow.location.replace('about:blank');
    document.body.classList.remove('work-library-active');
  });
});
