const {getForwardBuffer, qualityTier} = window.ABVplayer;
window.AVi18n ||= {t: value => value, tpl: (parts, ...values) => parts.reduce((out, part, i) => out + part + (i < values.length ? values[i] : ''), '')};
(function() {
    /* @include setup */
/* @include playback */
/* @include menus */
/* @include quality */
/* @include speed */
/* @include fonts */
/* @include ass */
/* @include captions */
/* @include telemetry */
/* @include diagnostics */

})();
