async function loadPlaybackPolicy() {
        if (!qualityContainer) return;
        try {
            const response = await fetch('/api/v1/admin/quality-settings/playback', { credentials: 'include', cache: 'no-store' });
            if (!response.ok) throw new Error(`HTTP ${response.status}`);
            const policy = await response.json();
            qualityContainer.innerHTML = policy.available_qualities.map(q => `<label class="quality-option"><input type="checkbox" value="${q}" ${policy.enabled_qualities.includes(q) ? 'checked' : ''} ${q === '2160p' && !policy.available_qualities.includes(q) ? 'disabled' : ''}> ${q}</label>`).join('');
            if (qualityStatus) qualityStatus.textContent = window.AVi18n.t('السياسة الحالية مطبقة على قوائم HLS والطلبات المباشرة.');
            qualityContainer.parentElement.querySelector('.v3-policy-warning')?.remove();
            // A failed advisory request must not erase the loaded policy.
            try {
            const conflictResponse = await fetch('/api/v1/admin/quality-settings/playback/conflicts', { credentials: 'include', cache: 'no-store' });
            if (conflictResponse.ok && qualityStatus) {
                const { conflicts = [] } = await conflictResponse.json();
                if (conflicts.length) {
                    const warning = document.createElement('p');
                    warning.className = 'form-hint v3-policy-warning';
                    warning.setAttribute('role', 'alert');
                    warning.textContent = window.AVi18n.t('جودات تمنعها سياسة المشاهدة العامة رغم سماح الباقات بها') + ': ' +
                        conflicts.map(item => item.plan + ' (' + item.qualities.join(', ') + ')').join(' · ');
                    const review = document.createElement('button');
                    review.type = 'button';
                    review.className = 'btn btn-secondary btn-sm';
                    review.textContent = window.AVi18n.t('تحديد جودات الباقات للمراجعة');
                    review.addEventListener('click', () => {
                        const required = new Set(conflicts.flatMap(item => item.qualities));
                        qualityContainer.querySelectorAll('input').forEach(input => {
                            if (required.has(input.value)) input.checked = true;
                        });
                        qualityStatus.textContent = window.AVi18n.t('راجع الجودات المحددة ثم احفظ السياسة.');
                    });
                    warning.append(document.createElement('br'), review);
                    qualityContainer.after(warning);
                }
            }
            } catch (_) {
                if (qualityStatus) qualityStatus.textContent = window.AVi18n.t('تعذر تحميل تعارضات الباقات.');
            }
        } catch (_) { qualityContainer.textContent = window.AVi18n.t('تعذر تحميل سياسة المشاهدة.'); }
    }
    document.getElementById('playback-quality-save')?.addEventListener('click', async () => {
        const button = document.getElementById('playback-quality-save');
        const selected = [...qualityContainer.querySelectorAll('input:checked')].map(input => input.value);
        if (!selected.length) { qualityStatus.textContent = window.AVi18n.t('اختر جودة واحدة على الأقل.'); return; }
        button.disabled = true;
        try {
            const response = await fetch('/api/v1/admin/quality-settings/playback', { method: 'PUT', credentials: 'include', headers: { 'Content-Type': 'application/json', 'X-CSRF-Token': csrf() }, body: JSON.stringify({ enabled_qualities: selected }) });
            if (!response.ok) throw new Error(`HTTP ${response.status}`);
            await loadPlaybackPolicy();
            qualityStatus.textContent = window.AVi18n.t('حُفظت السياسة؛ تسري فوراً على طلبات التشغيل الجديدة.');
        } catch (_) { qualityStatus.textContent = window.AVi18n.t('تعذر حفظ سياسة الجودة.'); }
        finally { button.disabled = false; }
    });

    const subscriptionStatus = document.getElementById('subscription-status');
    const escapeHtml = value => String(value ?? '').replace(/[&<>"']/g, char => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[char]));
