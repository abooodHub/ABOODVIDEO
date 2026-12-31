'use strict';

    const UI = window.AboodUI || {};

    function getCookie(name) {
        const v = document.cookie.match('(^|;) ?' + name + '=([^;]*)(;|$)');
        return v ? v[2] : null;
    }
    const csrfToken = getCookie(document.body.dataset.csrfCookieName || 'aboodvideo_csrf') || '';

    const esc = (s) => String(s == null ? '' : s).replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));

    let currentTab = 'active';
    let showTestJobs = false;
    let statusFilter = '';
    let searchFilter = '';
    let cachedJobs = [];
    let cachedStudioItems = [];
    let jobsPage = 1;
    let jobsTotal = 0;
    const jobsPageSize = 25;
    let jobsRequestInFlight = false;
    let workerRequestInFlight = false;
    let localStudioRequestInFlight = false;
    let currentDiagData = null;

    /* ------------------------------------------------------------
       1. Toast & Confirmation Handlers
       ------------------------------------------------------------ */
    function showFeedback(message, isError = false) {
        if (UI.showToast) {
            UI.showToast(message, isError ? 'danger' : 'success');
        }
        const box = document.getElementById('processing-feedback');
        if (box) {
            box.textContent = message;
            box.className = `alert ${isError ? 'alert-danger' : 'alert-success'}`;
            box.classList.remove('hidden');
            window.clearTimeout(showFeedback._t);
            showFeedback._t = window.setTimeout(() => box.classList.add('hidden'), 5000);
        }
    }

    function confirmAction(message, isDanger = true) {
        if (UI.confirm) {
            return UI.confirm({
                title: window.AVi18n.t('تأكيد الإجراء'),
                message: message,
                confirmText: window.AVi18n.t('تأكيد'),
                cancelText: window.AVi18n.t('إلغاء'),
                danger: isDanger
            });
        }
        return new Promise(resolve => {
            const modal = document.getElementById('processing-confirm');
            const yes = document.getElementById('processing-confirm-yes');
            const no = document.getElementById('processing-confirm-no');
            const closeBtn = document.getElementById('processing-confirm-close');
            document.getElementById('processing-confirm-text').textContent = message;
            modal.classList.add('is-open');

            const finish = (val) => {
                modal.classList.remove('is-open');
                yes.removeEventListener('click', onYes);
                no.removeEventListener('click', onNo);
                if (closeBtn) closeBtn.removeEventListener('click', onNo);
                resolve(val);
            };
            const onYes = () => finish(true);
            const onNo = () => finish(false);
            yes.addEventListener('click', onYes);
            no.addEventListener('click', onNo);
            if (closeBtn) closeBtn.addEventListener('click', onNo);
            yes.focus();
        });
    }

    /* ------------------------------------------------------------
       2. Worker Health Telemetry
       ------------------------------------------------------------ */
