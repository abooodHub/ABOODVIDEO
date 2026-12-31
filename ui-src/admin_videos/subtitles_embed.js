function updateModalEmbedCode() {
        if (!activeEmbedVideo) return;
        const shareId = activeEmbedVideo.share_id;
        if (!shareId) return;

        const rawColor = (document.getElementById('modal-embed-color')?.value || '00d2be').replace('#', '').trim();
        const watermark = (document.getElementById('modal-embed-watermark')?.value || '').trim();
        const skip = parseInt(document.getElementById('modal-embed-skip')?.value, 10);
        const autoplay = document.getElementById('modal-embed-autoplay')?.checked;
        const banner = document.getElementById('modal-embed-banner')?.checked;

        const baseOrigin = window.location.origin;
        const query = new URLSearchParams();
        if (rawColor && rawColor !== '00d2be') query.set('color', rawColor);
        if (watermark && watermark !== 'ABOODVIDEO') query.set('watermark', watermark);
        if (Number.isFinite(skip) && skip !== 85) query.set('skip', String(skip));
        if (autoplay) query.set('autoplay', '1');
        if (banner) query.set('banner', '1');

        const qs = query.toString() ? `?${query.toString()}` : '';
        const embedUrl = `${baseOrigin}/embed/${shareId}${qs}`;

        const iframeCode = `<iframe src="${embedUrl}" width="100%" height="100%" frameborder="0" allowfullscreen allow="autoplay; encrypted-media; picture-in-picture"></iframe>`;
        const textarea = document.getElementById('modal-embed-code');
        if (textarea) textarea.value = iframeCode;

        const previewLink = document.getElementById('btn-preview-modal-embed');
        if (previewLink) previewLink.href = embedUrl;
    }

    function openEmbedModal(video) {
        activeEmbedVideo = video;
        const modal = document.getElementById('embed-modal');
        if (!modal) return;

        const titleEl = document.getElementById('embed-modal-title');
        const subtitleEl = document.getElementById('embed-modal-subtitle');
        if (titleEl) titleEl.textContent = window.AVi18n.tpl`كود تضمين: ${video.title}`;
        if (subtitleEl) {
            const parts = [
                video.series_name,
                video.season_number ? window.AVi18n.tpl`الموسم ${video.season_number}` : '',
                video.episode_number ? window.AVi18n.tpl`الحلقة ${video.episode_number}` : ''
            ].filter(Boolean);
            subtitleEl.textContent = parts.join(' • ');
        }

        updateModalEmbedCode();
        modal.classList.add('is-open');
    }

    function closeEmbedModal() {
        const modal = document.getElementById('embed-modal');
        if (modal) modal.classList.remove('is-open');
        activeEmbedVideo = null;
    }

    document.getElementById('btn-close-modal-embed')?.addEventListener('click', closeEmbedModal);

    document.querySelectorAll('#embed-modal .btn-color-dot').forEach(btn => {
        btn.addEventListener('click', () => {
            const col = btn.getAttribute('data-col');
            const inp = document.getElementById('modal-embed-color');
            if (inp && col) {
                inp.value = col;
                updateModalEmbedCode();
            }
        });
    });

    ['modal-embed-color', 'modal-embed-watermark', 'modal-embed-skip', 'modal-embed-autoplay', 'modal-embed-banner'].forEach(id => {
        const el = document.getElementById(id);
        if (el) {
            el.addEventListener('input', updateModalEmbedCode);
            el.addEventListener('change', updateModalEmbedCode);
        }
    });

    document.getElementById('btn-copy-modal-embed')?.addEventListener('click', async () => {
        const code = document.getElementById('modal-embed-code')?.value;
        const feedback = document.getElementById('modal-embed-feedback');
        if (!code) return;
        try {
            await navigator.clipboard.writeText(code);
            if (feedback) {
                feedback.textContent = window.AVi18n.t('تم نسخ الكود بنجاح ✓');
                setTimeout(() => { feedback.textContent = ''; }, 3000);
            }
        } catch (_) {
            if (feedback) {
                feedback.textContent = window.AVi18n.t('تعذر النسخ تلقائياً');
                setTimeout(() => { feedback.textContent = ''; }, 3000);
            }
        }
    });

    // --- Content Hub Controller ---
    let allSeriesData = [];
