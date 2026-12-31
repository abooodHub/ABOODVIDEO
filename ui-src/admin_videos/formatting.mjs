function formatBytes(bytes) {
    if (!bytes || bytes === 0) return '0 B';
    const k = 1024;
    const sizes = ['B', 'KB', 'MB', 'GB', 'TB'];
    const i = Math.floor(Math.log(bytes) / Math.log(k));
    return (bytes / Math.pow(k, i)).toFixed(i >= 3 ? 1 : 2) + ' ' + sizes[i];
}

function formatDate(iso) {
    if (!iso) return '—';
    try {
        const d = new Date(iso);
        return d.toLocaleDateString((document.documentElement.lang === 'en' ? 'en-US' : 'ar'), { year: 'numeric', month: 'short', day: 'numeric' });
    } catch (_) { return iso.slice(0, 10); }
}
export { formatBytes, formatDate };
