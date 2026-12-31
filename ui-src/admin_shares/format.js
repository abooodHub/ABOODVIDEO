function showToast(message, type = 'info') {
    if (typeof window.showToast === 'function') {
      window.showToast(message, type);
      return;
    }
    // Minimal fallback toast
    const toast = document.createElement('div');
    toast.textContent = message;
    Object.assign(toast.style, {
      position: 'fixed',
      bottom: '24px',
      right: '24px',
      background: type === 'success' ? '#22c55e'
                : type === 'error'   ? '#ef4444'
                :                      '#7c6af7',
      color: '#fff',
      padding: '10px 18px',
      borderRadius: '8px',
      fontSize: '14px',
      zIndex: '99999',
      boxShadow: '0 4px 16px rgba(0,0,0,.4)',
      fontFamily: 'inherit',
      direction: document.documentElement.dir || 'rtl',
    });
    document.body.appendChild(toast);
    setTimeout(() => toast.remove(), 3000);
  }

  /** Format an ISO date string to a readable Arabic locale date. */
  function formatDate(isoStr) {
    if (!isoStr) return '—';
    try {
      return new Date(isoStr).toLocaleDateString((document.documentElement.lang === 'en' ? 'en-US' : 'ar-SA'), {
        year: 'numeric', month: 'short', day: 'numeric',
      });
    } catch {
      return isoStr;
    }
  }

  /** Determine share status: active | expired | revoked */
  function resolveStatus(share) {
    if (share.is_revoked || share.status === 'revoked') return 'revoked';
    if (share.expires_at && new Date(share.expires_at) < new Date()) return 'expired';
    if (share.status === 'expired') return 'expired';
    return 'active';
  }

  /** Arabic label for a status key */
  const STATUS_LABELS = { active: window.AVi18n.t('نشط'), expired: window.AVi18n.t('منتهي'), revoked: window.AVi18n.t('ملغى') };

  /** CSS class for type badge */
  function typeBadgeClass(type) {
    const t = (type || '').toLowerCase();
    if (t.includes('series')) return 'type-series';
    if (t.includes('season')) return 'type-season';
    if (t.includes('video'))  return 'type-video';
    if (t.includes('folder')) return 'type-folder';
    if (t.includes('file'))   return 'type-file';
    return 'type-default';
  }

  /** Arabic label for content type */
  function typeLabel(type) {
    const t = (type || '').toLowerCase();
    if (t.includes('series')) return window.AVi18n.t('مسلسل');
    if (t.includes('season')) return window.AVi18n.t('موسم');
    if (t.includes('video'))  return window.AVi18n.t('فيديو');
    if (t.includes('folder')) return window.AVi18n.t('مجلد');
    if (t.includes('file'))   return window.AVi18n.t('ملف');
    return type || '—';
  }

  /* ── Render ─────────────────────────────────────────────────── */
