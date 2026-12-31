function renderSummary(data) {
    renderViews(data.daily);
    const videos = data.videos || {}, jobs = data.jobs || {}, storage = data.storage || {};
    setText('kpiLiveViewers', fmtNum(data.live_viewers));
    animateMetric('kpiVideosVal', videos.total, fmtNum);
    setText('kpiVideosSub', window.AVi18n.tpl`${fmtNum(videos.ready)} جاهز · ${fmtNum(videos.processing)} قيد العمل`);
    animateMetric('kpiStorageVal', storage.used_bytes, fmtBytes);
    const free = storage.free_bytes;
    const total = storage.total_bytes;
    const disk = $('diskUsage');
    disk.hidden = !(total > 0 && storage.used_bytes != null);
    if (!disk.hidden) disk.value = 100 * storage.used_bytes / total;
    setText('kpiStorageSub', free == null ? window.AVi18n.t('المساحة المتاحة غير متوفرة') : window.AVi18n.tpl`${fmtBytes(free)} متاح${total == null ? '' : window.AVi18n.tpl` من ${fmtBytes(total)}`}`);
    animateMetric('kpiProcessingVal', jobs.active_count, fmtNum);
    setText('kpiProcessingSub', window.AVi18n.tpl`${fmtNum(jobs.queued_count)} في الانتظار`);
    if ($('kpiFailedVal')) setText('kpiFailedVal', fmtNum(videos.failed));
    if ($('kpiFailedSub')) setText('kpiFailedSub', window.AVi18n.tpl`${fmtNum(videos.failed)} فيديو بحالة فشل`);
    ['kpiVideosVal','kpiStorageVal','kpiProcessingVal','kpiFailedVal'].forEach(id => $(id)?.classList.remove('is-loading'));
    document.querySelectorAll('[data-processing-badge]').forEach(badge => {
      const count = Number(jobs.active_count || 0);
      badge.textContent = String(count);
      badge.classList.toggle('hidden', count === 0);
    });
  }

  function renderServices(data) {
    const box = $('dashServices'); if (!box) return;
    const services = data.services || {};
    const entries = [
      [window.AVi18n.t('الواجهة'), services.api],
      [window.AVi18n.t('قاعدة البيانات'), services.database],
      ['Redis', services.redis],
      [window.AVi18n.t('التخزين'), services.storage || data.storage?.status],
      ...(transcodingEnabled ? [[window.AVi18n.t('عامل المعالجة'), services.worker]] : []),
    ];
    const statusInfo = (value) => {
      const raw = value && typeof value === 'object' ? value.status : value;
      const key = String(raw ?? '').toLowerCase();
      if (value === true || ['healthy','online','active','ready','up'].includes(key)) return [window.AVi18n.t('سليم'),'ok'];
      if (value === false || ['offline','down','error','unhealthy','failed','stale'].includes(key)) return [window.AVi18n.t('متعطل'),'fail'];
      if (['degraded','warning','unknown',''].includes(key)) return [window.AVi18n.t('غير مؤكد'),'warn'];
      return [String(raw), 'warn'];
    };
    const issues = entries.filter(([,value]) => statusInfo(value)[1] !== 'ok').length;
    const status = $('serviceSummary');
    status.classList.toggle('attention', issues > 0);
    status.textContent = issues ? window.AVi18n.t('خدمات تحتاج مراجعة') + ' · ' + issues : window.AVi18n.t('جميع الخدمات سليمة');
    box.innerHTML = entries.map(([label, value]) => {
      const [status, tone] = statusInfo(value);
      return `<span class="dash-service-chip status-${tone}"><i aria-hidden="true"></i><span>${esc(label)}</span><strong>${esc(status)}</strong></span>`;
    }).join('');

    setText('dashServicesUpdated', data.generated_at ? window.AVi18n.tpl`آخر تحديث ${relTime(data.generated_at)}` : window.AVi18n.t('قراءة مباشرة من الخادم'));
  }

  const diagnostics = $('system-diagnostics');
  let diagnosticsLoading = false;
  const healthLabel = (value) => ({ healthy:window.AVi18n.t('سليم'), unhealthy:window.AVi18n.t('متعطل'), degraded:window.AVi18n.t('يحتاج مراجعة'), ONLINE:window.AVi18n.t('يعمل'), online:window.AVi18n.t('يعمل'), stopped:window.AVi18n.t('متوقف'), OFFLINE:window.AVi18n.t('متوقف'), STALE:window.AVi18n.t('النبض متأخر'), error:window.AVi18n.t('تعذر الفحص') }[value] || value || window.AVi18n.t('غير متاح'));
  const secondsLabel = (value) => value == null ? window.AVi18n.t('غير متاح') : window.AVi18n.tpl`${fmtNum(value)} ثانية`;
  async function loadDiagnostics() {
    if (!diagnostics?.open || document.hidden || diagnosticsLoading) return;
    diagnosticsLoading = true;
    const refresh = $('dashDiagnosticsRefresh'), message = $('dashDiagnosticsStatus');
    refresh.disabled = true;
    diagnostics.setAttribute('aria-busy', 'true');
    message.textContent = window.AVi18n.t('جارٍ فحص تفاصيل التشغيل…');
    message.classList.remove('is-error');
    try {
      const responses = await Promise.allSettled((transcodingEnabled ? ['readiness','worker','reconciler'] : ['readiness']).map(async name => {
        const response = await fetch(`/api/v1/health/${name}`, { credentials:'include', cache:'no-store' });
        // A 503 body carries the stopped/degraded state needed for diagnostics.
        if (!response.ok && response.status !== 503) throw new Error(`HTTP ${response.status}`);
        return { okay:response.ok, data:await response.json() };
      }));
      const data = responses.map(result => result.status === 'fulfilled' ? result.value.data : {});
      const [overall, worker = {}, reconciler = {}] = data;
      const facts = [
        [window.AVi18n.t('صحة التطبيق'), healthLabel(overall.status)], [window.AVi18n.t('إصدار التطبيق'), overall.version || window.AVi18n.t('غير متاح')],
        [window.AVi18n.t('قاعدة البيانات'), healthLabel(overall.services?.database)], ['Redis', healthLabel(overall.services?.redis)],
        [window.AVi18n.t('التخزين'), healthLabel(overall.services?.storage)], [window.AVi18n.t('عامل المعالجة'), healthLabel(worker.worker_status || worker.status)],
        [window.AVi18n.t('مهام في الطابور'), fmtNum(worker.queue_depth)], [window.AVi18n.t('آخر نبض للعامل'), secondsLabel(worker.last_seen_seconds_ago)],
        [window.AVi18n.t('خدمة الصيانة'), healthLabel(reconciler.status)], [window.AVi18n.t('آخر نبض للصيانة'), secondsLabel(reconciler.last_seen_seconds_ago)],
      ];
      if (!transcodingEnabled) facts.splice(5, facts.length - 5, [window.AVi18n.t('نمط الرفع'), window.AVi18n.t('ملفات جاهزة — التحويل معطّل')]);
      $('dashDiagnosticsFacts').innerHTML = facts.map(([name,value]) => `<div class="dash-diagnostics-fact"><dt>${esc(name)}</dt><dd>${esc(value)}</dd></div>`).join('');
      const okay = responses.every(result => result.status === 'fulfilled' && result.value.okay)
        && overall.status === 'healthy' && (!transcodingEnabled || (worker.worker_status === 'ONLINE' && reconciler.status === 'online'));
      message.textContent = okay ? window.AVi18n.t('الخدمات تعمل — تم تحديث الفحص الآن.') : window.AVi18n.t('توجد خدمة متوقفة أو تعذر فحصها. راجع التفاصيل أدناه.');
      message.classList.toggle('is-error', !okay);
    } catch (_) {
      message.textContent = window.AVi18n.t('تعذر تحميل التشخيص. أعد تحديث الفحص.');
      message.classList.add('is-error');
    } finally {
      diagnosticsLoading = false;
      refresh.disabled = false;
      diagnostics.removeAttribute('aria-busy');
    }
  }
  if (diagnostics) {
    diagnostics.addEventListener('toggle', () => { if (diagnostics.open) loadDiagnostics(); });
    $('dashDiagnosticsRefresh').addEventListener('click', loadDiagnostics);
    const openDiagnosticsFromLink = () => {
      if (window.location.hash !== '#system-diagnostics') return;
      diagnostics.open = true;
      requestAnimationFrame(() => diagnostics.scrollIntoView({ block:'start' }));
    };
    window.addEventListener('hashchange', openDiagnosticsFromLink);
    openDiagnosticsFromLink();
    window.setInterval(loadDiagnostics, REFRESH_MS);
  }
