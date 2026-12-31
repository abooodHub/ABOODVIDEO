function renderTable(shares) {
    // Remove all rows except the empty-state row
    Array.from(tableBody.querySelectorAll('tr:not(#sharesEmptyRow)')).forEach(r => r.remove());

    if (!shares || shares.length === 0) {
      emptyRow.hidden = false;
      emptyRow.querySelector('.empty-state-text').textContent = window.AVi18n.t('لا توجد مشاركات في هذه الفئة');
      return;
    }

    emptyRow.hidden = true;

    shares.forEach(share => {
      const status   = resolveStatus(share);
      const name     = share.target_name || share.name || share.title || share.file_name || window.AVi18n.t('غير محدد');
      const type     = share.target_type || share.type || share.content_type || '';
      const url      = share.share_url || share.url || share.link || '';
      const created  = formatDate(share.created_at);
      const expires  = formatDate(share.expires_at);

      const tr = document.createElement('tr');
      tr.dataset.status = status;
      tr.dataset.id     = share.token || share.id || '';

      tr.innerHTML = window.AVi18n.tpl`
        <td>
          <div class="share-content-cell">
            <span class="share-content-name" title="${escHtml(name)}">${escHtml(name)}</span>
            <span class="share-type-badge ${typeBadgeClass(type)}">${escHtml(typeLabel(type))}</span>
          </div>
        </td>
        <td><span class="status-badge ${status}">${escHtml(STATUS_LABELS[status] || status)}</span></td>
        <td>${share.password_required ? 'كلمة مرور' : 'بالرابط'}</td>
        <td>${escHtml(created)}</td>
        <td>${escHtml(expires)}</td>
        <td>${share.allow_download ? 'مسموح' : 'للمشاهدة فقط'}</td>
        <td>
          <div class="shares-actions">
            <button class="btn btn-secondary edit-share-btn" type="button"
              data-id="${escAttr(String(share.id))}">إدارة الرابط</button>
            <button
              class="icon-btn copy-btn"
              title="نسخ الرابط"
              aria-label="نسخ الرابط"
              data-url="${escAttr(url)}"
              ${!url ? 'disabled' : ''}
            ><svg class="av-icon" aria-hidden="true"><use href="/static/icons.svg#shares"></use></svg></button>
            <button
              class="icon-btn danger revoke-btn"
              title="${status === 'revoked' ? 'حذف سجل الرابط' : 'إلغاء الرابط'}"
              aria-label="${status === 'revoked' ? 'حذف سجل الرابط' : 'إلغاء الرابط'}"
              data-delete-record="${status === 'revoked'}"
              data-id="${escAttr(String(status === 'revoked' ? share.id : (share.token || share.id || '')))}"
              
            ><svg class="av-icon" aria-hidden="true"><use href="/static/icons.svg#trash"></use></svg></button>
          </div>
        </td>
      `;

      const headings = document.querySelectorAll('#sharesTable thead th');
      tr.querySelectorAll('td').forEach((cell, index) => {
        cell.dataset.label = headings[index]?.textContent.trim() || '';
      });
      tableBody.appendChild(tr);
    });

    // Bind row-level events
    bindRowEvents();
  }

  /** Simple HTML escaping */
  function escHtml(str) {
    return String(str)
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;')
      .replace(/`/g, '&#96;')
      .replace(/\$/g, '&#36;');
  }
  function escAttr(str) { return escHtml(str); }

  function csrfToken() {
    const prefix = (document.body.dataset.csrfCookieName || 'aboodvideo_csrf') + '=';
    const cookie = document.cookie.split(';').map(part => part.trim()).find(part => part.startsWith(prefix));
    if (!cookie) return '';
    try { return decodeURIComponent(cookie.slice(prefix.length)); }
    catch (_) { return cookie.slice(prefix.length); }
  }

  /* ── Stat Counts ─────────────────────────────────────────────── */
