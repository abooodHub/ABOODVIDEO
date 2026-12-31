async function loadEmbedSettings() {
        const fields = [allowedDomainsInput, embedOnlyModeCb, embedRedirectUrlInput,
            embedDefaultColorInput, embedDefaultColorPicker, embedDefaultWatermarkInput,
            embedDefaultSkipInput, embedDefaultOutroInput, embedBannerEnabledCb,
            embedBannerTitleInput, embedBannerLinkInput, embedBannerTextInput].filter(Boolean);
        const read = el => el.type === 'checkbox' ? el.checked : el.value;
        const before = new Map(fields.map(el => [el, read(el)]));
        function apply(el, value, related = []) {
            if (!el || read(el) !== before.get(el) ||
                related.some(other => other && read(other) !== before.get(other))) return;
            if (el.type === 'checkbox') el.checked = value;
            else el.value = value;
        }
        try {
            const res = await fetch('/api/v1/admin/embed-settings', { credentials: 'include', cache: 'no-store' });
            if (!res.ok) throw new Error(`Embed settings HTTP ${res.status}`);
            const data = await res.json();

            apply(allowedDomainsInput, data.allowed_domains_raw || '');
            apply(embedOnlyModeCb, Boolean(data.embed_only_mode));
            apply(embedRedirectUrlInput, data.external_redirect_url || '');
            const colorUnchanged = [embedDefaultColorInput, embedDefaultColorPicker].every(el => !el || read(el) === before.get(el));
            if (colorUnchanged) {
                apply(embedDefaultColorInput, data.default_color || '#00d2be');
                apply(embedDefaultColorPicker, data.default_color || '#00d2be');
            }
            apply(embedDefaultWatermarkInput, data.default_watermark || 'ABOODVIDEO');
            apply(embedDefaultSkipInput, data.default_skip_intro !== undefined ? data.default_skip_intro : 85);
            apply(embedDefaultOutroInput, data.default_skip_outro ?? 0);

            const pb = data.pause_banner || {};
            apply(embedBannerEnabledCb, Boolean(pb.enabled));
            apply(embedBannerTitleInput, pb.title || window.AVi18n.t('تابعنا على قنواتنا الرسمية'));
            apply(embedBannerLinkInput, pb.link || '');
            apply(embedBannerTextInput, pb.text || window.AVi18n.t('انضم إلينا لمتابعة جميع الحلقات والإصدارات الجديدة بجودة 4K'));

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
