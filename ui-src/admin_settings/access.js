async function loadGeoPolicy() {
        const status = document.getElementById('geo-policy-status');
        try {
            const response = await fetch('/api/v1/admin/analytics/geo-policy', { credentials: 'include', cache: 'no-store' });
            if (!response.ok) throw new Error(`HTTP ${response.status}`);
            const policy = await response.json();
            const enabled = document.getElementById('geo-block-enabled');
            const countries = document.getElementById('geo-block-countries');
            enabled.checked = !!policy.enabled;
            enabled.disabled = !policy.source_ready;
            countries.value = (policy.blocked_countries || []).join(', ');
            if (!policy.source_ready && status) status.textContent = window.AVi18n.t('الحجب غير متاح حتى يمرّر Cloudflare رمز الدولة الموثوق عبر Nginx.');
        } catch (_) { if (status) status.textContent = window.AVi18n.t('تعذر تحميل سياسة الدول.'); }
    }
    async function loadDownloadGate() {
        const input = document.getElementById('download-gate-enabled');
        const button = document.getElementById('download-gate-save');
        const status = document.getElementById('download-gate-status');
        if (!input || !button) return;
        try {
            const response = await fetch('/api/v1/admin/transfer-settings/downloads', { credentials: 'include', cache: 'no-store' });
            if (!response.ok) throw new Error();
            input.checked = (await response.json()).enabled === true;
            input.disabled = button.disabled = false;
        } catch (_) { status.textContent = window.AVi18n.t('تعذر تحميل سياسة التنزيل العامة.'); }
        button.addEventListener('click', async () => {
            button.disabled = true;
            try {
                const response = await fetch('/api/v1/admin/transfer-settings/downloads', { method: 'PUT', credentials: 'include', headers: { 'Content-Type': 'application/json', 'X-CSRF-Token': csrf() }, body: JSON.stringify({ enabled: input.checked }) });
                if (!response.ok) throw new Error();
                status.textContent = window.AVi18n.t('تم حفظ سياسة التنزيل العامة.');
            } catch (_) { status.textContent = window.AVi18n.t('تعذر حفظ سياسة التنزيل العامة.'); }
            finally { button.disabled = false; }
        });
    }
