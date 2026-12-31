window.AVi18n ||= {t: value => value, tpl: (parts, ...values) => parts.reduce((out, part, i) => out + part + (i < values.length ? values[i] : ''), '')};
/**
 * ABOODVIDEO — Video Drive & Media File Manager Client Controller (V5)
 * Modern, high performance, full Drag & Drop, Context Menus, Breadcrumb sibling navigation,
 * Authoritative Content Filtering, and Soft-Delete / Trash management.
 * Strict CSP compliant: Zero inline styles.
 */

(function () {
    /* @include setup */
/* @include library */
/* @include explorer */
/* @include selection */
/* @include menus */
/* @include clipboard */
/* @include trash */
/* @include moves */
/* @include details */
/* @include folders */
/* @include sharing */
/* @include filters */
/* @include events */
/* @include start */

})();
