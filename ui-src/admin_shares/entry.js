window.AVi18n ||= {t: value => value, tpl: (parts, ...values) => parts.reduce((out, part, i) => out + part + (i < values.length ? values[i] : ''), '')};
/**
 * admin_shares.js – ABOODVIDEO Admin V2
 * Manages the shares listing page: fetch, render, filter, copy & revoke.
 */

(function () {
  /* @include setup */
/* @include format */
/* @include table */
/* @include stats */
/* @include events */
/* @include editor */
/* @include revoke */
/* @include listing */


})();

