const el = (tag, text, cls = []) => {
        const e = document.createElement(tag);
        if (text !== '') e.textContent = String(text);
        if (cls.length) e.classList.add(...cls);
        return e;
    };

    const fmtDate = (iso) => {
        if (!iso) return '—';
        try {
            return new Date(iso).toLocaleDateString((document.documentElement.lang === 'en' ? 'en-US' : 'ar'), { year: 'numeric', month: 'short', day: 'numeric' });
        } catch (_) {
            return iso.slice(0, 10);
        }
    };

    const getCsrf = () => {
        for (const c of document.cookie.split(';')) {
            const [k, v] = c.trim().split('=');
            if (k === (document.body.dataset.csrfCookieName || 'aboodvideo_csrf')) return v;
        }
        return '';
    };

    const message = (text, isError = false) => {
        if (!feedback) return;
        feedback.textContent = text;
        feedback.className = `alert alert-${isError ? 'danger' : 'success'}`;
        feedback.classList.remove('hidden');
        window.clearTimeout(message._t);
        message._t = window.setTimeout(() => feedback.classList.add('hidden'), 5000);
    };
