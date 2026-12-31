window.AVi18n ||= {t: value => value, tpl: (parts, ...values) => parts.reduce((out, part, i) => out + part + (i < values.length ? values[i] : ''), '')};
/* ============================================================
   ABOODVIDEO Admin UI V3 — Processing Queue Logic (Phase F)
   Tab filtering, operational live rows, sanitized error display,
   context-sensitive action menus, and structured diagnostics modal.
   ============================================================ */

(function () {
    /* @include setup */
/* @include workers */
/* @include pagination */
/* @include devices */
/* @include studio */
/* @include filters */
/* @include rows */
/* @include menus */
/* @include actions */
/* @include diagnostics */


})();
