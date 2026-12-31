(() => {
  'use strict';
  const tr = value => window.AVi18n?.t(value) || value;
  const syncNavigation = () => {
    const page = document.body.dataset.page;
    const hash = location.hash.slice(1);
    const sidebar = document.getElementById('adminSidebar');
    if (!sidebar) return;
    const sectionLinks = [...sidebar.querySelectorAll('[data-settings-section]')];
    if (page === 'settings' && ['player','banner','playback'].includes(hash)) {
      sidebar.querySelectorAll('.nav-item.is-active').forEach(a => {
        a.classList.remove('is-active'); a.removeAttribute('aria-current');
      });
      const current = sectionLinks.find(a => a.dataset.settingsSection === hash);
      if (current) {
        current.classList.add('is-active'); current.setAttribute('aria-current','page');
        current.closest('details').open = true;
      }
    } else if (page === 'settings') {
      sectionLinks.forEach(a => {a.classList.remove('is-active'); a.removeAttribute('aria-current');});
      const settings = sidebar.querySelector('a[href="/admin/settings"]');
      settings?.classList.add('is-active'); settings?.setAttribute('aria-current','page');
    }
    if (page === 'content' && new URLSearchParams(location.search).get('filter') === 'trash') {
      sidebar.querySelectorAll('.nav-item.is-active').forEach(a => {a.classList.remove('is-active'); a.removeAttribute('aria-current');});
      const trash = sidebar.querySelector('a[href="/admin/videos?filter=trash"]');
      trash?.classList.add('is-active'); trash?.setAttribute('aria-current','page');
    }
  };
  const revealSettingsTab = () => {
    const nav = document.querySelector('.management-settings-index');
    const active = nav?.querySelector('.settings-tab-btn.is-active');
    if (!nav || !active || !nav.clientWidth) return;
    const outer = nav.getBoundingClientRect(), inner = active.getBoundingClientRect();
    const delta = inner.left < outer.left ? inner.left - outer.left - 5 :
      inner.right > outer.right ? inner.right - outer.right + 5 : 0;
    if (delta) nav.scrollTo({left:nav.scrollLeft + (inner.left + inner.right - outer.left - outer.right) / 2, behavior:'instant'});
  };
  const init = () => {
    syncNavigation();
    requestAnimationFrame(revealSettingsTab);
    window.addEventListener('load',revealSettingsTab,{once:true});
    setTimeout(revealSettingsTab,150);
    window.addEventListener('hashchange', () => requestAnimationFrame(revealSettingsTab));
    window.addEventListener('hashchange',syncNavigation);
    document.querySelectorAll('.settings-tab-btn,[data-settings-jump]').forEach(el =>
      el.addEventListener('click',() => requestAnimationFrame(() => { syncNavigation(); revealSettingsTab(); })));
    document.querySelectorAll('.hub-tab-btn').forEach(el =>
      el.addEventListener('click',() => requestAnimationFrame(syncNavigation)));
    const panel = document.getElementById('bulk-restore');
    if (panel && location.hash === '#bulk-restore') {
      panel.open = true;
      requestAnimationFrame(() => panel.scrollIntoView({block:'start'}));
    }
    const enabled = document.getElementById('embed-banner-enabled');
    if (!enabled) return;
    const title = document.getElementById('embed-banner-title');
    const text = document.getElementById('embed-banner-text');
    const message = document.getElementById('banner-preview-message');
    const state = document.getElementById('banner-preview-state');
    const update = () => {
      message.hidden = !enabled.checked;
      state.hidden = enabled.checked;
      document.getElementById('banner-preview-title').textContent = title.value || tr('عنوان البانر');
      document.getElementById('banner-preview-text').textContent = text.value || tr('نص البانر الترويجي');
    };
    [enabled,title,text].forEach(el => {
      el.addEventListener('input',update); el.addEventListener('change',update);
    });
    document.addEventListener('player-settings-sync',update);
    document.getElementById('btn-reset-settings')?.addEventListener('click',() => requestAnimationFrame(update));
    update();
  };
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded',init);
  else init();
})();
