function updatePolicyBadge(allowed) {
            if (!effectiveBadge) return;
            if (allowed) {
                effectiveBadge.textContent = window.AVi18n.t('مسموح');
                effectiveBadge.className = 'policy-live-badge allowed';
            } else {
                effectiveBadge.textContent = window.AVi18n.t('معطل');
                effectiveBadge.className = 'policy-live-badge denied';
            }
        }

        if (policySelect) {
            policySelect.value = video.allow_download_policy || 'INHERIT';
        }
        updatePolicyBadge(video.effective_download_allowed);

        if (directDlBtn) {
            directDlBtn.href = `/api/v1/playback/direct-download/${video.id}`;
        }

        async function savePolicy() {
            if (savePolicyBtn.disabled) return;
            const val = policySelect.value;
            policySelect.disabled = true;
            savePolicyBtn.disabled = true;
            try {
                const res = await fetch(`/api/v1/admin/videos/${video.id}`, {
                    method: 'PATCH',
                    credentials: 'include',
                    headers: { 'Content-Type': 'application/json', 'X-CSRF-Token': getCsrf() },
                    body: JSON.stringify({ allow_download_policy: val }),
                });
                if (!res.ok) throw new Error();
                const updated = await res.json();
                video.allow_download_policy = updated.allow_download_policy;
                video.effective_download_allowed = updated.effective_download_allowed;
                updatePolicyBadge(updated.effective_download_allowed);
                if (policyFeedback) {
                    policyFeedback.textContent = window.AVi18n.t('✓ تم حفظ سياسة التنزيل بنجاح');
                    setTimeout(() => { policyFeedback.textContent = ''; }, 3500);
                }
                feedbackMessage(window.AVi18n.t('تم حفظ سياسة التنزيل بنجاح.'));
            } catch (_) {
                feedbackMessage(window.AVi18n.t('تعذر حفظ سياسة التنزيل.'), true);
            } finally {
                policySelect.disabled = false;
                updateSaveState();
            }
        }

        if (savePolicyBtn) savePolicyBtn.onclick = savePolicy;
        function updateSaveState() {
            savePolicyBtn.disabled = policySelect.value === (video.allow_download_policy || 'INHERIT');
        }
        policySelect.addEventListener('change', () => {
            policyFeedback.textContent = '';
            updateSaveState();
        });

        // Overview Grid
        const overview = document.getElementById('overview-grid');
        overview.replaceChildren();
        let description = video.description;
        let original = '';
        if (typeof description === 'string' && description.trimStart().startsWith('{')) {
            try {
                const meta = JSON.parse(description);
                if (typeof meta?.relative_source_path === 'string' &&
                    (video.studio_package || /^studio_package_.*[.]m3u8$/i.test(video.source_filename || '')) &&
                    ('series_name' in meta || 'episode_number' in meta)) {
                    original = meta.relative_source_path.split(/[\\/]/).pop().trim();
                    description = typeof meta.description === 'string' ? meta.description.trim() : '';
                }
            } catch { /* Preserve free-form text. */ }
        }
        if (original && original !== video.source_filename) dtPair(overview, window.AVi18n.t('الملف الأصلي'), original);
        if (!original) dtPair(overview, video.studio_package ? window.AVi18n.t('حزمة Studio') : window.AVi18n.t('ملف المصدر'), video.source_filename || '—');
        if (description) dtPair(overview, window.AVi18n.t('الوصف'), description);
        if (video.series_name) dtPair(overview, window.AVi18n.t('المسلسل'), video.series_name);
        if (video.season_number != null) dtPair(overview, window.AVi18n.t('الموسم'), video.season_number);
        if (video.episode_number != null) dtPair(overview, window.AVi18n.t('الحلقة'), video.episode_number);
        if (video.category) dtPair(overview, window.AVi18n.t('المجلد'), video.category);
        dtPair(overview, window.AVi18n.t('أضيف في'), fmtDate(video.created_at));

        // Media
        const media = document.getElementById('media-grid');
        media.replaceChildren();
        if (video.studio_package) {
            dtPair(media, sourceLabel, video.source_filename);
            dtPair(media, window.AVi18n.t('الحجم على القرص'), fmtBytes(video.source_size_bytes));
            dtPair(media, window.AVi18n.t('المدة'), fmtDuration(video.source_duration_seconds));
        } else {
            dtPair(media, window.AVi18n.t('ملف المصدر'), video.source_filename);
            dtPair(media, window.AVi18n.t('أبعاد المصدر'), video.source_resolution_width ? `${video.source_resolution_width}×${video.source_resolution_height}` : window.AVi18n.t('غير معروف'));
            dtPair(media, window.AVi18n.t('الكوديك'), video.source_codec || window.AVi18n.t('غير معروف'));
            dtPair(media, window.AVi18n.t('معدل البت'), video.source_bitrate ? `${Math.round(video.source_bitrate / 1000)} kbps` : window.AVi18n.t('غير معروف'));
            dtPair(media, window.AVi18n.t('المدة'), video.source_duration_seconds ? window.AVi18n.tpl`${Math.round(video.source_duration_seconds)} ثانية` : window.AVi18n.t('غير معروف'));
            dtPair(media, window.AVi18n.t('حجم المصدر'), fmtBytes(video.source_size_bytes));
        }

        const rendTbody = document.getElementById('renditions-tbody');
        rendTbody.replaceChildren();
        const qualities = [...(video.available_renditions || [])].sort((a,b) => b.height - a.height);
        const picker = document.getElementById('quality-picker');
        const files = document.getElementById('asset-list');
        const mediaTab = document.getElementById('tab-btn-media');
        mediaTab.dataset.count = qualities.length;
        picker.replaceChildren();
        files.replaceChildren();
