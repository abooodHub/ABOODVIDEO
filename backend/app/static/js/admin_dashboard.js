// Generated from Platform/ui-src/admin_dashboard by tools/build_ui.cjs
window.AVi18n ||= {t: value => value, tpl: (parts, ...values) => parts.reduce((out, part, i) => out + part + (i < values.length ? values[i] : ''), '')};
/* Admin dashboard: compact, read-only view of the existing aggregate API. */
document.addEventListener('DOMContentLoaded', () => {
  'use strict';
  const transcodingEnabled = document.body.dataset.serverTranscoding !== 'false';
  const API_URL = '/api/v1/admin/dashboard';
  const LIVE_API_URL = '/api/v1/admin/dashboard/live';
  const REFRESH_MS = 15000;
  const LIVE_REFRESH_MS = 1500;
  const $ = (id) => document.getElementById(id);
  const esc = (value) => String(value ?? '').replace(/[&<>"']/g, ch => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[ch]));
  const icon = (name) => `<svg class="av-icon" aria-hidden="true"><use href="/static/icons.svg#${name}"></use></svg>`;
  const fmtNum = (value) => value == null || Number.isNaN(Number(value)) ? '—' : Number(value).toLocaleString('en-US');
  const fmtRate = (value) => {
    if (value == null || !Number.isFinite(Number(value)) || Number(value) < 0) return '—';
    const units = ['B/s','KB/s','MB/s','GB/s']; let amount = Number(value), index = 0;
    while (amount >= 1024 && index < units.length - 1) { amount /= 1024; index++; }
    return `${amount.toFixed(amount >= 100 || index === 0 ? 0 : 1)} ${units[index]}`;
  };
  const fmtBytes = (value) => {
    if (value == null || !Number.isFinite(Number(value)) || Number(value) < 0) return '—';
    const units = ['B','KB','MB','GB','TB']; let amount = Number(value), index = 0;
    while (amount >= 1024 && index < units.length - 1) { amount /= 1024; index++; }
    return `${amount.toFixed(amount >= 100 || index === 0 ? 0 : 1)} ${units[index]}`;
  };
  const fmtDuration = (seconds) => {
    if (!seconds || !Number.isFinite(Number(seconds)) || seconds <= 0) return '';
    const total = Math.round(Number(seconds)), hours = Math.floor(total / 3600), minutes = Math.floor((total % 3600) / 60), remainder = total % 60;
    return hours ? `${hours}:${String(minutes).padStart(2,'0')}:${String(remainder).padStart(2,'0')}` : `${minutes}:${String(remainder).padStart(2,'0')}`;
  };
  const shortDate = (value) => {
    const date = new Date(value || '');
    return Number.isNaN(date.getTime()) ? '—' : date.toLocaleDateString(document.documentElement.lang || 'ar', {day:'numeric',month:'short'});
  };
  const relTime = (value) => {
    const date = new Date(value || '');
    if (Number.isNaN(date.getTime())) return '—';
    const minutes = Math.max(0, Math.floor((Date.now() - date.getTime()) / 60000));
    if (minutes < 1) return window.AVi18n.t('الآن');
    if (minutes < 60) return window.AVi18n.tpl`منذ ${minutes} د`;
    const hours = Math.floor(minutes / 60);
    if (hours < 24) return window.AVi18n.tpl`منذ ${hours} س`;
    return shortDate(value);
  };
  const setText = (id, value) => { if ($(id)) $(id).textContent = value; };
  const statusLabel = (status) => ({READY:window.AVi18n.t('جاهز'),PROCESSING:window.AVi18n.t('قيد المعالجة'),PROBING:window.AVi18n.t('فحص الملف'),VERIFYING:window.AVi18n.t('التحقق'),QUEUED:window.AVi18n.t('في الانتظار'),UPLOADING:window.AVi18n.t('جارٍ الرفع'),UPLOADED:window.AVi18n.t('في الانتظار'),FAILED:window.AVi18n.t('فشل'),CANCELLED:window.AVi18n.t('ملغي')}[status] || status || '—');

function animateMetric(id, value, formatter) {
    const el = $(id); if (!el) return;
    if (value == null || value === '') { el.textContent = '—'; return; }
    const target = Number(value);
    if (!Number.isFinite(target)) { el.textContent = '—'; return; }
    const previous = Number(el.dataset.metricValue || 0);
    el.dataset.metricValue = String(target);
    const reducedMotion = window.matchMedia?.('(prefers-reduced-motion: reduce)').matches;
    if (reducedMotion || previous === target) { el.textContent = formatter(target); return; }
    const start = performance.now(), duration = 620;
    const tick = (now) => {
      const progress = Math.min(1, (now - start) / duration);
      const eased = 1 - Math.pow(1 - progress, 3);
      el.textContent = formatter(previous + (target - previous) * eased);
      if (progress < 1) requestAnimationFrame(tick);
    };
    requestAnimationFrame(tick);
    el.classList.remove('metric-updated');
    requestAnimationFrame(() => el.classList.add('metric-updated'));
  }

  function renderViews(rows) {
    const select = $('viewPeriod');
    if (!select) return;
    function draw() {
      const days = (rows || []).slice(-Number(select.value));
      const max = Math.max(1, ...days.map(day => day.plays));
      $('periodTotal').textContent = days.length ? fmtNum(days.reduce((sum,d) => sum + d.plays, 0)) : '—';
      $('periodStart').textContent = days[0]?.date || '';
      $('periodEnd').textContent = days.at(-1)?.date || '';
      const peak = days.find(day => day.plays === max);
      const peakLabel = peak ? window.AVi18n.t('أعلى يوم') + ' · ' + shortDate(peak.date) + ' · ' + fmtNum(max) : '';
      setText('viewDay', peakLabel);
      const chart = $('audienceChart');
      chart.replaceChildren();
      chart.classList.toggle('chart-empty', !days.some(day => day.plays > 0));
      if (!days.some(day => day.plays > 0)) {
        chart.textContent = window.AVi18n.t('لا توجد بيانات للفترة المحددة');
        return;
      }
      const ns = 'http://www.w3.org/2000/svg';
      const svg = document.createElementNS(ns, 'svg');
      svg.setAttribute('viewBox', '0 0 800 160');
      svg.setAttribute('preserveAspectRatio', 'none');
      svg.setAttribute('aria-hidden', 'true');
      const points = days.map((day, index) => [
        days.length === 1 ? 400 : 8 + 784 * index / (days.length - 1),
        150 - 138 * Math.max(0, day.plays) / max
      ]);
      const line = points.map(([x,y], index) => (index ? 'L' : 'M') + x + ' ' + y).join(' ');
      const defs = document.createElementNS(ns, 'defs');
      const gradient = document.createElementNS(ns, 'linearGradient');
      gradient.id = 'audienceFill'; gradient.setAttribute('x1','0'); gradient.setAttribute('x2','0');
      gradient.setAttribute('y1','0'); gradient.setAttribute('y2','1');
      for (const [offset, opacity] of [['0%','.32'],['100%','.015']]) {
        const stop = document.createElementNS(ns, 'stop');
        stop.setAttribute('offset',offset); stop.setAttribute('stop-color','#4cddc9'); stop.setAttribute('stop-opacity',opacity);
        gradient.append(stop);
      }
      defs.append(gradient); svg.append(defs);
      const area = document.createElementNS(ns, 'path');
      area.setAttribute('d', line + ' L' + points.at(-1)[0] + ' 160 L' + points[0][0] + ' 160 Z');
      area.setAttribute('fill', 'url(#audienceFill)'); svg.append(area);
      const stroke = document.createElementNS(ns, 'path');
      stroke.setAttribute('d', line); stroke.setAttribute('fill','none');
      stroke.setAttribute('stroke','#4cddc9'); stroke.setAttribute('stroke-width','2.5');
      stroke.setAttribute('vector-effect','non-scaling-stroke'); stroke.setAttribute('pathLength','1');
      stroke.setAttribute('class','audience-line'); svg.append(stroke); chart.append(svg);
      days.forEach((day, index) => {
        const [x,y] = points[index];
        const dot = document.createElement('button');
        const label = shortDate(day.date) + ' · ' + fmtNum(day.plays);
        dot.type = 'button'; dot.className = 'audience-point';
        dot.style.left = x / 8 + '%'; dot.style.top = y / 1.6 + '%';
        dot.setAttribute('aria-label',label); dot.title = label;
        dot.onpointerenter = dot.onfocus = () => setText('viewDay',label);
        dot.onpointerleave = dot.onblur = () => setText('viewDay',peakLabel);
        chart.append(dot);
      });
    }
    select.onchange = draw;
    draw();
  }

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

function renderAttention(data) {
    const box = $('dashAttention'); if (!box) return;
    const entries = [];
    const failed = Number(data.videos?.failed || 0);
    if (failed) entries.push(window.AVi18n.tpl`<a href="/admin/videos"><span>محتوى تعذرت معالجته</span><strong>${esc(fmtNum(failed))}</strong></a>`);
    const queued = Number(data.jobs?.queued_count || 0);
    if (queued) entries.push(window.AVi18n.tpl`<a href="/admin/processing"><span>مهام في الانتظار</span><strong>${esc(fmtNum(queued))}</strong></a>`);
    if (Number(data.storage?.used_percentage || 0) >= 85) entries.push(window.AVi18n.t('<a href="/admin/storage"><span>راجع المساحة المتاحة</span><span>التخزين ←</span></a>'));
    const degraded = Object.values(data.services || {}).some(value => {
      const status = String(value && typeof value === 'object' ? value.status : value).toLowerCase();
      return value === false || ['down','error','unhealthy','degraded','offline','stale'].includes(status);
    });
    if (degraded) entries.push(window.AVi18n.t('<p>إحدى الخدمات تحتاج مراجعة؛ حالتها ظاهرة في ملخص الخدمات أعلاه.</p>'));
    box.innerHTML = entries.length ? entries.join('') : window.AVi18n.t('<p>لا توجد تنبيهات في ملخص المكتبة الحالي.</p>');
  }

  let renderedVideos;
  function renderVideos(data) {
    const box = $('dashLatestVideos'); if (!box) return;
    const items = Array.isArray(data.latest_videos) ? data.latest_videos : [];
    const signature = JSON.stringify(items.slice(0, 3));
    if (signature === renderedVideos && box.querySelectorAll('img').length === Math.min(items.length, 3) && items.length) return;
    renderedVideos = signature;
    if (!items.length) {
      box.innerHTML = window.AVi18n.tpl`<div class="dash-empty">${icon('video')}<span class="dash-empty-title">لا توجد فيديوهات</span><span class="dash-empty-desc">ارفع فيديو ليظهر هنا.</span></div>`;
      return;
    }
    box.innerHTML = items.slice(0, 3).map(video => {
      const id = encodeURIComponent(String(video.id || ''));
      const href = `/admin/videos/detail?v=${id}`;
      const details = [video.quality_summary || video.quality, fmtDuration(video.duration_seconds), video.size_bytes != null ? fmtBytes(video.size_bytes) : '', shortDate(video.created_at)].filter(Boolean);
      return window.AVi18n.tpl`<article class="dash-video-row">
        <a class="dash-video-thumb" href="${esc(href)}" data-poster="${esc(id)}" aria-label="فتح ${esc(video.title)}">${icon('video')}</a>
        <div class="dash-video-info"><a class="dash-video-title" dir="auto" href="${esc(href)}" title="${esc(video.title)}"><bdi>${esc(video.title)}</bdi></a><div class="dash-video-meta">${details.map((item,index)=>`${index?'<span aria-hidden="true">·</span>':''}<span>${esc(item)}</span>`).join('')}</div></div>
        <span class="dash-video-state">${esc(statusLabel(video.status))}</span>
      </article>`;
    }).join('');
    box.querySelectorAll('[data-poster]').forEach(slot => {
      const image = new Image(); image.alt = ''; image.decoding = 'async';
      image.onload = () => slot.replaceChildren(image);
      image.src = `/api/v1/admin/videos/${slot.dataset.poster}/poster`;
    });
  }

  function renderQueue(data) {
    const box = $('dashQueue'); if (!box) return;
    const jobs = Array.isArray(data.jobs?.items) ? data.jobs.items : [];
    if (!jobs.length) {
      box.innerHTML = window.AVi18n.tpl`<div class="dash-empty">${icon('clock')}<span class="dash-empty-title">لا توجد مهام معالجة</span></div>`;
      return;
    }
    box.innerHTML = jobs.slice(0, 3).map(job => {
      const percent = Math.max(0, Math.min(100, Math.round(Number(job.progress_percent || 0))));
      const meta = [job.current_rendition, job.ffmpeg_fps ? `${Math.round(job.ffmpeg_fps)} FPS` : '', job.ffmpeg_speed ? `${Number(job.ffmpeg_speed).toFixed(2)}x` : '', job.eta_seconds ? window.AVi18n.tpl`متبقي ${fmtDuration(job.eta_seconds)}` : ''].filter(Boolean);
      return window.AVi18n.tpl`<article class="dash-queue-item"><div class="dash-queue-top"><span class="dash-queue-icon">${icon('processing')}</span><div class="dash-queue-info"><div class="dash-queue-title" dir="auto"><bdi>${esc(job.video_title || window.AVi18n.t('مهمة معالجة'))}</bdi></div><div class="dash-queue-stage"><span>${esc(statusLabel(job.status))}</span><span class="queue-pct" dir="ltr">${percent}%</span></div></div></div><div class="dash-queue-progress" role="progressbar" aria-valuemin="0" aria-valuemax="100" aria-valuenow="${percent}" aria-label="تقدم ${esc(job.video_title || window.AVi18n.t('المهمة'))}"><span style="--progress:${percent}%"></span></div>${meta.length ? `<div class="dash-queue-meta">${meta.map(v=>`<span dir="auto">${esc(v)}</span>`).join(' · ')}</div>` : ''}</article>`;
    }).join('');
  }

  function renderActivity(data) {
    const box = $('dashActivity'); if (!box) return;
    const items = Array.isArray(data.activity) ? data.activity : [];
    if (!items.length) {
      box.innerHTML = window.AVi18n.tpl`<li class="dash-empty">${icon('clock')}<span class="dash-empty-title">لا يوجد نشاط حديث</span></li>`;
      return;
    }
    const icons = {upload:'upload',processing:'check',failed:'alert',share:'shares',delete:'trash',edit:'settings',key:'key',subtitle:'video'};
    box.innerHTML = items.slice(0, 3).map(item => `<li class="dash-feed-item"><span class="dash-feed-icon">${icon(icons[item.type] || 'processing')}</span><div class="dash-feed-texts"><span class="dash-feed-text">${esc(item.text)}</span><time class="dash-feed-time" datetime="${esc(item.at || '')}">${esc(relTime(item.at))}</time></div></li>`).join('');
  }

  function renderNotifications(data) {
    const list = $('dashNotifList'), badge = $('dashNotifBadge'); if (!list) return;
    const alerts = (data.alerts || []).map(text => ({text, at: data.generated_at}));
    const items = [...alerts, ...(Array.isArray(data.activity) ? data.activity : [])].slice(0, 5);
    const cutoff = Date.now() - 86400000;
    const fresh = alerts.length + (data.activity || []).filter(item => item.at && new Date(item.at).getTime() >= cutoff).length;
    if (badge) { badge.textContent = fresh > 9 ? '9+' : String(fresh); badge.classList.toggle('hidden', !fresh); }
    list.innerHTML = items.length ? items.map(item => `<div class="dash-notif-item" role="menuitem">${icon('processing')}<div class="dash-feed-texts"><span class="dash-feed-text">${esc(item.text)}</span><time class="dash-feed-time">${esc(relTime(item.at))}</time></div></div>`).join('') : window.AVi18n.t('<div class="dash-notif-empty">لا إشعارات جديدة</div>');
  }

  function renderError() {
    setText('serviceSummary', window.AVi18n.t('تعذر التحقق من الخدمات'));
    $('serviceSummary').classList.add('attention');
    renderViews([]);
    setText('kpiLiveViewers', '—');
    $('diskUsage').hidden = true;
    renderedVideos = null;
    const message = window.AVi18n.tpl`<div class="dash-error" role="alert">${icon('alert')}<span>تعذر تحميل البيانات. ستتم المحاولة مجدداً تلقائياً.</span></div>`;
    ['dashLatestVideos','dashQueue','dashActivity','dashAttention'].forEach(id => { if ($(id)) $(id).innerHTML = message; });
    ['kpiVideosVal','kpiStorageVal','kpiProcessingVal','kpiFailedVal'].forEach(id => { setText(id,'—'); $(id)?.classList.remove('is-loading'); });
    ['kpiVideosSub','kpiStorageSub','kpiProcessingSub','kpiFailedSub'].forEach(id => setText(id,window.AVi18n.t('غير متاح مؤقتاً')));
    if ($('dashServices')) $('dashServices').innerHTML = window.AVi18n.t('<span class="dash-service-error">تعذر قراءة حالة الخدمات</span>');
  }

  const notifButton = $('dashNotifBtn'), notifMenu = $('dashNotifMenu');
  if (notifButton && notifMenu) {
    const closeMenu = () => { notifMenu.classList.add('hidden'); notifButton.setAttribute('aria-expanded','false'); };
    notifButton.addEventListener('click', event => { event.stopPropagation(); const open = notifMenu.classList.toggle('hidden'); notifButton.setAttribute('aria-expanded',String(!open)); });
    document.addEventListener('click', event => { if (!notifMenu.classList.contains('hidden') && !event.target.closest('#dashNotif')) closeMenu(); });
    document.addEventListener('keydown', event => { if (event.key === 'Escape' && !notifMenu.classList.contains('hidden')) { closeMenu(); notifButton.focus(); } });
  }

  const tabs = [
    { button: $('dashTabRecent'), panel: $('dashRecentPanel') },
    { button: $('dashTabQueue'), panel: $('dashQueuePanel') },
  ].filter(item => item.button && item.panel);

function selectTab(index, focus = false) {
    tabs.forEach((item, i) => {
      const active = i === index;
      item.button.classList.toggle('is-active', active);
      item.button.setAttribute('aria-selected', String(active));
      item.button.tabIndex = active ? 0 : -1;
      item.panel.hidden = !active;
    });
    if (focus) tabs[index]?.button.focus();
  }
  tabs.forEach((item, index) => {
    item.button.addEventListener('click', () => selectTab(index));
    item.button.addEventListener('keydown', event => {
      if (!['ArrowLeft','ArrowRight','Home','End'].includes(event.key)) return;
      event.preventDefault();
      const next = event.key === 'Home' ? 0 : event.key === 'End' ? tabs.length - 1 : event.key === 'ArrowRight' ? (index + 1) % tabs.length : (index - 1 + tabs.length) % tabs.length;
      selectTab(next, true);
    });
  });

  // Keep real samples for one minute. Scale the time axis to the observed interval.
  const traffic = [];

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

async function load() {
    if (document.hidden || refresh.disabled) return;
    refresh.disabled = true;
    refresh.setAttribute('aria-busy', 'true');
    loadSystemMetrics();
    try {
      const response = await fetch(API_URL,{credentials:'include',cache:'no-store'});
      if (!response.ok) throw new Error(`HTTP ${response.status}`);
      const data = await response.json();
      renderSummary(data); renderServices(data); renderAttention(data); renderVideos(data); renderQueue(data); renderActivity(data); renderNotifications(data);
      const stamp = new Date(data.generated_at || Date.now());
      setText('overviewStamp', window.AVi18n.t('آخر تحديث') + ' · ' + stamp.toLocaleTimeString('ar-SA', {hour:'2-digit',minute:'2-digit',second:'2-digit'}));
    } catch (error) {
      setText('overviewStamp', window.AVi18n.t('تعذر التحديث، حاول مرة أخرى'));
      renderError(); console.warn('[Dashboard] refresh failed:', error);
    } finally {
      refresh.disabled = false;
      refresh.removeAttribute('aria-busy');
    }
  }
  load(); window.setInterval(load, REFRESH_MS);
  loadLiveNetwork(); window.setInterval(loadLiveNetwork, LIVE_REFRESH_MS);


});

