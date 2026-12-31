const dropzone = document.getElementById('dropzone');
    if (!dropzone || dropzone.dataset.uploadInitialized === 'true') return;
    dropzone.dataset.uploadInitialized = 'true';
    if (window.location.hash === '#transcoding' && window.parent === window) {
        window.location.replace('/admin/settings#encoder');
        return;
    }
    // --- CSRF Token Helper ---
    function getCsrfToken() {
        const cookies = document.cookie.split(';');
        for (let c of cookies) {
            const [k, v] = c.trim().split('=');
            if (k === (document.body.dataset.csrfCookieName || 'aboodvideo_csrf')) return v;
        }
        return '';
    }

    // --- Format Helpers ---
