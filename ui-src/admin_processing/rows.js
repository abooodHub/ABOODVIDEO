function renderJobRow(job) {
        const status = (job.status || 'UNKNOWN').toUpperCase();
        const progress = Number(job.progress_percent) || 0;
        const boundedProgress = Math.max(0, Math.min(100, Math.round(progress)));

        // Rendition label
        const renditionLabel = job.current_rendition === '2160p' ? '4K · 2160p' : (job.current_rendition || '—');

        // Telemetry
        const speed = job.ffmpeg_speed ? `${Number(job.ffmpeg_speed).toFixed(2)}x` : '—';
        const fps = job.ffmpeg_fps ? `${Math.round(job.ffmpeg_fps)} FPS` : '—';
        const eta = job.eta_seconds != null ? (UI.formatEta ? UI.formatEta(job.eta_seconds) : window.AVi18n.tpl`${Math.round(job.eta_seconds / 60)} د`) : '—';
        const worker = job.worker_id ? `<span class="font-mono text-xs dir-ltr">${esc(job.worker_id)}</span>` : '—';
        const attempt = `<span class="dir-ltr font-mono text-number">${job.attempt} / ${job.max_attempts}</span>`;

        // 1. Status Badge
        let statusBadge = '';
        if (status === 'PROCESSING' || status === 'PROBING' || status === 'VERIFYING') {
            statusBadge = `
                <span class="status-badge status-processing text-xs">
                    <span class="badge-dot"></span>
                    <span>${status === 'VERIFYING' ? window.AVi18n.t('قيد التحقق') : status === 'PROBING' ? window.AVi18n.t('فحص المصدر') : window.AVi18n.t('قيد المعالجة')}</span>
                </span>`;
        } else if (status === 'QUEUED') {
            statusBadge = window.AVi18n.tpl`
                <span class="status-badge status-queued text-xs">
                    <span class="badge-dot"></span>
                    <span>في الانتظار</span>
                </span>`;
        } else if (status === 'COMPLETED') {
            statusBadge = window.AVi18n.tpl`
                <span class="status-badge status-ready text-xs">
                    <span class="badge-dot"></span>
                    <span>مكتمل</span>
                </span>`;
        } else if (status === 'FAILED') {
            statusBadge = window.AVi18n.tpl`
                <span class="status-badge status-failed text-xs">
                    <span class="badge-dot"></span>
                    <span>فشل</span>
                </span>`;
        } else if (status === 'CANCELLED') {
            statusBadge = window.AVi18n.tpl`
                <span class="status-badge status-warning text-xs">
                    <span class="badge-dot"></span>
                    <span>ملغى</span>
                </span>`;
        } else {
            statusBadge = `<span class="status-badge status-queued text-xs">${esc(status)}</span>`;
        }

        // 2. Progress / Diagnostic Cell
        let progressCellContent = '';
        if (status === 'PROCESSING' || status === 'PROBING' || status === 'VERIFYING') {
            progressCellContent = `
                <div class="job-progress-cell">
                    <div class="job-progress-header">
                        <span class="font-mono text-number dir-ltr">${boundedProgress}٪</span>
                        <span class="text-xs text-secondary font-mono">${esc(renditionLabel)}</span>
                    </div>
                    <div class="job-progress-bar" role="progressbar" aria-label="${window.AVi18n.t('التقدم')}" aria-valuemin="0" aria-valuemax="100" aria-valuenow="${boundedProgress}">
                        <svg class="job-progress-svg" viewBox="0 0 100 6" preserveAspectRatio="none"><rect x="0" y="0" width="${boundedProgress}" height="6" rx="3"></rect></svg>
                    </div>
                </div>`;
        } else if (status === 'FAILED') {
            // Clean Arabic explanation without raw backend/FFmpeg error in table!
            const friendlyReason = UI.translateErrorCode ? UI.translateErrorCode(job.error_code) : window.AVi18n.t('انقطع عامل المعالجة أو أعيد تشغيل الخادم قبل اكتمال العملية.');
            progressCellContent = window.AVi18n.tpl`
                <div class="job-failed-summary">
                    <span class="job-failed-text">${esc(friendlyReason)}</span>
                    <button type="button" class="btn-view-diag-link" data-action="view-diag" data-id="${esc(job.id)}">
                        <span>عرض التفاصيل والتشخيص ←</span>
                    </button>
                </div>`;
        } else if (status === 'COMPLETED') {
            progressCellContent = window.AVi18n.tpl`
                <div class="job-progress-cell">
                    <div class="job-progress-header">
                        <span class="font-mono text-success">100٪</span>
                        <span class="text-xs text-muted">جميع الجودات جاهزة</span>
                    </div>
                    <div class="job-progress-bar">
                        <svg class="job-progress-svg is-success" viewBox="0 0 100 6" preserveAspectRatio="none"><rect x="0" y="0" width="100" height="6" rx="3"></rect></svg>
                    </div>
                </div>`;
        } else {
            progressCellContent = `<span class="text-muted text-xs font-mono">${boundedProgress}٪</span>`;
        }

        // 3. Context Menu Actions (Canonical V3 Dropdown)
        const actionsMenu = renderContextMenu(job);
        const thumbSlot = job.has_poster
            ? `<div class="job-cell-thumb" data-poster="${esc(job.video_id)}"><svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><rect x="2" y="4" width="20" height="16" rx="2"/><path d="m10 9 5 3-5 3z"/></svg></div>`
            : `<div class="job-cell-thumb"><svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><rect x="2" y="4" width="20" height="16" rx="2"/><path d="m10 9 5 3-5 3z"/></svg></div>`;

        return `
            <tr data-job-id="${esc(job.id)}">
                <td>
                    <div class="job-video-cell">
                        ${thumbSlot}
                        <div class="job-cell-info">
                            <strong class="job-cell-title" title="${esc(job.video_title || window.AVi18n.t('فيديو'))}">${esc(job.video_title || window.AVi18n.t('فيديو'))}</strong>
                            <span class="job-cell-id">${esc(job.id.substring(0, 8))}...</span>
                        </div>
                    </div>
                </td>
                <td>${statusBadge}</td>
                <td>${progressCellContent}</td>
                <td class="font-mono text-xs">${esc(renditionLabel)}</td>
                <td class="font-mono text-xs dir-ltr">${speed} · ${fps}</td>
                <td class="text-xs">${eta}</td>
                <td>${worker}</td>
                <td>${attempt}</td>
                <td class="td-action">${actionsMenu}</td>
            </tr>`;
    }

    /* ------------------------------------------------------------
       6. Context-Sensitive Action Menu Generator
       ------------------------------------------------------------ */
