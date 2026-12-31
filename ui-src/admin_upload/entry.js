window.AVi18n ||= {t: value => value, tpl: (parts, ...values) => parts.reduce((out, part, i) => out + part + (i < values.length ? values[i] : ''), '')};
/**
 * ABOODVIDEO Admin — Professional Multi-Video Uploader
 * Concurrency control (default 2), Resumable chunking, Folder destination,
 * Contextual cancellation, and Real-time telemetry.
 */

window.initializeAdminUpload = function initializeAdminUpload() {
    /* @include setup */
/* @include metadata */
/* @include encoder */
/* @include destination */
/* @include files */
/* @include queue */
/* @include actions */
/* @include batch */
/* @include transfer */
/* @include progress */

};

if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', () => window.initializeAdminUpload(), { once: true });
} else if (document.getElementById('dropzone')) {
    window.initializeAdminUpload();
}
