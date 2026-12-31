async function loadAll() {
        if (!videoId) { showError(window.AVi18n.t('لم يتم تحديد فيديو. ارجع للمكتبة واختر فيديو.')); return; }
        let video;
        try {
            const res = await fetch(`/api/v1/admin/videos/${encodeURIComponent(videoId)}`, { credentials: 'include', cache: 'no-store' });
            if (!res.ok) throw new Error();
            video = await res.json();
        } catch (_) {
            showError(window.AVi18n.t('تعذر تحميل بيانات الفيديو — قد يكون محذوفاً.'));
            return;
        }
        render(video);
        document.dispatchEvent(new CustomEvent('abv-video-loaded', {detail: {id: video.id}}));
        selectFromUrl();
        loadJobs(video.id);
    }

    function render(video) {
        /* @include overview_initialize */
/* @include overview_policy */
/* @include overview_assets */
/* @include overview_embed */

    }
