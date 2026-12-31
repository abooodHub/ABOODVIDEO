function openEditor(share, trigger) {
    editingShare = share;
    editorTrigger = trigger || document.activeElement;
    const state = resolveStatus(share);
    el('Name').textContent = share.target_name || 'محتوى مشترك';
    el('Type').textContent = typeLabel(share.target_type);
    el('Status').textContent = STATUS_LABELS[state];
    el('Status').className = 'status-badge ' + state;
    el('Created').textContent = 'أُنشئ في ' + formatDate(share.created_at);
    const poster = el('Poster');
    poster.hidden = share.target_type !== 'video';
    if (!poster.hidden) {
      poster.src = '/api/v1/admin/videos/' + encodeURIComponent(share.target_id) + '/poster?thumbnail=true';
      poster.onerror = () => { poster.hidden = true; };
    } else { poster.removeAttribute('src'); }
    editorForm.elements.access.value = share.password_required ? 'password' : 'link';
    el('Password').value = '';
    el('Download').checked = !!share.allow_download;
    el('Expiry').value = 'keep';
    el('ExpiryHint').textContent = share.expires_at ? 'الموعد الحالي: ' + formatDate(share.expires_at) : 'الرابط الحالي دون انتهاء.';
    const url = new URL(share.share_url, location.origin);
    const valid = url.origin === location.origin && url.pathname.startsWith('/preview/share/');
    el('Url').value = valid ? url.href : '';
    el('Open').href = valid ? url.href : '#';
    el('Open').hidden = !valid || state !== 'active';
    el('Copy').disabled = !valid || state !== 'active';
    el('More').hidden = state === 'revoked';
    el('More').open = false;
    el('Rotate').disabled = state !== 'active';
    el('Save').disabled = state === 'revoked';
    editorForm.querySelectorAll('input:not([readonly]), select').forEach(input => input.disabled = state === 'revoked');
    el('Message').textContent = '';
    syncAccess();
    editor.showModal();
    el('Close').focus();
  }

  function closeEditor() { if (editor.open) editor.close(); }
  editor.addEventListener('close', () => {
    el('Password').value = '';
    editingShare = null;
    if (editorTrigger?.isConnected) editorTrigger.focus();
    editorTrigger = null;
  });
  el('Close').addEventListener('click', closeEditor);
  el('Cancel').addEventListener('click', closeEditor);
  editor.addEventListener('click', e => { if (e.target === editor) closeEditor(); });
  editorForm.querySelectorAll('[name="access"]').forEach(input => input.addEventListener('change', syncAccess));

  async function editorRequest(path, method, body) {
    const response = await fetch(path, {
      method, credentials: 'same-origin',
      headers: { 'Content-Type': 'application/json', 'X-CSRF-Token': csrfToken() },
      ...(body ? { body: JSON.stringify(body) } : {}),
    });
    if (!response.ok) {
      const detail = await response.json().catch(() => ({}));
      throw new Error(typeof detail.detail === 'string' ? detail.detail : 'تعذر تنفيذ الطلب');
    }
    return response.json();
  }
  editorForm.addEventListener('submit', async e => {
    e.preventDefault();
    if (!editingShare) return;
    const payload = { allow_download: el('Download').checked, password_action: 'keep' };
    if (editorForm.elements.access.value === 'link' && editingShare.password_required) payload.password_action = 'remove';
    if (editorForm.elements.access.value === 'password' && el('Password').value) {
      payload.password_action = 'set';
      payload.password = el('Password').value;
    }
    const expiry = el('Expiry').value;
    if (expiry !== 'keep') payload.expires_days = expiry === 'never' ? null : Number(expiry);
    el('Save').disabled = true;
    try {
      await editorRequest('/api/v1/drive/shares/' + editingShare.id, 'PATCH', payload);
      closeEditor();
      await fetchShares();
      showToast('تم حفظ إعدادات الرابط', 'success');
    } catch (error) { el('Message').textContent = error.message; }
    finally { el('Save').disabled = false; }
  });
  el('Copy').addEventListener('click', async () => {
    try { await navigator.clipboard.writeText(el('Url').value); showToast('تم نسخ الرابط', 'success'); }
    catch (_) { el('Url').select(); el('Message').textContent = 'حدد الرابط وانسخه يدويًا.'; }
  });
  el('Rotate').addEventListener('click', async () => {
    if (!editingShare || !confirm('سيعمل الرابط الجديد وسيتوقف الرابط القديم. هل تريد التجديد؟')) return;
    el('Rotate').disabled = true;
    try {
      const result = await editorRequest('/api/v1/drive/shares/' + editingShare.id + '/rotate', 'POST');
      editingShare.share_url = result.share_url;
      el('Url').value = new URL(result.share_url, location.origin).href;
      el('Open').href = el('Url').value;
      el('Message').textContent = 'تم تجديد الرابط. انسخ الرابط الجديد لمشاركته.';
      await fetchShares();
    } catch (error) { el('Message').textContent = error.message; }
    finally { el('Rotate').disabled = false; }
  });
  el('Revoke').addEventListener('click', () => {
    if (!editingShare) return;
    const id = editingShare.id;
    closeEditor();
    pendingId = id;
    deleteRecord = false;
    openRevokeModal();
  });

  /* ── Revoke Modal ────────────────────────────────────────────── */
