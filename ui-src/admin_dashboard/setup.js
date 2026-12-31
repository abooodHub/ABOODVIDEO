'use strict';
  const transcodingEnabled = document.body.dataset.serverTranscoding !== 'false';
  const API_URL = '/api/v1/admin/dashboard';
  const LIVE_API_URL = '/api/v1/admin/dashboard/live';
  const REFRESH_MS = 15000;
  const LIVE_REFRESH_MS = 1500;
  const $ = (id) => document.getElementById(id);
  const esc = (value) => String(value ?? '').replace(/[&<>"']/g, ch => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[ch]));
  const icon = (name) => `<svg class="av-icon" aria-hidden="true"><use href="/static/icons.svg#${name}"></use></svg>`;
  const fmtNum = (value) => value == null || Number.isNaN(Number(value)) ? '—' : Number(value).toLocaleString('en-US');
  const fmtRate = (value) => {
    if (value == null || !Number.isFinite(Number(value)) || Number(value) < 0) return '—';
    const units = ['B/s','KB/s','MB/s','GB/s']; let amount = Number(value), index = 0;
    while (amount >= 1024 && index < units.length - 1) { amount /= 1024; index++; }
    return `${amount.toFixed(amount >= 100 || index === 0 ? 0 : 1)} ${units[index]}`;
  };
  const fmtBytes = (value) => {
    if (value == null || !Number.isFinite(Number(value)) || Number(value) < 0) return '—';
    const units = ['B','KB','MB','GB','TB']; let amount = Number(value), index = 0;
    while (amount >= 1024 && index < units.length - 1) { amount /= 1024; index++; }
    return `${amount.toFixed(amount >= 100 || index === 0 ? 0 : 1)} ${units[index]}`;
  };
  const fmtDuration = (seconds) => {
    if (!seconds || !Number.isFinite(Number(seconds)) || seconds <= 0) return '';
    const total = Math.round(Number(seconds)), hours = Math.floor(total / 3600), minutes = Math.floor((total % 3600) / 60), remainder = total % 60;
    return hours ? `${hours}:${String(minutes).padStart(2,'0')}:${String(remainder).padStart(2,'0')}` : `${minutes}:${String(remainder).padStart(2,'0')}`;
  };
  const shortDate = (value) => {
    const date = new Date(value || '');
    return Number.isNaN(date.getTime()) ? '—' : date.toLocaleDateString(document.documentElement.lang || 'ar', {day:'numeric',month:'short'});
  };
  const relTime = (value) => {
    const date = new Date(value || '');
    if (Number.isNaN(date.getTime())) return '—';
    const minutes = Math.max(0, Math.floor((Date.now() - date.getTime()) / 60000));
    if (minutes < 1) return window.AVi18n.t('الآن');
    if (minutes < 60) return window.AVi18n.tpl`منذ ${minutes} د`;
    const hours = Math.floor(minutes / 60);
    if (hours < 24) return window.AVi18n.tpl`منذ ${hours} س`;
    return shortDate(value);
  };
  const setText = (id, value) => { if ($(id)) $(id).textContent = value; };
  const statusLabel = (status) => ({READY:window.AVi18n.t('جاهز'),PROCESSING:window.AVi18n.t('قيد المعالجة'),PROBING:window.AVi18n.t('فحص الملف'),VERIFYING:window.AVi18n.t('التحقق'),QUEUED:window.AVi18n.t('في الانتظار'),UPLOADING:window.AVi18n.t('جارٍ الرفع'),UPLOADED:window.AVi18n.t('في الانتظار'),FAILED:window.AVi18n.t('فشل'),CANCELLED:window.AVi18n.t('ملغي')}[status] || status || '—');
