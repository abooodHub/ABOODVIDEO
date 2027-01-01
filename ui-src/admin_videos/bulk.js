function updateBulkBar() {
    document.getElementById('bulk-bar').classList.toggle('hidden', selectedVideoIds.size === 0);
    document.getElementById('selected-count').textContent = window.AVi18n.tpl`${selectedVideoIds.size} فيديو محدد`;
    const count = currentVideos.filter(video => selectedVideoIds.has(video.id)).length;
    for (const id of ['select-all-videos', 'select-page-videos']) {
        const input = document.getElementById(id);
        if (!input) continue;
        input.checked = currentVideos.length > 0 && count === currentVideos.length;
        input.indeterminate = count > 0 && count < currentVideos.length;
        input.disabled = !currentVideos.length;
    }
    document.querySelectorAll('.video-select').forEach(input => { input.checked = selectedVideoIds.has(input.dataset.id); });
}

function askConfirmation(message) {
    return new Promise(resolve => {
        const modal = document.getElementById('confirm-modal');
        const yes = document.getElementById('confirm-yes');
        const no = document.getElementById('confirm-no');
        document.getElementById('confirm-message').textContent = message;
        modal.classList.add('is-open');
        const finish = answer => {
            modal.classList.remove('is-open');
            yes.removeEventListener('click', onYes);
            no.removeEventListener('click', onNo);
            resolve(answer);
        };
        const onYes = () => finish(true);
        const onNo = () => finish(false);
        yes.addEventListener('click', onYes);
        no.addEventListener('click', onNo);
        no.focus();
    });
}

async function applyBulkAction() {
    const action = document.getElementById('bulk-action').value;
    if (!action || !selectedVideoIds.size) return;
    const payload = { ids: [...selectedVideoIds], action };
    if (action === 'visibility') payload.visibility = document.getElementById('bulk-visibility').value;
    if (action === 'category') payload.category = document.getElementById('bulk-value').value.trim() || null;
    if (action === 'series') {
        payload.series_name = document.getElementById('bulk-value').value.trim() || null;
        payload.season_number = Number(document.getElementById('bulk-season').value) || null;
    }
    if (!await askConfirmation(window.AVi18n.tpl`تطبيق «${document.getElementById('bulk-action').selectedOptions[0].textContent}» على ${payload.ids.length} فيديو؟`)) return;
    const button = document.getElementById('bulk-apply');
    button.disabled = true;
    try {
        const response = await fetch('/api/v1/admin/videos/bulk', {
            method: 'POST', credentials: 'include',
            headers: { 'Content-Type': 'application/json', 'X-CSRF-Token': getCsrfToken() },
            body: JSON.stringify(payload),
        });
        const result = await response.json().catch(() => ({}));
        if (!response.ok) throw new Error(typeof window.AVi18n.t(result.detail) === 'string' ? window.AVi18n.t(result.detail) : `HTTP ${response.status}`);
        const failed = result.results?.filter(item => !item.ok).length || 0;
        showLibraryMessage(window.AVi18n.tpl`اكتمل الإجراء على ${result.updated} فيديو.${failed ? window.AVi18n.tpl` تعذر تنفيذ ${failed} فيديو؛ راجع حالتها.` : ''}`, !!failed);
        selectedVideoIds.clear();
        await loadVideos();
    } catch (error) {
        showLibraryMessage(window.AVi18n.tpl`تعذر تنفيذ الإجراء: ${window.AVi18n.t(error.message)}`, true);
    } finally { button.disabled = false; }
}

/* ---------------- Details modal (quick view) ---------------- */
