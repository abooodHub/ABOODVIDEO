async function loadJobs(id) {
        const box = document.getElementById('detail-jobs-list');
        try {
            const res = await fetch(`/api/v1/admin/transcodes?video_id=${encodeURIComponent(id)}&limit=10`, { credentials: 'include', cache: 'no-store' });
            if (!res.ok) throw new Error();
            const data = await res.json();
            const jobs = data.items || [];
            if (!jobs.length) {
                box.replaceChildren(el('div', window.AVi18n.t('لا توجد وظائف معالجة مسجلة لهذا الفيديو.'), ['empty-hint-sm']));
                return;
            }
            box.replaceChildren(...jobs.map(j => {
                const item = el('div', '', ['job-item']);
                const header = el('div', '', ['job-item-header']);
                header.append(
                    el('span', statusLabels[j.status] || j.status, ['badge', `status-${String(j.status).toLowerCase()}`]),
                    el('span', window.AVi18n.tpl`المحاولة ${j.attempt}/${j.max_attempts}`, ['badge', 'badge-muted']),
                    el('span', j.id, ['job-item-id']),
                );
                const meta = el('div',
                    window.AVi18n.tpl`بدأت: ${fmtDate(j.started_at)} · اكتملت: ${fmtDate(j.completed_at)} · العامل: ${j.worker_id || '—'}` +
                    (j.current_rendition ? window.AVi18n.tpl` · الجودة: ${j.current_rendition}` : '') +
                    (j.ffmpeg_fps ? ` · ${Math.round(j.ffmpeg_fps)} FPS` : ''), ['job-item-meta']);
                item.append(header, meta);
                if (window.AVi18n.t(j.error_message)) item.appendChild(el('div', window.AVi18n.t(j.error_message), ['job-error']));
                return item;
            }));
        } catch (_) {
            box.replaceChildren(el('div', window.AVi18n.t('تعذر تحميل سجل المعالجة.'), ['empty-hint-sm']));
        }
    }

    function getCsrf() {
        for (const c of document.cookie.split(';')) {
            const [k, v] = c.trim().split('=');
            if (k === (document.body.dataset.csrfCookieName || 'aboodvideo_csrf')) return v;
        }
        return '';
    }

    function feedbackMessage(message, isError = false) {
        feedback.textContent = message;
        feedback.classList.remove('hidden');
        feedback.classList.toggle('is-error', !!isError);
        window.clearTimeout(feedbackMessage._t);
        feedbackMessage._t = window.setTimeout(() => feedback.classList.add('hidden'), 5000);
    }

    loadAll();
