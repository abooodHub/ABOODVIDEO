async function loadSystemMetrics() {
    const showMetric = (valueId, meterId, value) => {
      const meter = $(meterId);
      if (value == null || !Number.isFinite(Number(value))) {
        setText(valueId, '—');
        meter.hidden = true;
        return;
      }
      const percent = Math.max(0, Math.min(100, Number(value)));
      setText(valueId, `${percent}%`);
      meter.value = percent;
      meter.hidden = false;
    };
    try {
      const response = await fetch('/api/v1/admin/dashboard/system', {credentials: 'include', cache: 'no-store'});
      if (!response.ok) throw new Error('Metrics unavailable');
      const data = await response.json();
      showMetric('dashCpu', 'dashCpuMeter', data.cpu_percent);
      showMetric('dashMemory', 'dashMemoryMeter', data.memory_percent);
      showMetric('dashIo', 'dashIoMeter', data.io_pressure?.full?.avg60 ?? null);
      const gpus = Array.isArray(data.gpus) ? data.gpus : [];
      setText('dashGpu', gpus.length ? gpus.map(gpu => `${gpu.name} · ${gpu.utilization_percent}%`).join('، ') : window.AVi18n.t('القراءة غير متاحة'));
      setText('dashGpuNote', gpus.length ? '' : window.AVi18n.t('لم تصل قراءة من بيئة التشغيل'));
    } catch (_) {
      showMetric('dashCpu', 'dashCpuMeter', null);
      showMetric('dashMemory', 'dashMemoryMeter', null);
      showMetric('dashIo', 'dashIoMeter', null);
      setText('dashGpu', window.AVi18n.t('القراءة غير متاحة'));
      setText('dashGpuNote', window.AVi18n.t('تعذر جلب قراءات الموارد'));
    }
  }

  const modes = document.querySelectorAll('.home-switch button');
  modes.forEach(button => button.addEventListener('click', () => {
    modes.forEach(mode => {
      mode.setAttribute('aria-pressed', String(mode === button));
      $(mode.getAttribute('aria-controls')).hidden = mode !== button;
    });
  }));
  const refresh = $('overviewRefresh');
  refresh.addEventListener('click', load);
