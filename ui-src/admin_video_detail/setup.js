const params = new URLSearchParams(window.location.search);
    const videoId = params.get('v');
    const feedback = document.getElementById('video-feedback');

    const statusLabels = { READY: window.AVi18n.t('جاهز'), PROCESSING: window.AVi18n.t('قيد المعالجة'), FAILED: window.AVi18n.t('فشل'), CANCELLED: window.AVi18n.t('ملغى'), UPLOADING: window.AVi18n.t('جارٍ الرفع'), UPLOADED: window.AVi18n.t('تم الرفع'), QUEUED: window.AVi18n.t('بالانتظار'), PROBING: window.AVi18n.t('فحص المصدر'), VERIFYING: window.AVi18n.t('تحقق') };
    const visibilityLabels = { PRIVATE: window.AVi18n.t('خاص'), UNLISTED: window.AVi18n.t('غير مدرج'), PUBLIC: window.AVi18n.t('عام'), PASSWORD_PROTECTED: window.AVi18n.t('محمي بكلمة سر') };

    const fmtBytes = (bytes) => {
        if (bytes == null) return '—';
        if (!bytes) return '0 B';
        const sizes = ['B', 'KB', 'MB', 'GB', 'TB'];
        const i = Math.floor(Math.log(bytes) / Math.log(1024));
        return (bytes / Math.pow(1024, i)).toFixed(i >= 3 ? 1 : 2) + ' ' + sizes[i];
    };
    const fmtDate = (iso) => {
        if (!iso) return '—';
        try { return new Date(iso).toLocaleString((document.documentElement.lang === 'en' ? 'en-US' : 'ar'), { dateStyle: 'medium', timeStyle: 'short' }); }
        catch (_) { return iso; }
    };
    const fmtDuration = (sec) => {
        if (!sec || isNaN(sec)) return '00:00';
        const s = Math.round(sec);
        const h = Math.floor(s / 3600);
        const m = Math.floor((s % 3600) / 60);
        const remS = s % 60;
        const mm = String(m).padStart(2, '0');
        const ss = String(remS).padStart(2, '0');
        return h > 0 ? `${h}:${mm}:${ss}` : `${mm}:${ss}`;
    };
    const esc = (s) => String(s == null ? '' : s).replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
    const el = (tag, text, cls = []) => { const e = document.createElement(tag); if (text !== '') e.textContent = String(text); e.classList.add(...cls); return e; };
    // Local HTTP deployments may not expose the asynchronous Clipboard API.
