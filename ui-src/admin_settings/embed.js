async function loadEmbedSettings() {
        try {
            const res = await fetch('/api/v1/admin/embed-settings', { credentials: 'include', cache: 'no-store' });
            if (!res.ok) throw new Error(`Embed settings HTTP ${res.status}`);
            const data = await res.json();

            if (allowedDomainsInput) allowedDomainsInput.value = data.allowed_domains_raw || '';
            if (embedOnlyModeCb) embedOnlyModeCb.checked = Boolean(data.embed_only_mode);
            if (embedRedirectUrlInput) embedRedirectUrlInput.value = data.external_redirect_url || '';
            if (embedDefaultColorInput) embedDefaultColorInput.value = data.default_color || '#00d2be';
            if (embedDefaultColorPicker) embedDefaultColorPicker.value = data.default_color || '#00d2be';
            if (embedDefaultWatermarkInput) embedDefaultWatermarkInput.value = data.default_watermark || 'ABOODVIDEO';
            if (embedDefaultSkipInput) embedDefaultSkipInput.value = data.default_skip_intro !== undefined ? data.default_skip_intro : 85;
            if (embedDefaultOutroInput) embedDefaultOutroInput.value = data.default_skip_outro ?? 0;

            const pb = data.pause_banner || {};
            if (embedBannerEnabledCb) embedBannerEnabledCb.checked = Boolean(pb.enabled);
            if (embedBannerTitleInput) embedBannerTitleInput.value = pb.title || window.AVi18n.t('تابعنا على قنواتنا الرسمية');
            if (embedBannerLinkInput) embedBannerLinkInput.value = pb.link || '';
            if (embedBannerTextInput) embedBannerTextInput.value = pb.text || window.AVi18n.t('انضم إلينا لمتابعة جميع الحلقات والإصدارات الجديدة بجودة 4K');

            initialEmbedState = {
                allowed_domains_raw: data.allowed_domains_raw || '',
                embed_only_mode: Boolean(data.embed_only_mode),
                external_redirect_url: data.external_redirect_url || '',
                default_color: data.default_color || '#00d2be',
                default_watermark: data.default_watermark || 'ABOODVIDEO',
                default_skip_intro: data.default_skip_intro !== undefined ? data.default_skip_intro : 85,
                default_skip_outro: data.default_skip_outro ?? 0,
                pause_banner: {
                    enabled: Boolean(pb.enabled),
                    title: pb.title || window.AVi18n.t('تابعنا على قنواتنا الرسمية'),
                    link: pb.link || '',
                    text: pb.text || window.AVi18n.t('انضم إلينا لمتابعة جميع الحلقات والإصدارات الجديدة بجودة 4K')
                }
            };
            settingsBaselineReady = true;
            checkDirty();
        } catch (e) {
            console.warn('Failed to load embed settings:', e);
            initialEmbedState = getEmbedFormState();
            settingsBaselineReady = true;
            checkDirty();
        }
    }
