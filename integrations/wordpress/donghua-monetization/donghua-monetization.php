<?php
/**
 * Plugin Name: عضويات الدونغهوا
 * Description: إدارة الخطط والاشتراكات وصلاحيات الوصول والدفعات لمنصة الدونغهوا.
 * Version: 1.1.0
 * Requires at least: 6.0
 * Requires PHP: 8.0
 * Text Domain: donghua-monetization
 */

defined('ABSPATH') || exit;

define('DHM_VERSION', '1.1.0');
define('DHM_FILE', __FILE__);
define('DHM_PATH', plugin_dir_path(__FILE__));
define('DHM_URL', plugin_dir_url(__FILE__));

require_once DHM_PATH . 'includes/class-dhm-database.php';
require_once DHM_PATH . 'includes/class-dhm-platform-sync.php';
require_once DHM_PATH . 'includes/class-dhm-private-media.php';
require_once DHM_PATH . 'includes/class-dhm-admin.php';

register_activation_hook(DHM_FILE, ['DHM_Database', 'install']);
add_action('plugins_loaded', ['DHM_Database', 'maybe_upgrade']);
add_action('plugins_loaded', ['DHM_Admin', 'init']);
add_action('plugins_loaded', ['DHM_Platform_Sync', 'init']);
add_action('wp', ['DHM_Private_Media', 'prepare_viewer_cookie']);

/** Compatibility adapter used by the existing theme; membership stays in DHM_Database. */
final class DHM_Entitlements {
	public static function user_has(int $user_id, string $entitlement): bool {
		return DHM_Database::user_has_entitlement($user_id, $entitlement);
	}
}

/** Check whether a user currently has a named membership entitlement. */
function dh_user_has_entitlement(int $user_id, string $entitlement): bool {
	return DHM_Database::user_has_entitlement($user_id, $entitlement);
}

/** Return all active membership entitlements for a user. */
function dh_get_user_entitlements(int $user_id): array {
	return DHM_Database::get_user_entitlements($user_id);
}
