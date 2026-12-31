window.AVi18n ||= {t: value => value, tpl: (parts, ...values) => parts.reduce((out, part, i) => out + part + (i < values.length ? values[i] : ''), '')};
document.addEventListener('DOMContentLoaded', () => {
    /* @include setup */
/* @include tabs */
/* @include form */
/* @include embed */
/* @include access */
/* @include transfer */
/* @include playback */
/* @include subscriptions */
/* @include subtitles */

});
