function getEmbedFormState() {
        return {
            allowed_domains_raw: allowedDomainsInput ? allowedDomainsInput.value.trim() : '',
            embed_only_mode: embedOnlyModeCb ? embedOnlyModeCb.checked : false,
            external_redirect_url: embedRedirectUrlInput ? embedRedirectUrlInput.value.trim() : '',
            default_color: embedDefaultColorInput ? embedDefaultColorInput.value.trim() : '#00d2be',
            default_watermark: embedDefaultWatermarkInput ? embedDefaultWatermarkInput.value.trim() : 'ABOODVIDEO',
            default_skip_intro: embedDefaultSkipInput ? Number(embedDefaultSkipInput.value) : 85,
            default_skip_outro: embedDefaultOutroInput ? Number(embedDefaultOutroInput.value) : 0,
            pause_banner: {
                enabled: embedBannerEnabledCb ? embedBannerEnabledCb.checked : false,
                title: embedBannerTitleInput ? embedBannerTitleInput.value.trim() : '',
                link: embedBannerLinkInput ? embedBannerLinkInput.value.trim() : '',
                text: embedBannerTextInput ? embedBannerTextInput.value.trim() : '',
            }
        };
    }

    function checkDirty() {
        document.dispatchEvent(new Event('player-settings-sync'));
        if (!settingsBaselineReady) {
            stickySaveBar?.classList.remove('is-visible');
            return false;
        }
        const currentEmbed = getEmbedFormState();
        const embedChanged =
            currentEmbed.allowed_domains_raw !== initialEmbedState.allowed_domains_raw ||
            currentEmbed.embed_only_mode !== initialEmbedState.embed_only_mode ||
            currentEmbed.external_redirect_url !== initialEmbedState.external_redirect_url ||
            currentEmbed.default_color !== initialEmbedState.default_color ||
            currentEmbed.default_watermark !== initialEmbedState.default_watermark ||
            currentEmbed.default_skip_intro !== initialEmbedState.default_skip_intro ||
            currentEmbed.default_skip_outro !== initialEmbedState.default_skip_outro ||
            currentEmbed.pause_banner.enabled !== initialEmbedState.pause_banner.enabled ||
            currentEmbed.pause_banner.title !== initialEmbedState.pause_banner.title ||
            currentEmbed.pause_banner.link !== initialEmbedState.pause_banner.link ||
            currentEmbed.pause_banner.text !== initialEmbedState.pause_banner.text;

        const isDirty = embedChanged;
        if (stickySaveBar) {
            stickySaveBar.classList.toggle('is-visible', isDirty);
        }
        return isDirty;
    }

    // Browsers provide the confirmation text when leaving with unsaved changes.
    window.addEventListener('beforeunload', event => {
        if (!checkDirty()) return;
        event.preventDefault();
        event.returnValue = '';
    });

    // --- Reset Action ---
    if (btnReset) {
        btnReset.addEventListener('click', () => {
            // Restore embed inputs
            if (allowedDomainsInput) allowedDomainsInput.value = initialEmbedState.allowed_domains_raw;
            if (embedOnlyModeCb) embedOnlyModeCb.checked = initialEmbedState.embed_only_mode;
            if (embedRedirectUrlInput) embedRedirectUrlInput.value = initialEmbedState.external_redirect_url;
            if (embedDefaultColorInput) embedDefaultColorInput.value = initialEmbedState.default_color;
            if (embedDefaultColorPicker) embedDefaultColorPicker.value = initialEmbedState.default_color;
            if (embedDefaultWatermarkInput) embedDefaultWatermarkInput.value = initialEmbedState.default_watermark;
            if (embedDefaultSkipInput) embedDefaultSkipInput.value = initialEmbedState.default_skip_intro;
            if (embedDefaultOutroInput) embedDefaultOutroInput.value = initialEmbedState.default_skip_outro;
            if (embedBannerEnabledCb) embedBannerEnabledCb.checked = initialEmbedState.pause_banner.enabled;
            if (embedBannerTitleInput) embedBannerTitleInput.value = initialEmbedState.pause_banner.title;
            if (embedBannerLinkInput) embedBannerLinkInput.value = initialEmbedState.pause_banner.link;
            if (embedBannerTextInput) embedBannerTextInput.value = initialEmbedState.pause_banner.text;

            checkDirty();
            showFeedback(window.AVi18n.t('تم التراجع عن جميع التغييرات غير المحفوظة.'), 'info');
        });
    }

    // --- Save Action ---
    if (btnSave) {
        btnSave.addEventListener('click', async () => {
            if (embedDefaultColorInput && !/^#[0-9a-f]{6}$/i.test(embedDefaultColorInput.value.trim())) {
                showFeedback('أدخل لونًا بصيغة #RRGGBB قبل الحفظ.', 'error');
                switchTab('player');
                embedDefaultColorInput.focus();
                return;
            }
            for (const field of [embedDefaultSkipInput, embedDefaultOutroInput]) {
                if (field && !field.checkValidity()) {
                    switchTab('player');
                    field.reportValidity();
                    return;
                }
            }
            btnSave.disabled = true;
            try {
                // Save only settings that remain on the settings page.
                const currentEmbed = getEmbedFormState();
                const embedRes = await fetch('/api/v1/admin/embed-settings', {
                    method: 'PUT',
                    credentials: 'include',
                    headers: {
                        'Content-Type': 'application/json',
                        'X-CSRF-Token': csrf()
                    },
                    body: JSON.stringify(currentEmbed)
                });

                if (!embedRes.ok) {
                    throw new Error(`Embed settings error HTTP ${embedRes.status}`);
                }
                const savedEmbed = await embedRes.json();

                // Update initial states
                initialEmbedState = {
                    allowed_domains_raw: savedEmbed.allowed_domains_raw,
                    embed_only_mode: savedEmbed.embed_only_mode,
                    external_redirect_url: savedEmbed.external_redirect_url,
                    default_color: savedEmbed.default_color,
                    default_watermark: savedEmbed.default_watermark,
                    default_skip_intro: savedEmbed.default_skip_intro,
                    default_skip_outro: savedEmbed.default_skip_outro,
                    pause_banner: { ...savedEmbed.pause_banner }
                };

                checkDirty();
                showFeedback(window.AVi18n.t('تم حفظ جميع الإعدادات وإعدادات التضمين بنجاح.'), 'success');
            } catch (err) {
                console.error('Failed to save settings:', err);
                showFeedback(window.AVi18n.t('تعذر حفظ الإعدادات. يرجى التحقق من الاتصال بالخادم.'), 'danger');
            } finally {
                btnSave.disabled = false;
            }
        });
    }



    // --- Embed Settings Loader ---
