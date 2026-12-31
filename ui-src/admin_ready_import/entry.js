window.AVi18n ||= {t: value => value, tpl: (parts, ...values) => parts.reduce((out, part, i) => out + part + (i < values.length ? values[i] : ''), '')};
(() => {
  /* @include setup */
/* @include queue */
/* @include transfer */
/* @include batch */
/* @include zip */
/* @include package */

})();
