function switchDrawerTab(tabId) {
        const tabs = [
            { id: 'info', btn: elements.tabBtnDrawerInfo, pane: elements.drawerPaneInfo },
            { id: 'playback', btn: elements.tabBtnDrawerPlayback, pane: elements.drawerPanePlayback },
            { id: 'subs', btn: elements.tabBtnDrawerSubs, pane: elements.drawerPaneSubs },
            { id: 'share', btn: elements.tabBtnDrawerShare, pane: elements.drawerPaneShare },
            { id: 'download', btn: elements.tabBtnDrawerDownload, pane: elements.drawerPaneDownload },
        ];

        tabs.forEach(t => {
            if (!t.btn || !t.pane) return;
            if (t.id === tabId) {
                t.btn.classList.add('is-active');
                t.pane.classList.remove('is-hidden');
            } else {
                t.btn.classList.remove('is-active');
                t.pane.classList.add('is-hidden');
            }
        });
    }

    async function loadDrawerSubtitles(rawItem) {
        if (!elements.drawerSubsList) return;
        const item = normalizeItem(rawItem);
        if (item.type !== 'video') {
            elements.drawerSubsList.innerHTML = window.AVi18n.t('<div class="drawer-empty-msg">الترجمات متاحة لمقاطع الفيديو فقط</div>');
            if (elements.drawerSubsCountBadge) elements.drawerSubsCountBadge.classList.add('is-hidden');
            return;
        }

        elements.drawerSubsList.innerHTML = window.AVi18n.t('<div class="drawer-empty-msg">جاري تحميل الترجمات...</div>');

        try {
            const data = await apiRequest(`/api/v1/admin/videos/${item.id}/subtitles`);
            const tracks = Array.isArray(data) ? data : [];
            if (elements.drawerSubsCountBadge) {
                elements.drawerSubsCountBadge.textContent = tracks.length;
                if (tracks.length > 0) {
                    elements.drawerSubsCountBadge.classList.remove('is-hidden');
                } else {
                    elements.drawerSubsCountBadge.classList.add('is-hidden');
                }
            }

            if (tracks.length === 0) {
                elements.drawerSubsList.innerHTML = window.AVi18n.t('<div class="drawer-empty-msg">لا توجد ترجمات</div>');
                return;
            }

            let html = '';
            tracks.forEach(track => {
                const lang = escapeHtml(track.language_name || track.label || track.language_code || window.AVi18n.t('ترجمة'));
                const fmt = escapeHtml((track.format || 'ASS').toUpperCase());
                const isDef = track.is_default ? window.AVi18n.t('<span class="sub-badge-default">افتراضية</span>') : '';
                const isForced = track.is_forced ? window.AVi18n.t('<span class="sub-badge-default">إجبارية</span>') : '';
                const isEmbedded = track.is_playable ? window.AVi18n.t('<span class="text-xs text-muted">مضمنة</span>') : '';

                html += `
                    <div class="sub-track-card">
                        <div>
                            <div class="sub-track-title">${lang} — ${fmt}</div>
                            <div class="sub-track-meta">${track.label ? escapeHtml(track.label) : ''} ${isEmbedded}</div>
                        </div>
                        <div class="flex items-center gap-6">
                            ${isDef}
                            ${isForced}
                        </div>
                    </div>
                `;
            });
            elements.drawerSubsList.innerHTML = html;
        } catch (err) {
            elements.drawerSubsList.innerHTML = window.AVi18n.t('<div class="drawer-empty-msg">تعذر تحميل الترجمات</div>');
        }
    }

    async function loadDrawerShare(rawItem) {
        if (!elements.drawerActiveShareBox || !elements.drawerNoShareBox) return;
        const item = normalizeItem(rawItem);

        try {
            const res = await apiRequest(`/api/v1/drive/shares/target/${item.type}/${item.id}`);
            if (res && res.exists) {
                elements.drawerNoShareBox.classList.add('is-hidden');
                elements.drawerActiveShareBox.classList.remove('is-hidden');
                if (elements.drawerShareStatus) elements.drawerShareStatus.textContent = window.AVi18n.t('نشط');
                if (elements.drawerShareExpiry) {
                    elements.drawerShareExpiry.textContent = res.expires_at ? new Date(res.expires_at).toLocaleDateString((document.documentElement.lang === 'en' ? 'en-US' : 'ar-EG')) : window.AVi18n.t('دائم (بلا انتهاء)');
                }
                if (elements.drawerShareAllowDl) {
                    elements.drawerShareAllowDl.textContent = res.allow_download ? window.AVi18n.t('مسموح') : window.AVi18n.t('معطل');
                }
                const shareUrl = `${window.location.origin}${res.share_url}`;
                if (elements.drawerShareUrlInput) {
                    elements.drawerShareUrlInput.value = shareUrl;
                }

                if (elements.btnDrawerRevokeShare) {
                    elements.btnDrawerRevokeShare.onclick = async () => {
                        try {
                            await apiRequest(`/api/v1/drive/shares/${res.token}/revoke`, { method: 'PATCH' });
                            showToast(window.AVi18n.t('تم إلغاء رابط المشاركة بنجاح'), 'success');
                            loadDrawerShare(item);
                        } catch (err) {
                            showToast(window.AVi18n.t('تعذر إلغاء رابط المشاركة'), 'error');
                        }
                    };
                }
            } else {
                elements.drawerNoShareBox.classList.remove('is-hidden');
                elements.drawerActiveShareBox.classList.add('is-hidden');
            }
        } catch (err) {
            elements.drawerNoShareBox.classList.remove('is-hidden');
            elements.drawerActiveShareBox.classList.add('is-hidden');
        }
    }

    let embedRequestGeneration = 0;
    let embedData = null;

    async function loadEmbedPanel(item) {
        const generation = ++embedRequestGeneration;
        embedData = null;
        const box = document.getElementById('drawerEmbedBox');
        const fields = document.getElementById('drawerEmbedFields');
        const status = document.getElementById('drawerEmbedStatus');
        box.classList.toggle('is-hidden', item.type !== 'video');
        fields.classList.add('is-hidden');
        document.getElementById('drawerEmbedUrl').value = '';
        document.getElementById('drawerEmbedCode').value = '';
        if (item.type !== 'video') return;
        document.getElementById('drawerEmbedSettings').href = `/admin/videos/detail?v=${encodeURIComponent(item.id)}`;
        status.textContent = window.AVi18n.t('جارٍ التحقق من إتاحة الحلقة…');
        try {
            const response = await fetch(`/api/v1/admin/videos/${encodeURIComponent(item.id)}`, {
                credentials: 'same-origin', cache: 'no-store'
            });
            if (!response.ok) throw new Error('metadata');
            const video = await response.json();
            if (generation !== embedRequestGeneration) return;
            if (video.status !== 'READY' || !video.active_generation_id) {
                status.textContent = window.AVi18n.t('الحلقة غير جاهزة للتشغيل بعد.'); return;
            }
            if (video.share_revoked) {
                status.textContent = window.AVi18n.t('المشاركة موقوفة لهذه الحلقة. راجع إعدادات المشاركة.'); return;
            }
            if (!['PUBLIC', 'UNLISTED', 'PASSWORD_PROTECTED'].includes(video.visibility)) {
                status.textContent = window.AVi18n.t('هذه الحلقة خاصة؛ لن تعمل للزوار. غيّر الإتاحة من إعدادات الحلقة إذا أردت مشاركتها.'); return;
            }
            const url = new URL(`/embed/${encodeURIComponent(item.id)}`, window.location.origin).href;
            const code = window.AVi18n.tpl`<iframe src="${url}" title="مشغّل ABOODVIDEO" width="100%" height="480" style="border:0;max-width:100%;aspect-ratio:16/9" allow="autoplay; fullscreen; picture-in-picture" allowfullscreen loading="lazy"></iframe>`;
            embedData = {id: item.id, url, code};
            document.getElementById('drawerEmbedUrl').value = url;
            document.getElementById('drawerEmbedCode').value = code;
            fields.classList.remove('is-hidden');
            status.textContent = video.visibility === 'PASSWORD_PROTECTED'
                ? window.AVi18n.t('الحلقة محمية بكلمة مرور؛ سيطلبها المشغّل من الزائر.')
                : window.AVi18n.t('جاهز للنسخ. يخضع التشغيل لقيود المواقع المسموح بها في إعدادات التضمين.');
        } catch (_) {
            if (generation === embedRequestGeneration) status.textContent = window.AVi18n.t('تعذّر التحقق من الحلقة. أعد فتح التفاصيل وحاول مرة أخرى.');
        }
    }

    async function copyEmbed(kind) {
        if (!embedData || String(state.contextTarget?.id) !== String(embedData.id)) return;
        const field = document.getElementById(kind === 'code' ? 'drawerEmbedCode' : 'drawerEmbedUrl');
        try {
            await navigator.clipboard.writeText(kind === 'code' ? embedData.code : embedData.url);
            showToast(kind === 'code' ? window.AVi18n.t('تم نسخ كود iframe') : window.AVi18n.t('تم نسخ رابط التضمين'), 'success');
        } catch (_) {
            field.focus(); field.select();
            showToast(window.AVi18n.t('حدّدنا النص لك؛ انسخه يدويًا من الحقل.'), 'info');
        }
    }

    function openVideoDetail(rawItem, tab = '') {
        const item = normalizeItem(rawItem);
        if (item.type !== 'video' || !item.id) return;
        const url = new URL('/admin/videos/detail', window.location.origin);
        url.searchParams.set('v', item.id);
        if (tab) url.hash = tab;
        window.location.href = url.href;
    }

    // =========================================================================
    // MODALS: FOLDER / SERIES / SEASON / RENAME / SHARE / MOVE / DETECT
    // =========================================================================

    function getCurrentPathString() {
        if (state.currentData && state.currentData.breadcrumbs && state.currentData.breadcrumbs.length > 0) {
            return state.currentData.breadcrumbs.map(b => b.name).join(' / ');
        }
        return window.AVi18n.t('مكتبة المحتوى');
    }
