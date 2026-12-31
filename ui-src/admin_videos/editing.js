function openDetailsModal(video) {
    const details = document.getElementById('details-content');
    const fields = [
        [window.AVi18n.t('المصدر'), video.source_filename], [window.AVi18n.t('الحجم'), formatBytes(video.source_size_bytes)],
        [window.AVi18n.t('الأبعاد'), video.source_resolution_width ? `${video.source_resolution_width}×${video.source_resolution_height}` : window.AVi18n.t('غير معروف')],
        [window.AVi18n.t('الكوديك'), video.source_codec || window.AVi18n.t('غير معروف')],
        [window.AVi18n.t('معدل البت'), video.source_bitrate ? `${Math.round(video.source_bitrate / 1000)} kbps` : window.AVi18n.t('غير معروف')],
        [window.AVi18n.t('المدة'), video.source_duration_seconds ? window.AVi18n.tpl`${Math.round(video.source_duration_seconds)} ثانية` : window.AVi18n.t('غير معروف')],
        [window.AVi18n.t('الحالة'), statusLabels[video.status] || video.status], [window.AVi18n.t('الظهور'), visibilityLabels[video.visibility]?.[0] || video.visibility],
        [window.AVi18n.t('المجلد'), video.category || '—'], [window.AVi18n.t('المسلسل'), video.series_name || '—'],
        [window.AVi18n.t('الموسم / الحلقة'), `${video.season_number || '—'} / ${video.episode_number || '—'}`],
        [window.AVi18n.t('المشاهدات'), video.view_count], [window.AVi18n.t('الترجمات'), video.subtitle_count],
        [window.AVi18n.t('رابط المشاركة'), video.share_id && !video.share_revoked ? `${window.location.origin}/watch/${video.share_id}` : window.AVi18n.t('غير متاح')],
    ];
    const grid = document.createElement('dl');
    grid.className = 'details-grid';
    for (const [label, value] of fields) grid.append(createElement('dt', label), createElement('dd', value));
    const renditions = createElement('h4', window.AVi18n.t('الجودات الجاهزة'));
    const list = document.createElement('ul');
    for (const rendition of video.available_renditions) {
        list.appendChild(createElement('li', `${rendition.quality === '2160p' ? '4K · ' : ''}${rendition.quality} · ${rendition.width}×${rendition.height} · ${rendition.codec} · ${rendition.bitrate ? Math.round(rendition.bitrate / 1000) + ' kbps' : window.AVi18n.t('معدل غير معروف')}`));
    }
    if (!video.available_renditions.length) list.appendChild(createElement('li', window.AVi18n.t('لم تُنشر جودات بعد')));
    details.replaceChildren(grid, renditions, list);
    document.getElementById('details-modal').classList.add('is-open');
}

/* ---------------- Edit modal ---------------- */

function openEditModal(vidId) {
    editingVideo = currentVideos.find(v => v.id === vidId);
    if (!editingVideo) return;
    document.getElementById('modal-title').value = editingVideo.title;
    document.getElementById('modal-category').value = editingVideo.category || '';
    document.getElementById('modal-series').value = editingVideo.series_name || '';
    document.getElementById('modal-season').value = editingVideo.season_number || '';
    document.getElementById('modal-episode').value = editingVideo.episode_number || '';
    document.getElementById('modal-visibility').value = editingVideo.visibility;

    toggleVisibilityBoxes(editingVideo.visibility);
    document.getElementById('modal-share-link').value = editingVideo.share_id
        ? `${window.location.origin}/watch/${editingVideo.share_id}` : '';

    document.getElementById('edit-modal').classList.add('is-open');
}

function closeEditModal() {
    document.getElementById('edit-modal').classList.remove('is-open');
    editingVideo = null;
}

function toggleVisibilityBoxes(vis) {
    document.getElementById('modal-password-box').classList.toggle('hidden', vis !== 'PASSWORD_PROTECTED');
    document.getElementById('modal-unlisted-box').classList.toggle('hidden', vis !== 'UNLISTED');
}

/* ---------------- Delete ---------------- */

async function deleteVideo(vidId) {
    const video = currentVideos.find(v => v.id === vidId);
    if (!video) return;
    pendingDeleteVideo = video;
    const isUploading = video.status === 'UPLOADING';
    document.getElementById('delete-modal-title').textContent = isUploading ? window.AVi18n.t('إلغاء الرفع وحذف الفيديو') : window.AVi18n.t('حذف الفيديو');
    document.getElementById('delete-modal-message').textContent = isUploading
        ? window.AVi18n.t('الرفع ما زال نشطاً. سيؤدي هذا الإجراء إلى إلغاء الرفع وتنظيف الملفات المؤقتة ثم حذف الفيديو.')
        : window.AVi18n.t('سيتم حذف الفيديو وملفاته المرتبطة نهائياً.');
    document.getElementById('btn-cancel-delete').textContent = isUploading ? window.AVi18n.t('احتفظ بالرفع') : window.AVi18n.t('إلغاء');
    document.getElementById('btn-confirm-delete').textContent = isUploading ? window.AVi18n.t('إلغاء الرفع وحذف') : window.AVi18n.t('حذف الفيديو');
    document.getElementById('delete-modal').classList.add('is-open');
}

function closeDeleteModal() {
    document.getElementById('delete-modal').classList.remove('is-open');
    pendingDeleteVideo = null;
}

async function confirmDeleteVideo() {
    if (!pendingDeleteVideo) return;
    const video = pendingDeleteVideo;
    const isUploading = video.status === 'UPLOADING';
    const button = document.getElementById('btn-confirm-delete');
    button.disabled = true;
    try {
        const res = await fetch(
            isUploading ? `/api/v1/admin/videos/${video.id}/cancel-and-delete` : `/api/v1/admin/videos/${video.id}`,
            { method: isUploading ? 'POST' : 'DELETE', credentials: 'include', headers: { 'X-CSRF-Token': getCsrfToken() } },
        );
        if (!res.ok) {
            const err = await res.json().catch(() => ({}));
            document.getElementById('delete-modal-message').textContent = window.AVi18n.t(err.detail) || window.AVi18n.t('تعذر إتمام العملية بأمان.');
            return;
        }
        closeDeleteModal();
        await loadVideos();
    } catch (_) {
        document.getElementById('delete-modal-message').textContent = window.AVi18n.t('تعذر الاتصال بالخادم. لم يتم حذف الفيديو.');
    } finally {
        button.disabled = false;
    }
}

/* ---------------- Transcode ---------------- */

async function triggerTranscode(vidId) {
    if (!await askConfirmation(window.AVi18n.t('هل ترغب في بدء تحويل هذا الفيديو لتقنية Adaptive HLS؟'))) return;
    try {
        const res = await fetch(`/api/v1/admin/videos/${vidId}/transcode`, {
            method: 'POST',
            credentials: 'include',
            headers: { 'X-CSRF-Token': getCsrfToken() }
        });
        if (res.ok) {
            window.location.href = '/admin/processing';
        } else {
            const err = await res.json();
            showLibraryMessage(window.AVi18n.t('تعذر بدء التحويل: ') + (window.AVi18n.t(err.detail) || window.AVi18n.t('خطأ غير معروف')), true);
        }
    } catch (e) {
        showLibraryMessage(window.AVi18n.t('خطأ في الاتصال أثناء بدء التحويل.'), true);
    }
}

/* ---------------- Subtitles modal ---------------- */
