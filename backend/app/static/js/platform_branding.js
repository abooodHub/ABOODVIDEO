(() => {
  const apply = name => {
    document.querySelectorAll('[data-platform-brand]').forEach(el => { el.textContent = name; });
    document.querySelector('.sidebar-brand')?.setAttribute('aria-label', name);
    document.title = document.title.replace(/ABOODVIDEO/g, () => name);
  };
  const input = document.getElementById('platform-brand-name');
  const form = document.getElementById('platform-brand-form');
  const status = document.getElementById('platform-brand-status');
  const picker = document.getElementById('console-accent-custom');
  const value = document.getElementById('console-accent-value');
  const accentStatus = document.getElementById('console-accent-status');
  const swatches = [...document.querySelectorAll('[data-console-accent]')];
  let selected = '#4cddc9';
  function luminance(hex) {
    const rgb = [1, 3, 5].map(i => parseInt(hex.slice(i, i + 2), 16) / 255)
      .map(v => v <= .04045 ? v / 12.92 : ((v + .055) / 1.055) ** 2.4);
    return rgb[0] * .2126 + rgb[1] * .7152 + rgb[2] * .0722;
  }
  function accent(color) {
    if (!/^#[0-9a-f]{6}$/i.test(color || '')) return false;
    if ((luminance(color) + .05) / (luminance('#092824') + .05) < 4.5) {
      if (accentStatus) accentStatus.textContent = 'اختر لونًا أفتح ليبقى النص واضحًا.';
      return false;
    }
    selected = color.toLowerCase();
    document.body.style.setProperty('--sc-accent', selected, 'important');
    if (picker) picker.value = selected;
    if (value) value.textContent = selected;
    if (accentStatus) accentStatus.textContent = '';
    swatches.forEach(button => button.setAttribute('aria-pressed', String(button.dataset.consoleAccent === selected)));
    return true;
  }
  swatches.forEach(button => button.addEventListener('click', () => accent(button.dataset.consoleAccent)));
  picker?.addEventListener('input', () => accent(picker.value));
  fetch('/api/v1/branding', {cache:'no-store'}).then(r => {
    if (!r.ok) throw new Error();
    return r.json();
  }).then(data => {
    apply(data.name);
    accent(data.accent || '#4cddc9');
    if (input) input.value = data.name;
  }).catch(() => { if (status) status.textContent = 'تعذر تحميل اسم المنصة.'; });
  form?.addEventListener('submit', async event => {
    event.preventDefault();
    const button = form.querySelector('button[type=submit]');
    const cookie = document.body.dataset.csrfCookieName || 'aboodvideo_csrf';
    const csrf = document.cookie.split(';').map(x => x.trim()).find(x => x.startsWith(cookie + '='))?.slice(cookie.length + 1) || '';
    button.disabled = true;
    try {
      const r = await fetch('/api/v1/admin/branding', {method:'PUT', credentials:'same-origin',
        headers:{'Content-Type':'application/json','X-CSRF-Token':csrf},
        body:JSON.stringify({name:input.value.trim(), accent:selected})});
      if (!r.ok) throw new Error();
      const data = await r.json();
      apply(data.name);
      accent(data.accent);
      input.value = data.name;
      status.textContent = 'تم حفظ هوية المنصة.';
    } catch (_) { status.textContent = 'تعذر حفظ الهوية. تحقق من القيم وجلسة الإدارة.'; }
    finally { button.disabled = false; }
  });
})();
