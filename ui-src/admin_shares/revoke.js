function openRevokeModal() {
    modalReturnFocus = document.activeElement;
    revokeModal.removeAttribute('hidden');
    revokeConfirm.disabled = false;
    document.getElementById('revokeModalTitle').textContent = window.AVi18n.t(deleteRecord ? 'حذف سجل الرابط' : 'تأكيد الإلغاء');
    revokeModal.querySelector('.modal-body p').textContent = window.AVi18n.t(deleteRecord ? 'سيُحذف سجل المشاركة الملغاة نهائيًا. سيبقى الفيديو الأصلي محفوظًا.' : 'هل أنت متأكد أنك تريد إلغاء هذا الرابط؟ لن يتمكن أحد من الوصول إليه بعد الآن.');
    revokeConfirm.textContent = window.AVi18n.t(deleteRecord ? 'تأكيد الحذف' : 'تأكيد الإلغاء');
    document.addEventListener('keydown', onEscClose);
    revokeClose.focus();
  }

  function closeRevokeModal() {
    revokeModal.setAttribute('hidden', '');
    pendingId = null;
    document.removeEventListener('keydown', onEscClose);
    if (modalReturnFocus && modalReturnFocus.isConnected) modalReturnFocus.focus();
    modalReturnFocus = null;
  }

  function onEscClose(e) {
    if (e.key === 'Escape') {
      e.preventDefault();
      closeRevokeModal();
      return;
    }
    if (e.key !== 'Tab') return;
    const focusable = [...revokeModal.querySelectorAll('button:not([disabled]), a[href], input:not([disabled]), select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex="-1"])')]
      .filter((element) => element.getClientRects().length > 0);
    if (!focusable.length) {
      e.preventDefault();
      revokeModal.focus();
      return;
    }
    const first = focusable[0];
    const last = focusable[focusable.length - 1];
    if (e.shiftKey && (document.activeElement === first || !revokeModal.contains(document.activeElement))) {
      e.preventDefault();
      last.focus();
    } else if (!e.shiftKey && (document.activeElement === last || !revokeModal.contains(document.activeElement))) {
      e.preventDefault();
      first.focus();
    }
  }

  revokeCancel.addEventListener('click', closeRevokeModal);
  revokeClose.addEventListener('click',  closeRevokeModal);

  revokeModal.addEventListener('click', e => {
    if (e.target === revokeModal) closeRevokeModal();
  });

  revokeConfirm.addEventListener('click', async () => {
    if (!pendingId) return;

    revokeConfirm.disabled = true;
    revokeConfirm.textContent = window.AVi18n.t(deleteRecord ? 'جارٍ الحذف…' : 'جاري الإلغاء…');

    try {
      const res = await fetch(`/api/v1/drive/shares/${pendingId}/${deleteRecord ? "record" : "revoke"}`, {
        method: deleteRecord ? 'DELETE' : 'PATCH',
        headers: { 'Content-Type': 'application/json', 'X-CSRF-Token': csrfToken() },
        credentials: 'same-origin',
      });

      if (!res.ok) throw new Error(`HTTP ${res.status}`);

      await fetchShares();
      showToast(window.AVi18n.t(deleteRecord ? 'تم حذف سجل الرابط' : 'تم إلغاء الرابط بنجاح'), 'success');
      closeRevokeModal();
    } catch (err) {
      console.error('[admin_shares] revoke error:', err);
      showToast(window.AVi18n.t(deleteRecord ? 'تعذر حذف سجل الرابط' : 'فشل إلغاء الرابط، حاول مجدداً'), 'error');
      revokeConfirm.disabled = false;
      revokeConfirm.textContent = window.AVi18n.t('تأكيد الإلغاء');
    }
  });

  /* ── Data Fetch ──────────────────────────────────────────────── */
