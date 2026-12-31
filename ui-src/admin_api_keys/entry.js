window.AVi18n ||= {t: value => value, tpl: (parts, ...values) => parts.reduce((out, part, i) => out + part + (i < values.length ? values[i] : ''), '')};
/* ABOODVIDEO Admin UI V4 — API Keys Management Script */
document.addEventListener('DOMContentLoaded', () => {
    /* @include setup */
/* @include elements */
/* @include toolbar */
/* @include listing */
/* @include filters */
/* @include create */
/* @include actions */

});
