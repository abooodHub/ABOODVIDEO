const {size, analyticsFetch} = window.ABVadmin_analytics;
window.AVi18n ||= {t: value => value, tpl: (parts, ...values) => parts.reduce((out, part, i) => out + part + (i < values.length ? values[i] : ''), '')};
/**
 * Admin Analytics Dashboard Client Logic
 * Handles telemetry fetching, KPI updating, quality distribution, and one-click embed copying.
 */
document.addEventListener('DOMContentLoaded', () => {
    /* @include setup */
/* @include charts */
/* @include live */
/* @include insights */
/* @include series */
/* @include overview */
/* @include geography */
/* @include reports */

});
