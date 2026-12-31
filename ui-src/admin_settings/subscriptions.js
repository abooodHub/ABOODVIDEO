const subscriptionFetch = async (path, options = {}) => {
        const response = await fetch(`/api/v1/admin/subscriptions${path}`, {
            credentials: 'include', cache: 'no-store', ...options,
            headers: { ...(options.body ? {'Content-Type':'application/json'} : {}), 'X-CSRF-Token': csrf(), ...(options.headers || {}) }
        });
        if (!response.ok) throw new Error(`HTTP ${response.status}`);
        return response.status === 204 ? {} : response.json();
    };
    async function loadSubscriptionPlans() {
        const container = document.getElementById('subscription-plans');
        if (!container) return;
        try {
            const result = await subscriptionFetch('/plans');
            const planSelect = document.getElementById('subscription-plan-code');
            if (planSelect) { const selected = planSelect.value; planSelect.innerHTML = result.plans.filter(plan => plan.is_active).map(plan => `<option value="${escapeHtml(plan.code)}">${escapeHtml(plan.name)} (${escapeHtml(plan.code)})</option>`).join(''); if ([...planSelect.options].some(option => option.value === selected)) planSelect.value = selected; }
            container.innerHTML = result.plans.map(plan => `<article class="settings-card subscription-plan" data-plan="${escapeHtml(plan.code)}" data-plan-name="${escapeHtml(plan.name)}"><div class="settings-card-header"><div class="settings-card-title"><h3>${escapeHtml(plan.name)} (${escapeHtml(plan.code)})</h3></div></div><div class="settings-card-body"><div class="quality-options-grid">${result.available_qualities.map(q => `<label class="quality-option"><input type="checkbox" data-quality="${q}" ${plan.allowed_qualities.includes(q)?'checked':''}> ${q}</label>`).join('')}</div><div><label class="quality-option"><input type="checkbox" data-codec="h264" ${plan.allowed_codecs.includes('h264')?'checked':''}> ترميز H.264</label> <label class="quality-option"><input type="checkbox" data-codec="h265" ${plan.allowed_codecs.includes('h265')?'checked':''}> ترميز H.265</label></div><label class="quality-option"><input type="checkbox" data-flag="allow_hdr" ${plan.allow_hdr?'checked':''}> HDR</label> <label class="quality-option"><input type="checkbox" data-flag="allow_dolby_vision" ${plan.allow_dolby_vision?'checked':''}> Dolby Vision</label><div class="form-row"><label class="form-label">المشاهدات المتزامنة</label><input class="input" data-value="max_concurrent_streams" type="number" min="1" max="20" value="${Number(plan.max_concurrent_streams)}"><label class="form-label">مدة الباقة بالأيام</label><input class="input" data-value="duration_days" type="number" min="1" max="3650" value="${plan.duration_days ?? ''}" placeholder="بلا انتهاء"></div><label class="quality-option"><input type="checkbox" data-flag="is_active" ${plan.is_active?'checked':''}> مفعلة</label><p class="form-hint" data-plan-status role="status"></p><button type="button" class="btn btn-primary" data-save-plan>حفظ ${escapeHtml(plan.code)}</button></div></article>`).join('');
            container.querySelectorAll('[data-save-plan]').forEach(button => button.addEventListener('click', async () => {
                const card = button.closest('[data-plan]'); const status = card.querySelector('[data-plan-status]');
                const number = key => { const input = card.querySelector(`[data-value="${key}"]`); return input.value === '' ? null : Number(input.value); };
                const payload = { name: card.dataset.planName,
                    allowed_qualities: [...card.querySelectorAll('[data-quality]:checked')].map(input => input.dataset.quality),
                    allowed_codecs: [...card.querySelectorAll('[data-codec]:checked')].map(input => input.dataset.codec),
                    allow_hdr: card.querySelector('[data-flag="allow_hdr"]').checked,
                    allow_dolby_vision: card.querySelector('[data-flag="allow_dolby_vision"]').checked,
                    is_active: card.querySelector('[data-flag="is_active"]').checked,
                    max_concurrent_streams: number('max_concurrent_streams'), duration_days: number('duration_days') };
                if (!payload.allowed_qualities.length) { status.textContent = window.AVi18n.t('اختر جودة واحدة على الأقل.'); return; }
                button.disabled = true;
                try { await subscriptionFetch(`/plans/${encodeURIComponent(card.dataset.plan)}`, {method:'PUT', body:JSON.stringify(payload)}); status.textContent = window.AVi18n.t('تم حفظ السياسة وتطبيقها على التفويض التالي.'); }
                catch (_) { status.textContent = window.AVi18n.t('تعذر حفظ الباقة.'); }
                finally { button.disabled = false; }
            }));
        } catch (_) { container.textContent = window.AVi18n.t('تعذر تحميل الباقات.'); }
    }
    document.getElementById('subscription-create-plan')?.addEventListener('click', async event => {
        const button = event.currentTarget; const status = document.getElementById('subscription-create-status');
        const payload = {
            code: document.getElementById('subscription-new-code').value.trim().toUpperCase(),
            name: document.getElementById('subscription-new-name').value.trim(),
            allowed_qualities: [...document.querySelectorAll('[data-new-quality]:checked')].map(input => input.dataset.newQuality),
            allowed_codecs: [...document.querySelectorAll('[data-new-codec]:checked')].map(input => input.dataset.newCodec),
            allow_hdr: document.getElementById('subscription-new-hdr').checked,
            allow_dolby_vision: document.getElementById('subscription-new-dv').checked,
            max_concurrent_streams: Number(document.getElementById('subscription-new-concurrency').value),
            duration_days: Number(document.getElementById('subscription-new-duration').value), is_active: true
        };
        if (!payload.code || !payload.name || !payload.allowed_qualities.length) { status.textContent = window.AVi18n.t('أدخل رمزًا واسمًا واختر جودة واحدة على الأقل.'); return; }
        button.disabled = true;
        try { await subscriptionFetch('/plans', {method:'POST', body:JSON.stringify(payload)}); status.textContent = window.AVi18n.t('تم إنشاء الباقة.'); await loadSubscriptionPlans(); }
        catch (_) { status.textContent = window.AVi18n.t('تعذر إنشاء الباقة؛ تحقق من الرمز والسياسة.'); }
        finally { button.disabled = false; }
    });
    const userSearch = document.getElementById('subscription-user-search');
    let userSearchTimer;
    userSearch?.addEventListener('input', () => {
        clearTimeout(userSearchTimer);
        userSearchTimer = setTimeout(async () => {
            const select = document.getElementById('subscription-user-results'); const q = userSearch.value.trim();
            if (q.length < 2) { select.innerHTML = '<option value="">ابحث عن مستخدم</option>'; return; }
            try { const result = await subscriptionFetch(`/users?q=${encodeURIComponent(q)}`); select.innerHTML = '<option value="">اختر مستخدمًا</option>' + result.users.map(user => `<option value="${escapeHtml(user.id)}">${escapeHtml(user.username)} — ${escapeHtml(user.email)}</option>`).join(''); }
            catch (_) { select.innerHTML = '<option value="">تعذر البحث</option>'; }
        }, 250);
    });
    document.getElementById('subscription-assign')?.addEventListener('click', async event => {
        const button = event.currentTarget; const userId = document.getElementById('subscription-user-results').value;
        if (!userId) { subscriptionStatus.textContent = window.AVi18n.t('اختر مستخدمًا أولًا.'); return; }
        const expiryValue = document.getElementById('subscription-expiry').value;
        const payload = {user_id:userId, plan_code:document.getElementById('subscription-plan-code').value};
        if (expiryValue) payload.expires_at = new Date(expiryValue).toISOString();
        button.disabled = true;
        try { await subscriptionFetch('/members', {method:'POST', body:JSON.stringify(payload)}); subscriptionStatus.textContent = window.AVi18n.t('تم تعيين الباقة.'); await loadSubscriptionData(); }
        catch (_) { subscriptionStatus.textContent = window.AVi18n.t('تعذر تعيين الباقة.'); }
        finally { button.disabled = false; }
    });
    async function loadSubscriptionData() {
        const membersNode = document.getElementById('subscription-members'); const sessionsNode = document.getElementById('playback-active-sessions');
        if (!membersNode || !sessionsNode) return;
        try {
            const memberQuery = document.getElementById('subscription-member-search')?.value.trim() || '';
            const memberStatus = document.getElementById('subscription-member-status')?.value || '';
            const [members, sessions] = await Promise.all([subscriptionFetch(`/members?q=${encodeURIComponent(memberQuery)}&status=${encodeURIComponent(memberStatus)}`), subscriptionFetch('/sessions')]);
            membersNode.innerHTML = `<h4>${window.AVi18n.t('سجل الاشتراكات')}</h4><div class="table-responsive"><table class="admin-table"><thead><tr><th>المستخدم</th><th>الباقة</th><th>الحالة</th><th>الانتهاء</th><th>إجراء</th></tr></thead><tbody>${members.members.map(item => `<tr><td>${escapeHtml(item.username)}<br>${escapeHtml(item.email)}</td><td>${escapeHtml(item.plan_name)}</td><td>${escapeHtml(item.status)}</td><td>${escapeHtml(item.expires_at ? new Date(item.expires_at).toLocaleString() : '—')}</td><td>${item.status==='active'?`<button class="btn btn-secondary" data-extend="${escapeHtml(item.subscription_id)}">+30 يوم</button> <button class="btn btn-secondary" data-cancel="${escapeHtml(item.subscription_id)}">إلغاء</button>`:'—'}</td></tr>`).join('') || '<tr><td colspan="5">لا توجد سجلات اشتراك.</td></tr>'}</tbody></table></div>`;
            membersNode.querySelectorAll('[data-extend]').forEach(button => button.addEventListener('click', async () => { try { await subscriptionFetch(`/members/${button.dataset.extend}/extend`, {method:'POST', body:JSON.stringify({days:30})}); await loadSubscriptionData(); } catch (_) { subscriptionStatus.textContent = window.AVi18n.t('تعذر تمديد الاشتراك.'); } }));
            membersNode.querySelectorAll('[data-cancel]').forEach(button => button.addEventListener('click', async () => { try { await subscriptionFetch(`/members/${button.dataset.cancel}/cancel`, {method:'POST', body:'{}'}); await loadSubscriptionData(); } catch (_) { subscriptionStatus.textContent = window.AVi18n.t('تعذر إلغاء الاشتراك.'); } }));
            sessionsNode.innerHTML = `<h4>${window.AVi18n.t('جلسات المشاهدة النشطة')} (${Number(sessions.total)})</h4><div class="table-responsive"><table class="admin-table"><thead><tr><th>المستخدم</th><th>الفيديو</th><th>الباقة</th><th>آخر نشاط</th><th></th></tr></thead><tbody>${sessions.sessions.map(item => `<tr><td>${escapeHtml(item.user_id)}</td><td>${escapeHtml(item.video_id)}</td><td>${escapeHtml(item.plan)}</td><td>${escapeHtml(item.last_seen_at ? new Date(Number(item.last_seen_at)*1000).toLocaleString() : '—')}</td><td><button class="btn btn-secondary" data-end-session="${escapeHtml(item.session_id)}">إنهاء</button></td></tr>`).join('') || '<tr><td colspan="5">لا توجد جلسات نشطة.</td></tr>'}</tbody></table></div>`;
            sessionsNode.querySelectorAll('[data-end-session]').forEach(button => button.addEventListener('click', async () => { try { await subscriptionFetch(`/sessions/${encodeURIComponent(button.dataset.endSession)}`, {method:'DELETE'}); await loadSubscriptionData(); } catch (_) { subscriptionStatus.textContent = window.AVi18n.t('تعذر إنهاء الجلسة.'); } }));
        } catch (_) { membersNode.textContent = window.AVi18n.t('تعذر تحميل الاشتراكات أو الجلسات.'); }
    }
    document.getElementById('subscription-member-search')?.addEventListener('input', () => {
        clearTimeout(userSearchTimer); userSearchTimer = setTimeout(loadSubscriptionData, 250);
    });
    document.getElementById('subscription-member-status')?.addEventListener('change', loadSubscriptionData);
    document.getElementById('subscription-refresh')?.addEventListener('click', loadSubscriptionData);
    loadGeoPolicy();
    loadPlaybackPolicy();
    loadTransferPolicy();
    loadDownloadGate();

    loadEmbedSettings();
    const subPolicyUrl = '/api/v1/admin/embed-settings/subtitle-policy';
    const subStatus = document.getElementById('sub-policy-status');
