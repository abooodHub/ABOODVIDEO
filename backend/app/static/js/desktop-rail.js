(() => {
  const toggle = document.getElementById('desktopRail');
  if (!toggle) return;
  const desktop = matchMedia('(min-width: 1200px)');
  let collapsed = false;
  try { collapsed = localStorage.getItem('abv.rail') === 'closed'; } catch {}
  function render() {
    const hide = desktop.matches && collapsed;
    document.body.classList.toggle('rail-hidden', hide);
    toggle.setAttribute('aria-expanded', String(!hide));
  }
  toggle.addEventListener('click', () => {
    collapsed = !collapsed;
    try { localStorage.setItem('abv.rail', collapsed ? 'closed' : 'open'); } catch {}
    render();
  });
  desktop.addEventListener('change', render);
  render();
})();
