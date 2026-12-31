async function openSubtitlesModal(vidId, vidTitle) {
    currentSubVideoId = vidId;
    document.getElementById('subs-modal-title').textContent = window.AVi18n.tpl`إدارة ترجمات: ${vidTitle}`;
    document.getElementById('subtitles-modal').classList.add('is-open');
    document.getElementById('subs-upload-form').reset();
    document.getElementById('subs-feedback').classList.add('hidden');
    await loadSubtitles(vidId);
}

function closeSubtitlesModal() {
    document.getElementById('subtitles-modal').classList.remove('is-open');
    currentSubVideoId = null;
}

async function loadSubtitles(vidId) {
    const listEl = document.getElementById('subs-list');
    showTextContainer(listEl, window.AVi18n.t('جاري التحميل...'));
    try {
        const res = await fetch(`/api/v1/admin/videos/${vidId}/subtitles`, { credentials: 'include' });
        if (!res.ok) {
            showTextContainer(listEl, window.AVi18n.t('فشل تحميل الترجمات'));
            return;
        }
        const subs = await res.json();
        if (subs.length === 0) {
            showTextContainer(listEl, window.AVi18n.t('لا توجد ملفات ترجمة مضافة لهذا الفيديو.'));
            return;
        }
        const rows = subs.map((subtitle) => {
            const row = document.createElement('div');
            const details = document.createElement('div');
            const badges = document.createElement('div');
            badges.style.display = 'flex';
            badges.style.gap = '6px';
            badges.style.marginTop = '4px';
            badges.appendChild(createElement('span', subtitle.is_playable ? window.AVi18n.t('قابلة للتشغيل') : window.AVi18n.t('غير قابلة للتشغيل'), ['badge']));
            if (subtitle.is_default) badges.appendChild(createElement('span', window.AVi18n.t('افتراضية'), ['badge']));
            if (subtitle.is_forced) badges.appendChild(createElement('span', window.AVi18n.t('إجبارية'), ['badge']));
            details.append(
                createElement('strong', subtitle.label),
                createElement('span', ` (${subtitle.language_name} - ${subtitle.language_code}) [${String(subtitle.format).toUpperCase()}]`),
                badges,
            );

            const actions = document.createElement('div');
            actions.appendChild(createActionButton(window.AVi18n.t('إعادة تسمية'), 'rename-subtitle', subtitle.id));
            if (subtitle.is_playable) actions.appendChild(createActionButton(
                subtitle.is_default ? window.AVi18n.t('إلغاء الافتراضية') : window.AVi18n.t('تعيين كافتراضية'),
                'set-default-subtitle', subtitle.id,
            ));
            actions.appendChild(createActionButton(window.AVi18n.t('حذف'), 'delete-subtitle', subtitle.id, ['btn', 'btn-sm', 'btn-danger']));
            row.append(details, actions);
            return row;
        });
        listEl.replaceChildren(...rows);
    } catch (e) {
        showTextContainer(listEl, window.AVi18n.t('خطأ في الاتصال'));
    }
}

async function updateSubtitle(subId, changes, successMessage) {
    if (!currentSubVideoId) return;
    try {
        const res = await fetch(`/api/v1/admin/videos/${currentSubVideoId}/subtitles/${subId}`, {
            method: 'PATCH',
            credentials: 'include',
            headers: { 'Content-Type': 'application/json', 'X-CSRF-Token': getCsrfToken() },
            body: JSON.stringify(changes)
        });
        if (res.ok) {
            await loadSubtitles(currentSubVideoId);
            showSubtitleMessage(successMessage);
        } else {
            showSubtitleMessage(window.AVi18n.t('فشل تعديل الترجمة.'), true);
        }
    } catch (e) {
        showSubtitleMessage(window.AVi18n.t('تعذر الاتصال أثناء تعديل الترجمة.'), true);
    }
}

async function setDefaultSubtitle(subId) {
    const row = document.querySelector(`#subs-list [data-action="set-default-subtitle"][data-id="${subId}"]`);
    const makeDefault = row?.textContent !== 'إلغاء الافتراضية';
    await updateSubtitle(subId, { is_default: makeDefault }, window.AVi18n.t('تم تحديث الترجمة الافتراضية.'));
}

async function renameSubtitle(subId) {
    const row = document.querySelector(`#subs-list [data-action="rename-subtitle"][data-id="${subId}"]`)?.closest('div');
    const currentLabel = row?.parentElement?.querySelector('strong')?.textContent || '';
    const label = window.prompt(window.AVi18n.t('اسم مسار الترجمة الجديد'), currentLabel);
    if (label === null) return;
    const trimmed = label.trim();
    if (!trimmed || trimmed.length > 100) {
        showSubtitleMessage(window.AVi18n.t('اسم الترجمة يجب أن يكون بين 1 و100 حرف.'), true);
        return;
    }
    if (trimmed !== currentLabel) await updateSubtitle(subId, { label: trimmed }, window.AVi18n.t('تمت إعادة تسمية الترجمة.'));
}

async function deleteSubtitle(subId) {
    if (!currentSubVideoId) return;
    if (!await askConfirmation(window.AVi18n.t('هل أنت متأكد من حذف ملف الترجمة هذا؟'))) return;
    try {
        const res = await fetch(`/api/v1/admin/videos/${currentSubVideoId}/subtitles/${subId}`, {
            method: 'DELETE',
            credentials: 'include',
            headers: { 'X-CSRF-Token': getCsrfToken() }
        });
        if (res.ok) {
            await loadSubtitles(currentSubVideoId);
        } else {
            showSubtitleMessage(window.AVi18n.t('فشل حذف ملف الترجمة.'), true);
        }
    } catch (e) {
        showSubtitleMessage(window.AVi18n.t('تعذر الاتصال أثناء حذف الترجمة.'), true);
    }
}

window.openSubtitlesModal = openSubtitlesModal;
window.closeSubtitlesModal = closeSubtitlesModal;
window.setDefaultSubtitle = setDefaultSubtitle;
window.renameSubtitle = renameSubtitle;
window.deleteSubtitle = deleteSubtitle;
window.openEditModal = openEditModal;
window.closeEditModal = closeEditModal;
window.deleteVideo = deleteVideo;
window.triggerTranscode = triggerTranscode;

/* ---------------- Init ---------------- */

document.addEventListener('DOMContentLoaded', () => {
    /* @include subtitles_initialize */
/* @include subtitles_filters */
/* @include subtitles_embed */
/* @include subtitles_hub */
/* @include subtitles_series */
/* @include subtitles_collections */
/* @include subtitles_trash */

});
