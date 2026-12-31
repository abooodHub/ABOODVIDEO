function drawTraffic(now, upload, download) {
    traffic.push({at: now, upload, download});
    while (traffic[0].at < now - 60000) traffic.shift();
    const peak = Math.max(1, ...traffic.map(p => Math.max(p.upload, p.download)));
    const span = Math.max(1500, now - traffic[0].at);
    setText('trafficPeak', fmtRate(peak));
    setText('trafficSpan', new Intl.NumberFormat(document.documentElement.lang || 'ar', {
      style: 'unit', unit: 'second', unitDisplay: 'short'
    }).format(Math.round(span / 1000)));
    for (const [id, field] of [['trafficIn', 'upload'], ['trafficOut', 'download']]) {
      const points = traffic.map(p => [300 - (now - p.at) * 300 / span, 80 - p[field] * 75 / peak]);
      $(id).setAttribute('points', points.join(' '));
    }
  }

  let previousNetworkSample = null;
  let sampling = false;
  async function loadLiveNetwork() {
    if (document.hidden || sampling) return;
    sampling = true;
    try {
      const response = await fetch(LIVE_API_URL, { credentials: 'include', cache: 'no-store' });
      if (!response.ok) throw new Error(`HTTP ${response.status}`);
      const sample = await response.json();
      if (!sample.available) throw new Error('Network counters unavailable');
      const now = performance.now();
      if (previousNetworkSample && now - previousNetworkSample.at > 6000) {
        traffic.length = 0;
        previousNetworkSample = null;
      }
      if (previousNetworkSample) {
        const seconds = Math.max(0.25, (now - previousNetworkSample.at) / 1000);
        const upload = Math.max(0, Number(sample.received_bytes) - previousNetworkSample.received) / seconds;
        const download = Math.max(0, Number(sample.sent_bytes) - previousNetworkSample.sent) / seconds;
        drawTraffic(now, upload, download);
        setText('kpiNetworkUploadVal', fmtRate(upload));
        setText('kpiNetworkDownloadVal', fmtRate(download));
        [$('kpiNetworkUploadVal'), $('kpiNetworkDownloadVal')].forEach(el => {
          if (!el) return;
          el.classList.remove('metric-updated');
          requestAnimationFrame(() => el.classList.add('metric-updated'));
        });
        setText('kpiNetworkNote', window.AVi18n.t('مباشر · شبكة خادم المنصة'));
        $('kpiNetworkNote')?.classList.remove('is-error');
      }
      previousNetworkSample = { received: Number(sample.received_bytes), sent: Number(sample.sent_bytes), at: now };
    } catch (_) {
      setText('kpiNetworkNote', window.AVi18n.t('قياس السرعة غير متاح'));
      $('kpiNetworkNote')?.classList.add('is-error');
      for (const id of ['kpiNetworkUploadVal', 'kpiNetworkDownloadVal']) setText(id, '—');
      for (const id of ['trafficIn', 'trafficOut']) $(id).removeAttribute('points');
      setText('trafficPeak', '');
      setText('trafficSpan', '');
      traffic.length = 0;
      previousNetworkSample = null;
    } finally {
      sampling = false;
    }
  }
