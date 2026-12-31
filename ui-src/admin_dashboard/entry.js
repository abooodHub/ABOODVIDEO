window.AVi18n ||= {t: value => value, tpl: (parts, ...values) => parts.reduce((out, part, i) => out + part + (i < values.length ? values[i] : ''), '')};
/* Admin dashboard: compact, read-only view of the existing aggregate API. */
document.addEventListener('DOMContentLoaded', () => {
  /* @include setup */
/* @include charts */
/* @include summary */
/* @include activity */
/* @include tabs */
/* @include network */
/* @include resources */
/* @include refresh */

});

