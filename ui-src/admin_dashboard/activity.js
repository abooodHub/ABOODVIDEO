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
