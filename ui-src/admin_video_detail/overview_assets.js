function asset(kind, name, bytes) {
            const row = el('div', '', ['asset-entry']);
            row.append(el('strong', kind), el('bdi', name || '—'), el('bdi', fmtBytes(bytes)));
            files.append(row);
        }
        asset(sourceLabel, video.source_filename, video.source_size_bytes);
        if (qualities.length) {
            const maxSize = Math.max(1, ...qualities.map(r => r.size_bytes || 0));
            for (const r of qualities) {
                const tr = document.createElement('tr');
                tr.append(
                    el('td', r.quality === '2160p' ? '4K' : r.quality),
                    el('td', r.width && r.height ? r.width + '×' + r.height : '—'),
                    el('td', r.codec || '—'),
                    el('td', r.bitrate ? `${Math.round(r.bitrate / 1000)} kbps` : '—'),
                    el('td', fmtBytes(r.size_bytes || null)),
                );
                const label = r.quality === '2160p' ? '4K' : r.quality;
                asset('HLS', label + ' · ' + (r.codec || '—'), r.size_bytes || null);
                const button = el('button', '', ['quality-choice']);
                button.type = 'button';
                button.setAttribute('aria-pressed', 'false');
                const bar = el('meter', '');
                bar.max = maxSize;
                bar.value = r.size_bytes || 0;
                bar.setAttribute('aria-hidden', 'true');
                button.append(el('strong', label), el('bdi', fmtBytes(r.size_bytes || null)), bar);
                button.addEventListener('click', () => {
                    const selected = button.getAttribute('aria-pressed') !== 'true';
                    for (const option of picker.children) option.setAttribute('aria-pressed', String(selected && option === button));
                    for (const row of rendTbody.rows) row.hidden = selected && row !== tr;
                });
                picker.append(button);
                Array.from(tr.cells).forEach((cell, index) => {
                    cell.dataset.label = rendTbody.closest('table').tHead.rows[0].cells[index].textContent;
                    cell.dir = 'ltr';
                });
                rendTbody.appendChild(tr);
            }
        } else {
            const tr = el('tr', '');
            const td = el('td', window.AVi18n.t('لم تُنشر جودات بعد — الفيديو بحاجة إلى معالجة.'), ['table-empty-cell']);
            td.colSpan = 5;
            tr.appendChild(td);
            rendTbody.appendChild(tr);
        }

        for (const font of video.fonts || []) {
            asset(window.AVi18n.t('خطوط الترجمة'), font.family + ' · ' + font.name, font.size);
        }

        // Sharing
        const sharing = document.getElementById('sharing-grid');
        sharing.replaceChildren();
        dtPair(sharing, window.AVi18n.t('سياسة الظهور'), visibilityLabels[video.visibility] || video.visibility);
        dtPair(sharing, window.AVi18n.t('الرابط السري'), video.share_id && !video.share_revoked ? window.AVi18n.t('فعّال') : (video.share_revoked ? window.AVi18n.t('ملغى') : window.AVi18n.t('غير مولّد')));
        dtPair(sharing, window.AVi18n.t('رمز مرور المشاهدين'), video.has_viewer_password ? window.AVi18n.t('مفعّل') : window.AVi18n.t('غير مفعّل'));
        const shareUrl = video.share_id ? `${window.location.origin}/watch/${video.share_id}` : '';
        const baseUrl = video.share_id ? `${window.location.origin}/embed/${video.share_id}` : '';
