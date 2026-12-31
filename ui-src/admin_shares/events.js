function bindRowEvents() {
    tableBody.querySelectorAll('.edit-share-btn').forEach(btn => {
      btn.addEventListener('click', () => {
        const share = allShares.find(s => s.id === btn.dataset.id);
        if (share) openEditor(share, btn);
      });
    });
    // Copy link buttons
    tableBody.querySelectorAll('.copy-btn').forEach(btn => {
      btn.addEventListener('click', () => {
        const url = btn.dataset.url;
        if (!url) {
          showToast(window.AVi18n.t('لا يوجد رابط متاح'), 'error');
          return;
        }
        navigator.clipboard.writeText(url)
          .then(() => showToast(window.AVi18n.t('تم نسخ الرابط'), 'success'))
          .catch(() => showToast(window.AVi18n.t('فشل نسخ الرابط'), 'error'));
      });
    });

    // Revoke buttons → open modal
    tableBody.querySelectorAll('.revoke-btn').forEach(btn => {
      btn.addEventListener('click', () => {
        pendingId = btn.dataset.id;
        deleteRecord = btn.dataset.deleteRecord === "true";
        openRevokeModal();
      });
    });
  }

  function syncAccess() {
    const protectedLink = editorForm.elements.access.value === 'password';
    el('PasswordWrap').hidden = !protectedLink;
    el('Password').required = protectedLink && !editingShare?.password_required;
    if (!protectedLink) el('Password').value = '';
    el('PasswordHint').textContent = editingShare?.password_required
      ? 'اتركه فارغًا للإبقاء على كلمة المرور الحالية.' : 'أدخل كلمة مرور للرابط.';
  }
