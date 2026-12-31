function updateEmbedCode() {
            if (!video.share_id) return;
            const params = new URLSearchParams();

            const col = (document.getElementById('embed-cfg-color')?.value || '').trim().replace('#', '');
            if (/^[0-9a-f]{6}$/i.test(col) && col.toLowerCase() !== '00d2be') params.set('color', col);

            const wm = (document.getElementById('embed-cfg-watermark')?.value || '').trim();
            if (wm && wm !== 'ABOODVIDEO') params.set('watermark', wm);

            const skipVal = parseInt(document.getElementById('embed-cfg-skip')?.value || '85', 10);
            if (!isNaN(skipVal) && skipVal !== 85) params.set('skip', String(skipVal));

            if (document.getElementById('embed-cfg-autoplay')?.checked) params.set('autoplay', '1');
            if (document.getElementById('embed-cfg-banner')?.checked) params.set('banner', '1');

            const qs = params.toString();
            const finalEmbedUrl = qs ? `${baseUrl}?${qs}` : baseUrl;
            const snippet = `<iframe src="${finalEmbedUrl.replace(/&/g, '&amp;').replace(/"/g, '&quot;')}" width="100%" height="100%" frameborder="0" allowfullscreen allow="autoplay; fullscreen; picture-in-picture"></iframe>`;

            const iframeInput = document.getElementById('embed-iframe-code');
            if (iframeInput) iframeInput.value = snippet;
        }

        document.querySelectorAll('.btn-color-dot').forEach(btn => {
            btn.addEventListener('click', () => {
                const colorInput = document.getElementById('embed-cfg-color');
                if (colorInput) {
                    colorInput.value = btn.getAttribute('data-col');
                    updateEmbedCode();
                }
            });
        });

        ['embed-cfg-color', 'embed-cfg-watermark', 'embed-cfg-skip', 'embed-cfg-autoplay', 'embed-cfg-banner'].forEach(id => {
            const el = document.getElementById(id);
            if (el) {
                el.addEventListener('input', updateEmbedCode);
                el.addEventListener('change', updateEmbedCode);
            }
        });

        document.getElementById('share-link').value = shareUrl;
        updateEmbedCode();

        const copyBtn = document.getElementById('btn-copy-share');
        copyBtn.addEventListener('click', () => {
            const link = document.getElementById('share-link').value;
            if (link) copyText(link).then(() => feedbackMessage(window.AVi18n.t('تم نسخ الرابط.')), () => feedbackMessage(window.AVi18n.t('تعذر النسخ.'), true));
        });

        const copyIframeBtn = document.getElementById('btn-copy-iframe-code');
        if (copyIframeBtn) {
            copyIframeBtn.addEventListener('click', () => {
                const code = document.getElementById('embed-iframe-code').value;
                const feedbackSpan = document.getElementById('embed-copy-feedback');
                if (code) {
                    copyText(code).then(() => {
                        feedbackMessage(window.AVi18n.t('تم نسخ كود الـ iframe بنجاح!'));
                        if (feedbackSpan) {
                            feedbackSpan.textContent = window.AVi18n.t('✓ تم نسخ كود التضمين للحافظة!');
                            setTimeout(() => { feedbackSpan.textContent = ''; }, 3500);
                        }
                    }, () => feedbackMessage(window.AVi18n.t('تعذر نسخ الكود.'), true));
                }
            });
        }
        const rotateBtn = document.getElementById('btn-rotate-share');
        rotateBtn.addEventListener('click', async () => {
            const token = getCsrf();
            const res = await fetch(`/api/v1/admin/videos/${video.id}`, {
                method: 'PATCH', credentials: 'include',
                headers: { 'Content-Type': 'application/json', 'X-CSRF-Token': token },
                body: JSON.stringify({ rotate_share_link: true })
            });
            if (res.ok) {
                const updated = await res.json();
                document.getElementById('share-link').value = `${window.location.origin}/watch/${updated.share_id}`;
                feedbackMessage(window.AVi18n.t('تم تجديد الرابط وإبطال القديم.'));
            } else {
                feedbackMessage(window.AVi18n.t('تعذر تجديد الرابط.'), true);
            }
        });

        // Storage
        const storage = document.getElementById('storage-grid');
        storage.replaceChildren();
        const renditionsSize = (video.available_renditions || []).reduce((sum, r) => sum + (r.size_bytes || 0), 0);
        dtPair(storage, sourceLabel, fmtBytes(video.source_size_bytes));
        dtPair(storage, window.AVi18n.t('ملفات HLS'), qualities.some(r => !r.size_bytes) ? "—" : fmtBytes(video.renditions_size_bytes ?? renditionsSize));
        if (!video.studio_package && !qualities.some(r => !r.size_bytes)) dtPair(storage, window.AVi18n.t('المصدر ومخرجات البث'), fmtBytes(video.stored_total_size_bytes ?? (video.source_size_bytes + renditionsSize)));
        if (renditionsSize && qualities.every(r => r.size_bytes) && video.rendition_savings_percent != null) {
            dtPair(storage, window.AVi18n.t('توفير مخرجات HLS مقارنة بالمصدر'), `${video.rendition_savings_percent}%`);
        }

        // Analytics
        const analytics = document.getElementById('analytics-grid');
        analytics.replaceChildren();
        dtPair(analytics, window.AVi18n.t('المشاهدات'), video.view_count);
        dtPair(analytics, window.AVi18n.t('البيانات المنقولة'), fmtBytes(video.bandwidth_bytes));
