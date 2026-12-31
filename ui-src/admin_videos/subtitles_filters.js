function updateActiveFilterCount() {
        if (!activeBadge) return;
        let count = 0;
        for (const id of ['status-filter', 'visibility-filter', 'quality-filter', 'subtitle-filter', 'category-filter', 'series-filter', 'season-filter']) {
            const val = document.getElementById(id)?.value?.trim();
            if (val) count++;
        }
        activeBadge.textContent = String(count);
        activeBadge.classList.toggle('hidden', count === 0);
    }

    quickPills.forEach(pill => {
        pill.addEventListener('click', () => {
            quickPills.forEach(p => p.classList.remove('is-active'));
            pill.classList.add('is-active');
            if (statusSelect) {
                statusSelect.value = pill.dataset.status || '';
                statusSelect.dispatchEvent(new Event('change'));
            }
        });
    });

    if (advancedToggle && advancedDrawer) {
        advancedToggle.addEventListener('click', () => {
            const isHidden = advancedDrawer.classList.toggle('hidden');
            advancedToggle.setAttribute('aria-expanded', String(!isHidden));
            advancedToggle.classList.toggle('btn-primary', !isHidden);
        });
    }

    if (clearFiltersBtn) {
        clearFiltersBtn.addEventListener('click', () => {
            for (const id of ['status-filter', 'visibility-filter', 'quality-filter', 'subtitle-filter', 'category-filter', 'series-filter', 'season-filter']) {
                const el = document.getElementById(id);
                if (el) el.value = '';
            }
            quickPills.forEach(p => p.classList.toggle('is-active', p.dataset.status === ''));
            updateActiveFilterCount();
            libraryPage = 1;
            loadVideos();
        });
    }

    for (const id of ['status-filter', 'visibility-filter', 'quality-filter', 'subtitle-filter', 'category-filter', 'series-filter', 'season-filter', 'sort-select', 'group-select']) {
        const field = document.getElementById(id);
        if (!field) continue;
        field.addEventListener(['category-filter', 'series-filter', 'season-filter'].includes(id) ? 'input' : 'change', () => {
            if (id === 'category-filter' || id === 'series-filter') initFromUrl.uncategorized = false;
            if (id === 'status-filter') {
                const val = field.value;
                quickPills.forEach(p => p.classList.toggle('is-active', p.dataset.status === val));
            }
            updateActiveFilterCount();
            libraryPage = 1;
            loadVideos();
        });
    }

    const modalVis = document.getElementById('modal-visibility');
    if (modalVis) {
        modalVis.addEventListener('change', (e) => toggleVisibilityBoxes(e.target.value));
    }

    const copyShareBtn = document.getElementById('btn-copy-share');
    if (copyShareBtn) {
        copyShareBtn.addEventListener('click', () => {
            const link = document.getElementById('modal-share-link').value;
            if (link) {
                navigator.clipboard.writeText(link).then(() => showLibraryMessage(window.AVi18n.t('تم نسخ رابط المشاهدة.')), () => showLibraryMessage(window.AVi18n.t('تعذر نسخ الرابط.'), true));
            }
        });
    }

    const rotateShareBtn = document.getElementById('btn-rotate-share');
    if (rotateShareBtn) {
        rotateShareBtn.addEventListener('click', async () => {
            if (!editingVideo) return;
            const res = await fetch(`/api/v1/admin/videos/${editingVideo.id}`, {
                method: 'PATCH',
                credentials: 'include',
                headers: { 'Content-Type': 'application/json', 'X-CSRF-Token': getCsrfToken() },
                body: JSON.stringify({ rotate_share_link: true })
            });
            if (res.ok) {
                const updated = await res.json();
                document.getElementById('modal-share-link').value = `${window.location.origin}/watch/${updated.share_id}`;
                showLibraryMessage(window.AVi18n.t('تم تجديد الرابط وإبطال الرابط القديم.'));
                loadVideos();
            }
        });
    }

    const saveEditBtn = document.getElementById('btn-save-edit');
    if (saveEditBtn) {
        saveEditBtn.addEventListener('click', async () => {
            if (!editingVideo) return;
            const newTitle = document.getElementById('modal-title').value.trim();
            const newVis = document.getElementById('modal-visibility').value;
            const newPass = document.getElementById('modal-password').value.trim();

            const payload = {
                title: newTitle,
                visibility: newVis,
                category: document.getElementById('modal-category').value.trim() || null,
                series_name: document.getElementById('modal-series').value.trim() || null,
                season_number: Number(document.getElementById('modal-season').value) || null,
                episode_number: Number(document.getElementById('modal-episode').value) || null,
            };
            if (newPass) payload.viewer_password = newPass;

            const res = await fetch(`/api/v1/admin/videos/${editingVideo.id}`, {
                method: 'PATCH',
                credentials: 'include',
                headers: { 'Content-Type': 'application/json', 'X-CSRF-Token': getCsrfToken() },
                body: JSON.stringify(payload)
            });

            if (res.ok) {
                closeEditModal();
                loadVideos();
            } else {
                showLibraryMessage(window.AVi18n.t('فشل حفظ التعديلات. راجع الحقول وحاول مجددًا.'), true);
            }
        });
    }

    const subsForm = document.getElementById('subs-upload-form');
    if (subsForm) {
        subsForm.addEventListener('submit', async (e) => {
            e.preventDefault();
            if (!currentSubVideoId) return;

            const fileInput = document.getElementById('sub-file');
            if (!fileInput.files.length) {
                showSubtitleMessage(window.AVi18n.t('الرجاء اختيار ملف ترجمة.'), true);
                return;
            }

            const formData = new FormData();
            formData.append('file', fileInput.files[0]);
            formData.append('language_code', document.getElementById('sub-lang-code').value.trim());
            formData.append('language_name', document.getElementById('sub-lang-name').value.trim());
            formData.append('label', document.getElementById('sub-label').value.trim());
            formData.append('is_default', document.getElementById('sub-is-default').checked);
            formData.append('is_forced', document.getElementById('sub-is-forced').checked);

            const submitBtn = document.getElementById('btn-upload-sub');
            submitBtn.disabled = true;
            submitBtn.textContent = window.AVi18n.t('جاري الرفع والمعالجة...');

            try {
                const res = await fetch(`/api/v1/admin/videos/${currentSubVideoId}/subtitles`, {
                    method: 'POST',
                    credentials: 'include',
                    headers: { 'X-CSRF-Token': getCsrfToken() },
                    body: formData
                });

                if (res.ok) {
                    document.getElementById('subs-upload-form').reset();
                    await loadSubtitles(currentSubVideoId);
                } else {
                    const err = await res.json();
                    showSubtitleMessage(window.AVi18n.t('فشل رفع الترجمة: ') + (window.AVi18n.t(err.detail) || window.AVi18n.t('خطأ غير معروف')), true);
                }
            } catch (e) {
                showSubtitleMessage(window.AVi18n.t('تعذر الاتصال أثناء رفع الترجمة.'), true);
            } finally {
                submitBtn.disabled = false;
                submitBtn.textContent = window.AVi18n.t('رفع وحفظ الترجمة');
            }
        });
    }

    // --- Quick Embed Modal Logic ---
    let activeEmbedVideo = null;
