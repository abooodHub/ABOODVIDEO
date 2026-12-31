window.AVi18n ||= {t: value => value, tpl: (parts, ...values) => parts.reduce((out, part, i) => out + part + (i < values.length ? values[i] : ''), '')};
/* ABOODVIDEO Admin Video Library (Phase 4). */
function getCsrfToken() {
    const cookie = document.cookie.split(';').map(value => value.trim())
        .find(value => value.startsWith((document.body.dataset.csrfCookieName || 'aboodvideo_csrf') + '='));
    if (!cookie) return '';
    try { return decodeURIComponent(cookie.slice(((document.body.dataset.csrfCookieName || 'aboodvideo_csrf') + '=').length)); }
    catch (_) { return ''; }
}

async function driveMutation(url, items) {
    const csrfToken = getCsrfToken();
    if (!csrfToken) throw new Error(window.AVi18n.t('انتهت جلسة الإدارة أو رمز الحماية؛ حدّث الصفحة وسجّل الدخول مجدداً.'));
    const response = await fetch(url, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', 'X-CSRF-Token': csrfToken },
        credentials: 'include',
        cache: 'no-store',
        body: JSON.stringify({ items }),
    });
    const result = await response.json().catch(() => ({}));
    if (!response.ok) {
        const detail = typeof window.AVi18n.t(result.detail) === 'string' ? window.AVi18n.t(result.detail) : `HTTP ${response.status}`;
        throw new Error(detail);
    }
    if (result.success !== true || !Number.isInteger(result.count) || result.count < 1) {
        throw new Error(window.AVi18n.t('لم يؤكد الخادم تنفيذ الإجراء. لم يتم تحديث العرض.'));
    }
    return result;
}

let currentVideos = [];
let editingVideo = null;
let currentSubVideoId = null;
let pendingDeleteVideo = null;
let libraryPage = 1;
let libraryTotal = 0;
const PAGE_SIZE = 50;
let libraryView = localStorage.getItem('aboodvideo-library-view') === 'cards' ? 'cards' : 'table';
const selectedVideoIds = new Set();
let openMenuFor = null;

const statusLabels = { READY: window.AVi18n.t('جاهز'), PROCESSING: window.AVi18n.t('قيد المعالجة'), FAILED: window.AVi18n.t('فشل'), CANCELLED: window.AVi18n.t('ملغى'), UPLOADING: window.AVi18n.t('جارٍ الرفع'), UPLOADED: window.AVi18n.t('تم الرفع'), QUEUED: window.AVi18n.t('بالانتظار'), PROBING: window.AVi18n.t('فحص المصدر'), VERIFYING: window.AVi18n.t('تحقق') };
const visibilityLabels = {
    PRIVATE: [window.AVi18n.t('خاص'), 'badge-private'],
    UNLISTED: [window.AVi18n.t('غير مدرج'), 'badge-unlisted'],
    PUBLIC: [window.AVi18n.t('عام'), 'badge-public'],
    PASSWORD_PROTECTED: [window.AVi18n.t('محمي بكلمة سر'), 'badge-password'],
};

function showLibraryMessage(message, isError = false) {
    const box = document.getElementById('library-feedback');
    if (!box) return;
    box.textContent = message;
    box.classList.remove('hidden');
    box.classList.toggle('is-error', isError);
    window.clearTimeout(showLibraryMessage._t);
    showLibraryMessage._t = window.setTimeout(() => box.classList.add('hidden'), 6000);
}

function showSubtitleMessage(message, isError = false) {
    const box = document.getElementById('subs-feedback');
    if (!box) return;
    box.textContent = message;
    box.classList.remove('hidden');
    box.classList.toggle('is-error', isError);
}

/* @include formatting.mjs */
function createElement(tagName, text = '', classNames = []) {
    const element = document.createElement(tagName);
    if (text !== '') element.textContent = String(text);
    element.classList.add(...classNames);
    return element;
}

function createActionButton(label, action, id, classNames = ['btn', 'btn-sm']) {
    const button = createElement('button', label, classNames);
    button.type = 'button';
    button.dataset.action = action;
    button.dataset.id = String(id);
    return button;
}

function showTextContainer(container, message, tagName = 'div') {
    container.replaceChildren(createElement(tagName, message));
}

function topQuality(video) {
    if (!video.available_renditions || !video.available_renditions.length) return null;
    return video.available_renditions[video.available_renditions.length - 1].quality;
}

/* ---------------- URL params init ---------------- */

function initFromUrl() {
    const params = new URLSearchParams(window.location.search);
    const map = { q: 'search-input', visibility: 'visibility-filter', category: 'category-filter', series_name: 'series-filter' };
    for (const [key, id] of Object.entries(map)) {
        const el = document.getElementById(id);
        if (el && params.get(key)) el.value = params.get(key);
    }
    if (params.get('uncategorized') === '1') {
        const el = document.getElementById('category-filter');
        if (el) el.placeholder = window.AVi18n.t('غير مصنف (فعّال)');
        initFromUrl.uncategorized = true;
    }
    if (params.get('panel') === 'folders') document.body.classList.add('folders-open');
    const foldersBtn = document.getElementById('btn-toggle-folders');
    if (foldersBtn) foldersBtn.setAttribute('aria-expanded', document.body.classList.contains('folders-open') ? 'true' : 'false');
}

/* ---------------- Data loading ---------------- */
