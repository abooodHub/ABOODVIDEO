function renderContextMenu(job) {
        const status = (job.status || '').toUpperCase();
        let itemsHtml = '';

        if (status === 'PROCESSING' || status === 'PROBING') {
            itemsHtml += window.AVi18n.tpl`
                <button type="button" class="dropdown-item" data-action="view-diag" data-id="${esc(job.id)}">
                    <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="12" cy="12" r="10"/><line x1="12" y1="16" x2="12" y2="12"/><line x1="12" y1="8" x2="12.01" y2="8"/></svg>
                    <span>عرض التفاصيل</span>
                </button>
                <div class="dropdown-divider"></div>
                <button type="button" class="dropdown-item is-danger" data-action="cancel-job" data-id="${esc(job.id)}">
                    <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="12" cy="12" r="10"/><line x1="15" y1="9" x2="9" y2="15"/><line x1="9" y1="9" x2="15" y2="15"/></svg>
                    <span>إلغاء المعالجة</span>
                </button>`;
        } else if (status === 'FAILED') {
            const regenAttr = job.regenerate_renditions && job.regenerate_renditions.length ? `data-regenerate="${esc(job.regenerate_renditions.join(','))}"` : '';
            itemsHtml += window.AVi18n.tpl`
                <button type="button" class="dropdown-item" data-action="retry-job" data-id="${esc(job.id)}" ${regenAttr}>
                    <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M21 2v6h-6M3 12a9 9 0 0 1 15-6.7L21 8M3 22v-6h6M21 12a9 9 0 0 1-15 6.7L3 16"/></svg>
                    <span>إعادة المحاولة</span>
                </button>
                <button type="button" class="dropdown-item" data-action="view-diag" data-id="${esc(job.id)}">
                    <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="12" cy="12" r="10"/><line x1="12" y1="16" x2="12" y2="12"/><line x1="12" y1="8" x2="12.01" y2="8"/></svg>
                    <span>التشخيص الفني</span>
                </button>
                <button type="button" class="dropdown-item" data-action="view-log" data-id="${esc(job.id)}">
                    <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/><polyline points="14 2 14 8 20 8"/></svg>
                    <span>عرض السجل</span>
                </button>`;
        } else if (status === 'QUEUED') {
            itemsHtml += window.AVi18n.tpl`
                <button type="button" class="dropdown-item" data-action="priority-job" data-id="${esc(job.id)}" data-priority="${esc(job.priority)}">
                    <span>تعديل أولوية المهمة</span>
                </button>
                <button type="button" class="dropdown-item is-danger" data-action="cancel-job" data-id="${esc(job.id)}">
                    <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="12" cy="12" r="10"/><line x1="15" y1="9" x2="9" y2="15"/><line x1="9" y1="9" x2="15" y2="15"/></svg>
                    <span>إلغاء من الطابور</span>
                </button>`;
        } else if (status === 'COMPLETED') {
            itemsHtml += window.AVi18n.tpl`
                <a href="/admin/videos/detail?v=${esc(job.video_id)}" class="dropdown-item">
                    <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><polygon points="5 3 19 12 5 21 5 3"/></svg>
                    <span>عرض الفيديو</span>
                </a>
                <button type="button" class="dropdown-item" data-action="view-diag" data-id="${esc(job.id)}">
                    <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="12" cy="12" r="10"/><line x1="12" y1="16" x2="12" y2="12"/><line x1="12" y1="8" x2="12.01" y2="8"/></svg>
                    <span>تفاصيل المهمة</span>
                </button>`;
        } else if (status === 'CANCELLED') {
            itemsHtml += window.AVi18n.tpl`
                <button type="button" class="dropdown-item" data-action="retry-job" data-id="${esc(job.id)}">
                    <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M21 2v6h-6M3 12a9 9 0 0 1 15-6.7L21 8M3 22v-6h6M21 12a9 9 0 0 1-15 6.7L3 16"/></svg>
                    <span>إعادة المحاولة</span>
                </button>
                <button type="button" class="dropdown-item" data-action="view-diag" data-id="${esc(job.id)}">
                    <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="12" cy="12" r="10"/><line x1="12" y1="16" x2="12" y2="12"/><line x1="12" y1="8" x2="12.01" y2="8"/></svg>
                    <span>عرض التفاصيل</span>
                </button>`;
        }

        return window.AVi18n.tpl`
            <div class="dropdown">
                <button type="button" class="btn btn-icon btn-ghost dropdown-trigger" data-dropdown-toggle aria-haspopup="true" aria-expanded="false" title="إجراءات">
                    <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="12" cy="12" r="1.5"/><circle cx="19" cy="12" r="1.5"/><circle cx="5" cy="12" r="1.5"/></svg>
                </button>
                <div class="dropdown-menu">
                    ${itemsHtml}
                </div>
            </div>`;
    }

    /* ------------------------------------------------------------
       7. Job Actions: Cancel & Retry
       ------------------------------------------------------------ */
