const qualityTools = document.getElementById('quality-series-tools');
        if (qualityTools) { qualityTools.dataset.seriesName = video.series_name || ''; qualityTools.dataset.videoId = video.id; }
        document.dispatchEvent(new CustomEvent('abv-series-quality', {detail: {name: video.series_name || '', id: video.id}}));
        document.getElementById('video-loading').classList.add('hidden');
        document.getElementById('video-detail').classList.remove('hidden');
        document.title = `${video.title} | ABOODVIDEO`;

        document.getElementById('detail-title').textContent = video.title;
        const parts = [video.category, video.series_name, video.season_number != null ? window.AVi18n.tpl`الموسم ${video.season_number}` : '', video.episode_number != null ? window.AVi18n.tpl`الحلقة ${video.episode_number}` : ''].filter(Boolean);
        document.getElementById('detail-subtitle').textContent = parts.join(' · ');

        const badges = document.getElementById('detail-badges');
        badges.replaceChildren(
            el('span', statusLabels[video.status] || video.status, ['badge', `status-${String(video.status).toLowerCase()}`]),
            el('span', visibilityLabels[video.visibility] || video.visibility, ['badge', 'badge-muted']),
        );
        const top = (video.available_renditions || []).map(item => item.quality)
            .sort((a, b) => parseInt(b, 10) - parseInt(a, 10))[0];

        const bcrumb = document.getElementById('breadcrumb-title');
        if (bcrumb) bcrumb.textContent = video.title;

        const thumb = document.getElementById('detail-thumb');
        if (video.status === 'READY') {
            const img = new Image();
            img.alt = '';
            img.onload = () => thumb.replaceChildren(img);
            img.onerror = () => {};
            img.src = `/api/v1/admin/videos/${video.id}/poster`;
        }

        const preview = document.getElementById('btn-preview');
        const heroPlay = document.getElementById('hero-play-action');
        if (video.status === 'READY') {
            const watchUrl = `/admin/videos/${encodeURIComponent(String(video.id))}/watch`;
            preview.href = watchUrl;
            preview.classList.remove('hidden');
            if (heroPlay) heroPlay.href = watchUrl;
        } else if (heroPlay) {
            heroPlay.hidden = true;
        }

        const inspectBtn = document.getElementById('btn-inspect');
        if (inspectBtn) {
            inspectBtn.href = `/admin/videos/detail?v=${encodeURIComponent(String(video.id))}#inspection`;
            inspectBtn.addEventListener('click', event => {
                event.preventDefault();
                const url = new URL(location.href); url.hash = 'inspection'; history.pushState(null,'',url);
                selectFromUrl(); document.getElementById('video-inspector')?.scrollIntoView({behavior:'smooth',block:'start'});
            });
        }

        const quickEmbedBtn = document.getElementById('btn-quick-embed');
        if (quickEmbedBtn) {
            quickEmbedBtn.addEventListener('click', () => {
                activateTab('sharing');
                const embedSec = document.getElementById('embed-generator-section');
                if (embedSec) embedSec.scrollIntoView({ behavior: 'smooth' });
            });
        }

        document.getElementById('btn-copy-link').addEventListener('click', async () => {
            const link = video.share_id && !video.share_revoked
                ? `${window.location.origin}/watch/${video.share_id}`
                : `${window.location.origin}/admin/videos/${video.id}/watch`;
            try { await copyText(link); feedbackMessage(window.AVi18n.t('تم نسخ رابط المشاهدة.')); }
            catch (_) { feedbackMessage(window.AVi18n.t('تعذر نسخ الرابط.'), true); }
        });

        // Populate Header & Human-readable Specs box
        const qualityText = top ? (top === '2160p' ? '4K UHD' : top) : (video.source_resolution_height ? `${video.source_resolution_height}p` : '—');
        const durationText = fmtDuration(video.source_duration_seconds);

        const specQuality = document.getElementById('spec-quality');
        if (specQuality) specQuality.textContent = qualityText;

        const specDuration = document.getElementById('spec-duration');
        if (specDuration) specDuration.textContent = durationText;

        const sourceLabel = video.studio_package ? window.AVi18n.t('حزمة Studio') : window.AVi18n.t('المصدر');
        const specSize = document.getElementById('spec-size');
        if (video.studio_package && specSize) specSize.parentElement.querySelector('.kpi-label').textContent = sourceLabel;
        if (specSize) specSize.textContent = fmtBytes(video.source_size_bytes);

        const specSubs = document.getElementById('spec-subtitles');
        if (specSubs && !specSubs.dataset.loaded) specSubs.textContent = String(video.subtitle_count ?? 0);

        // Download Policy Controls
        const policySelect = document.getElementById('detail-policy-select');
        const effectiveBadge = document.getElementById('detail-effective-badge');
        const directDlBtn = document.getElementById('btn-direct-download');
        const savePolicyBtn = document.getElementById('btn-save-policy');
        const policyFeedback = document.getElementById('policy-feedback');
