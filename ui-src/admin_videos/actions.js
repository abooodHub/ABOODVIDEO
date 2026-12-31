function attachThumbs(root) {
    root.querySelectorAll('.video-thumb[data-poster]').forEach(slot => {
        const id = slot.getAttribute('data-poster');
        if (!id) {
            slot.innerHTML = '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><rect x="2" y="4" width="20" height="16" rx="2"/><path d="m10 9 5 3-5 3z"/></svg>';
            return;
        }
        const img = new Image();
        img.alt = '';
        img.onload = () => { slot.replaceChildren(img); };
        img.onerror = () => {
            slot.removeAttribute('data-poster');
            slot.innerHTML = '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><rect x="2" y="4" width="20" height="16" rx="2"/><path d="m10 9 5 3-5 3z"/></svg>';
        };
        img.src = `/api/v1/admin/videos/${id}/poster`;
    });
}

/* ---------------- Actions menu ---------------- */

function menuItemsFor(video) {
    const items = [];
    if (video.status === 'READY') {
        items.push({ label: window.AVi18n.t('معاينة خاصة'), href: `/admin/videos/${video.id}/watch`, external: true });
        if (video.share_id) {
            items.push({ label: window.AVi18n.t('كود التضمين للمواقع (Embed)'), action: 'open-embed' });
        }
    }
    items.push({ label: window.AVi18n.t('فتح صفحة التفاصيل'), href: `/admin/videos/detail?v=${encodeURIComponent(String(video.id))}` });
    items.push({ label: window.AVi18n.t('نسخ رابط المشاركة'), action: 'copy-video-link' });
    items.push({ label: window.AVi18n.t('إضافة ترجمة'), action: 'open-subtitles' });
    items.push({ label: window.AVi18n.t('المعالجة'), action: 'processing-video' });
    items.push({ label: window.AVi18n.t('تحويل HLS'), action: 'transcode' });
    items.push({ label: window.AVi18n.t('تعديل'), action: 'edit-video' });
    items.push({ label: video.status === 'UPLOADING' ? window.AVi18n.t('إلغاء الرفع وحذف') : window.AVi18n.t('حذف'), action: 'delete-video', danger: true });
    return items;
}

function openActionsMenu(video, anchorBtn) {
    const menu = document.getElementById('actions-menu');
    if (!menu) return;
    menu.replaceChildren();
    for (const item of menuItemsFor(video)) {
        let el;
        if (item.href) {
            el = createElement('a', item.label, ['menu-item']);
            el.href = item.href;
            if (item.external) { el.target = '_blank'; el.rel = 'noopener'; }
        } else {
            el = createElement('button', item.label, ['menu-item']);
            el.type = 'button';
            el.dataset.action = item.action;
            el.dataset.id = String(video.id);
            if (item.danger) el.classList.add('is-danger');
        }
        menu.appendChild(el);
    }
    const rect = anchorBtn.getBoundingClientRect();
    menu.classList.add('is-open');
    menu.setAttribute('aria-hidden', 'false');
    anchorBtn.setAttribute('aria-expanded', 'true');
    const menuHeight = menu.offsetHeight || 300;
    let top = rect.bottom + 4;
    if (top + menuHeight > window.innerHeight - 8) top = Math.max(8, rect.top - menuHeight - 4);
    menu.style.top = top + 'px';
    menu.style.left = Math.min(rect.left, window.innerWidth - 220) + 'px';
    openMenuFor = anchorBtn;
}

function closeActionsMenu() {
    const menu = document.getElementById('actions-menu');
    if (!menu) return;
    menu.classList.remove('is-open');
    menu.setAttribute('aria-hidden', 'true');
    if (openMenuFor) openMenuFor.setAttribute('aria-expanded', 'false');
    openMenuFor = null;
}

/* ---------------- Folders tree ---------------- */
