async function loadTransferPolicy() {
        try {
            const response = await fetch('/api/v1/admin/transfer-settings', { credentials: 'include', cache: 'no-store' });
            if (!response.ok) throw new Error(`HTTP ${response.status}`);
            const policy = await response.json();
            setTransferRate('playback', policy.playback_kbps);
            setTransferRate('upload', policy.upload_kbps);
            document.getElementById('transfer-concurrency').value = policy.concurrent_uploads;
        } catch (_) { document.getElementById('transfer-policy-status').textContent = window.AVi18n.t('تعذر تحميل حدود النقل.'); }
    }
    function setTransferRate(kind, rate) {
        const select = document.getElementById(`transfer-${kind}-rate`);
        const input = document.getElementById(`transfer-${kind}-kbps`);
        const known = [...select.options].some(option => option.value !== 'custom' && Number(option.value) === Number(rate));
        if (!known && Number(rate) > 0 && ![...select.options].some(option => option.value === 'custom-value')) {
            const customOption = document.createElement('option'); customOption.value = 'custom-value'; customOption.textContent = window.AVi18n.tpl`مخصص (${rate} Kbps)`; select.insertBefore(customOption, select.lastElementChild);
        }
        select.value = known ? String(rate) : (Number(rate) > 0 ? 'custom-value' : '0');
        input.value = Number(rate) || 0;
        input.classList.toggle('is-visible', select.value === 'custom' || select.value === 'custom-value');
    }
    ['playback', 'upload'].forEach(kind => document.getElementById(`transfer-${kind}-rate`)?.addEventListener('change', event => {
        const input = document.getElementById(`transfer-${kind}-kbps`);
        input.classList.toggle('is-visible', ['custom', 'custom-value'].includes(event.target.value));
        if (!['custom', 'custom-value'].includes(event.target.value)) input.value = event.target.value;
    }));
    document.getElementById('transfer-policy-save')?.addEventListener('click', async () => {
        const status = document.getElementById('transfer-policy-status');
        const button = document.getElementById('transfer-policy-save');
        const payload = {
            playback_kbps: transferRateValue('playback'),
            upload_kbps: transferRateValue('upload'),
            concurrent_uploads: Number(document.getElementById('transfer-concurrency').value)
        };
        if (!Number.isInteger(payload.playback_kbps) || !Number.isInteger(payload.upload_kbps) || !Number.isInteger(payload.concurrent_uploads) || payload.playback_kbps < 0 || payload.upload_kbps < 0 || payload.concurrent_uploads < 1 || payload.concurrent_uploads > 8) { status.textContent = window.AVi18n.t('تحقق من القيم: السرعات صفر أو أكثر والتزامن من 1 إلى 8.'); return; }
        button.disabled = true;
        try {
            const response = await fetch('/api/v1/admin/transfer-settings', { method: 'PUT', credentials: 'include', headers: { 'Content-Type': 'application/json', 'X-CSRF-Token': csrf() }, body: JSON.stringify(payload) });
            if (!response.ok) throw new Error(`HTTP ${response.status}`);
            status.textContent = window.AVi18n.t('حُفظت الإعدادات؛ حد المشاهدة لكل استجابة، وحد الرفع لواجهة الإدارة الرسمية.');
        } catch (_) { status.textContent = window.AVi18n.t('تعذر حفظ حدود النقل.'); }
        finally { button.disabled = false; }
    });
    function transferRateValue(kind) {
        const selected = document.getElementById(`transfer-${kind}-rate`).value;
        return ['custom', 'custom-value'].includes(selected) ? Number(document.getElementById(`transfer-${kind}-kbps`).value) : Number(selected);
    }
    document.getElementById('geo-block-save')?.addEventListener('click', async () => {
        const status = document.getElementById('geo-policy-status');
        const button = document.getElementById('geo-block-save');
        const codes = document.getElementById('geo-block-countries').value.split(',').map(code => code.trim().toUpperCase()).filter(Boolean);
        if (codes.some(code => !/^[A-Z]{2}$/.test(code) || ['XX', 'T1'].includes(code))) { status.textContent = window.AVi18n.t('اكتب رموز دول من حرفين مثل US, CA.'); return; }
        button.disabled = true;
        try {
            const response = await fetch('/api/v1/admin/analytics/geo-policy', { method: 'PUT', credentials: 'include', headers: { 'Content-Type': 'application/json', 'X-CSRF-Token': csrf() }, body: JSON.stringify({ enabled: document.getElementById('geo-block-enabled').checked, blocked_countries: [...new Set(codes)] }) });
            if (!response.ok) throw new Error(`HTTP ${response.status}`);
            const policy = await response.json();
            document.getElementById('geo-block-enabled').checked = policy.enabled;
            document.getElementById('geo-block-countries').value = policy.blocked_countries.join(', ');
            status.textContent = window.AVi18n.t('حُفظت السياسة وتُطبّق على طلبات المشاهدة.');
        } catch (_) { status.textContent = window.AVi18n.t('تعذر حفظ السياسة. تحقق من جلسة الإدارة ورمز الحماية.'); }
        finally { button.disabled = false; }
    });

    const qualityStatus = document.getElementById('playback-quality-status');
    const qualityContainer = document.getElementById('playback-quality-options');
