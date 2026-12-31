(() => {
  const color = document.getElementById('embed-default-color');
  if (!color) return;
  const picker = document.getElementById('embed-default-color-picker');
  const watermark = document.getElementById('embed-default-watermark');
  const count = document.getElementById('watermark-count');
  const useBrand = document.getElementById('watermark-use-brand');
  const preview = document.getElementById('player-preview');
  const swatches = [...document.querySelectorAll('[data-player-color]')];
  function sync() {
    const valid = /^#[0-9a-f]{6}$/i.test(color.value);
    color.setAttribute('aria-invalid', String(!valid));
    if (valid) {
      picker.value = color.value;
      preview.style.setProperty('--preview-color', color.value);
    }
    document.getElementById('preview-watermark').textContent = watermark.value;
    if (count) count.textContent = `${watermark.value.length} / 40`;
    swatches.forEach(button => button.setAttribute('aria-pressed', String(button.dataset.playerColor === color.value.toLowerCase())));
  }
  swatches.forEach(button => button.addEventListener('click', () => {
    color.value = button.dataset.playerColor;
    color.dispatchEvent(new Event('input', {bubbles:true}));
  }));
  document.addEventListener('player-settings-sync', sync);
  color.addEventListener('input', sync);
  picker.addEventListener('input', sync);
  watermark.addEventListener('input', sync);
  useBrand?.addEventListener('click', async () => {
    useBrand.disabled = true;
    const help = document.getElementById('watermark-help');
    try {
      const response = await fetch('/api/v1/branding', {cache:'no-store'});
      if (!response.ok) throw new Error();
      const data = await response.json();
      watermark.value = String(data.name || '').slice(0, 40);
      watermark.dispatchEvent(new Event('input', {bubbles:true}));
      help.textContent = 'تم وضع اسم المنصة. احفظ التغييرات لتطبيقه.';
    } catch (_) {
      help.textContent = 'تعذر تحميل اسم المنصة.';
    } finally { useBrand.disabled = false; }
  });
  sync();
})();
