(() => {
  'use strict';
  const sidebar = document.getElementById('adminSidebar');
  if (sidebar) {
    const links = [...sidebar.querySelectorAll('.nav-item')];
    const page = document.body.dataset.page;
    const syncNavigation = () => {
      const path = location.pathname;
      const hash = location.hash;
      let selected;
      if (path === '/admin/videos' || ['/admin/content','/admin/library','/admin/drive'].includes(path)) {
        const params = new URLSearchParams(location.search);
        const href = params.get('filter') === 'trash' ? '/admin/videos?filter=trash' :
          params.get('view') === 'folders' ? '/admin/videos?view=folders' : '/admin/videos';
        selected = links.find(a => a.getAttribute('href') === href);
      } else if (path === '/admin/settings') {
        const key = hash || '#storage';
        selected = links.find(a => a.getAttribute('href') === '/admin/settings' + key);
      } else if (path === '/admin/videos/detail') {
        selected = links.find(a => a.getAttribute('href') === '/admin/videos');
      } else if (path === '/admin/series/detail') {
        selected = links.find(a => a.getAttribute('href') === '/admin/series');
      }
      selected ||= links.find(a => a.getAttribute('href') === path);
      if (!selected) return;
      links.forEach(a => {
        a.classList.toggle('is-active', a === selected);
        if (a === selected) a.setAttribute('aria-current','page');
        else a.removeAttribute('aria-current');
      });
      const group = selected.closest('details');
      if (group) group.open = true;
    };
    syncNavigation();
    window.addEventListener('hashchange', syncNavigation);
    window.addEventListener('popstate', syncNavigation);
    sidebar.addEventListener('click', event => {
      const a = event.target.closest('a[href]');
      if (a && new URL(a.href).pathname === location.pathname) requestAnimationFrame(syncNavigation);
    });
  }
  document.querySelectorAll('[data-v3-tabs]').forEach(workspace => {
    const tabs = [...workspace.querySelectorAll('[data-v3-tab]')];
    const panes = [...workspace.querySelectorAll('[data-v3-pane]')];
    const select = (key, update) => {
      if (!tabs.some(t => t.dataset.v3Tab === key)) key = tabs[0].dataset.v3Tab;
      tabs.forEach(t => {
        const active = t.dataset.v3Tab === key;
        t.setAttribute('aria-selected', String(active));
        t.tabIndex = active ? 0 : -1;
      });
      panes.forEach(p => { p.hidden = p.dataset.v3Pane !== key; });
      if (update) history.replaceState(null, '', '#' + key);
    };
    tabs.forEach((tab, index) => {
      tab.addEventListener('click', () => select(tab.dataset.v3Tab, true));
      tab.addEventListener('keydown', event => {
        if (!['ArrowLeft','ArrowRight','ArrowUp','ArrowDown','Home','End'].includes(event.key)) return;
        event.preventDefault();
        const rtl = document.documentElement.dir === 'rtl';
        const delta = event.key === 'ArrowDown' ? 1 : event.key === 'ArrowUp' ? -1 : (event.key === 'ArrowRight' ? 1 : -1) * (rtl ? -1 : 1);
        const next = event.key === 'Home' ? 0 : event.key === 'End' ? tabs.length-1 : (index + delta + tabs.length) % tabs.length;
        select(tabs[next].dataset.v3Tab, true);
        tabs[next].focus();
      });
    });
    const fromHash = () => select(location.hash.slice(1), false);
    fromHash();
    window.addEventListener('hashchange', fromHash);
  });
  // Compact section picker on smaller screens. Existing buttons remain the
  // source of truth for their respective form and tab controllers.
  document.querySelectorAll('.v3-section-nav, .settings-tabs-bar, #video-detail .detail-tabs').forEach(nav => {
    const buttons = [...nav.querySelectorAll('button[role=tab]')];
    if (!buttons.length) return;
    const select = document.createElement('select');
    select.className = 'v3-mobile-section-picker';
    select.setAttribute('aria-label', nav.getAttribute('aria-label') || window.AVi18n.t('أقسام الإعدادات'));
    buttons.forEach((button, index) => {
      const option = document.createElement('option');
      option.value = String(index);
      option.textContent = button.textContent.trim();
      select.append(option);
      button.addEventListener('click', () => { select.value = String(index); });
      if (button.getAttribute('aria-selected') === 'true') select.value = String(index);
    });
    select.addEventListener('change', () => buttons[Number(select.value)]?.click());
    nav.before(select);
  });
  const filters = document.querySelector('.v3-audit-filters');
  if (filters) {
    const narrow = matchMedia('(max-width: 900px)');
    const resize = () => { filters.open = !narrow.matches; };
    resize();
    narrow.addEventListener('change', resize);
  }
})();
