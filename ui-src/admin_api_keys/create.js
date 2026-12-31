const keyForm = document.getElementById('key-form');
    if (keyForm) {
        keyForm.addEventListener('submit', async (e) => {
            e.preventDefault();
            const name = document.getElementById('key-name').value.trim();
            if (!name) {
                message(window.AVi18n.t('يرجى إدخال اسم للمفتاح.'), true);
                return;
            }
            const scopes = [...document.querySelectorAll('.key-scope:checked')].map(cb => cb.value);
            if (!scopes.length) {
                message(window.AVi18n.t('اختر صلاحية واحدة على الأقل للمفتاح.'), true);
                return;
            }
            const expiry = document.getElementById('key-expiry').value;
            const payload = { name, scopes };
            if (expiry) payload.expires_in_days = Number(expiry);

            const btn = document.getElementById('key-create-btn');
            btn.disabled = true;
            try {
                const res = await fetch('/api/v1/admin/keys', {
                    method: 'POST',
                    credentials: 'include',
                    headers: { 'Content-Type': 'application/json', 'X-CSRF-Token': getCsrf() },
                    body: JSON.stringify(payload),
                });
                const data = await res.json().catch(() => ({}));
                if (!res.ok) throw new Error(window.AVi18n.t(data.detail) || window.AVi18n.t('خطأ غير معروف'));

                document.getElementById('key-raw').value = data.raw_key;
                document.getElementById('key-result').classList.remove('hidden');
                document.getElementById('key-result').classList.add('is-open');
                document.getElementById('key-result').setAttribute('aria-hidden','false');
                document.getElementById('createApiKeyModal')?.classList.remove('is-open');
                document.getElementById('createApiKeyModal')?.setAttribute('aria-hidden','true');
                message(window.AVi18n.t('تم إنشاء المفتاح بنجاح — انسخ الرمز السري الآن.'));
                currentPage = 1;
                fetchKeys();
            } catch (err) {
                message(window.AVi18n.t('تعذر إنشاء المفتاح: ') + window.AVi18n.t(err.message), true);
            } finally {
                btn.disabled = false;
            }
        });
    }

    // --- Copy Key Handler ---
    const btnCopy = document.getElementById('key-copy');
    if (btnCopy) {
        btnCopy.addEventListener('click', () => {
            const key = document.getElementById('key-raw').value;
            if (key) {
                navigator.clipboard.writeText(key).then(
                    () => message(window.AVi18n.t('تم نسخ المفتاح إلى الحافظة بنجاح.')),
                    () => message(window.AVi18n.t('تعذر النسخ إلى الحافظة.'), true)
                );
            }
        });
    }

    // --- Revoke Confirmation Handlers ---
    const btnConfirmNo = document.getElementById('keys-confirm-no');
    if (btnConfirmNo) {
        btnConfirmNo.addEventListener('click', () => {
            pendingRevoke = null;
            document.getElementById('keys-confirm').classList.remove('is-open');
        });
    }

    const btnConfirmYes = document.getElementById('keys-confirm-yes');
    if (btnConfirmYes) {
        btnConfirmYes.addEventListener('click', async () => {
            if (!pendingRevoke) return;
            const id = pendingRevoke;
            pendingRevoke = null;
            document.getElementById('keys-confirm').classList.remove('is-open');
            try {
                const res = await fetch(`/api/v1/admin/keys/${id}/revoke`, {
                    method: 'POST',
                    credentials: 'include',
                    headers: { 'X-CSRF-Token': getCsrf() },
                });
                if (res.ok) {
                    message(window.AVi18n.t('تم إلغاء صلاحية المفتاح بنجاح.'));
                    fetchKeys();
                } else {
                    message(window.AVi18n.t('تعذر إلغاء المفتاح.'), true);
                }
            } catch (_) {
                message(window.AVi18n.t('تعذر الاتصال بالخادم أثناء إلغاء المفتاح.'), true);
            }
        });
    }
