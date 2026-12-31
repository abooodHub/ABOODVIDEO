function normalizeItem(raw) {
        if (!raw) return null;
        let type = raw.type || 'video';
        let type_label = window.AVi18n.t(raw.type_label) || '';

        // Canonical type normalization: 'folder', 'series', 'season', 'video'
        const lowerType = String(type).toLowerCase().trim();
        if (lowerType === 'folder' || lowerType === 'مجلد') {
            type = 'folder';
            type_label = type_label || window.AVi18n.t('مجلد');
        } else if (lowerType === 'series' || lowerType === 'مسلسل') {
            type = 'series';
            type_label = type_label || window.AVi18n.t('مسلسل');
        } else if (lowerType === 'season' || lowerType === 'موسم') {
            type = 'season';
            type_label = type_label || window.AVi18n.t('موسم');
        } else {
            type_label = type_label || (type === 'حلقة' || raw.episode_number != null ? window.AVi18n.t('حلقة') : window.AVi18n.t('فيديو'));
            type = 'video';
        }

        const name = raw.name || raw.title || window.AVi18n.t('عنصر');
        const filename = raw.filename || raw.source_filename || name;
        const has_subtitles = Boolean(raw.has_subtitles || (raw.subtitles && raw.subtitles !== 'لا يوجد' && raw.subtitles !== '—' && raw.subtitles !== 'بدون'));

        return {
            ...raw,
            id: String(raw.id),
            name,
            title: name,
            type,
            type_label,
            filename,
            has_subtitles,
            status: (raw.status || 'READY').toUpperCase(),
            quality: raw.quality || '',
            duration_formatted: raw.duration_formatted || '',
            size_formatted: raw.size_formatted || '',
        };
    }
export { normalizeItem };
