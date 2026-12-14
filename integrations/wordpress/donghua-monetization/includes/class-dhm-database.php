<?php
defined('ABSPATH') || exit;

final class DHM_Database {
	private const VERSION = '1.1.0';
	private const OPTION = 'dhm_db_version';

	public static function maybe_upgrade(): void {
		if (get_option(self::OPTION) !== self::VERSION) {
			self::install();
		}
	}

	public static function install(): void {
		global $wpdb;
		require_once ABSPATH . 'wp-admin/includes/upgrade.php';
		$collate = $wpdb->get_charset_collate();
		$prefix  = $wpdb->prefix;

		$statements = [
			"CREATE TABLE {$prefix}dh_plans (
				id bigint(20) unsigned NOT NULL AUTO_INCREMENT,
				slug varchar(100) NOT NULL,
				name varchar(190) NOT NULL,
				description text NOT NULL,
				status varchar(20) NOT NULL DEFAULT 'inactive',
				billing_interval varchar(20) NOT NULL DEFAULT 'month',
				billing_interval_count smallint(5) unsigned NOT NULL DEFAULT 1,
				price_minor bigint(20) unsigned NOT NULL DEFAULT 0,
				currency char(3) NOT NULL DEFAULT 'USD',
				entitlements longtext NOT NULL,
				created_at datetime NOT NULL,
				updated_at datetime NOT NULL,
				PRIMARY KEY  (id),
				UNIQUE KEY slug (slug),
				KEY status (status)
			) {$collate};",
			"CREATE TABLE {$prefix}dh_subscriptions (
				id bigint(20) unsigned NOT NULL AUTO_INCREMENT,
				user_id bigint(20) unsigned NOT NULL,
				plan_id bigint(20) unsigned NOT NULL,
				gateway varchar(40) NOT NULL DEFAULT 'manual',
				source varchar(40) NOT NULL DEFAULT 'manual',
				gateway_subscription_id varchar(190) DEFAULT NULL,
				status varchar(20) NOT NULL DEFAULT 'pending',
				started_at datetime DEFAULT NULL,
				current_period_start datetime DEFAULT NULL,
				current_period_end datetime DEFAULT NULL,
				auto_renew tinyint(1) NOT NULL DEFAULT 0,
				cancel_at_period_end tinyint(1) NOT NULL DEFAULT 0,
				cancelled_at datetime DEFAULT NULL,
				expired_at datetime DEFAULT NULL,
				last_payment_status varchar(30) DEFAULT NULL,
				last_payment_at datetime DEFAULT NULL,
				created_at datetime NOT NULL,
				updated_at datetime NOT NULL,
				PRIMARY KEY  (id),
				KEY user_id (user_id),
				KEY plan_id (plan_id),
				KEY status (status),
				KEY current_period_end (current_period_end)
			) {$collate};",
			"CREATE TABLE {$prefix}dh_entitlements (
				id bigint(20) unsigned NOT NULL AUTO_INCREMENT,
				subscription_id bigint(20) unsigned NOT NULL,
				user_id bigint(20) unsigned NOT NULL,
				entitlement_key varchar(100) NOT NULL,
				value longtext NOT NULL,
				starts_at datetime DEFAULT NULL,
				ends_at datetime DEFAULT NULL,
				created_at datetime NOT NULL,
				PRIMARY KEY  (id),
				UNIQUE KEY subscription_entitlement (subscription_id,entitlement_key),
				KEY user_entitlement (user_id,entitlement_key),
				KEY ends_at (ends_at)
			) {$collate};",
			"CREATE TABLE {$prefix}dh_payments (
				id bigint(20) unsigned NOT NULL AUTO_INCREMENT,
				user_id bigint(20) unsigned NOT NULL,
				subscription_id bigint(20) unsigned NOT NULL,
				gateway varchar(40) NOT NULL,
				gateway_transaction_id varchar(190) NOT NULL,
				status varchar(32) NOT NULL,
				amount_minor bigint(20) unsigned NOT NULL,
				currency char(3) NOT NULL,
				paid_at datetime DEFAULT NULL,
				refunded_at datetime DEFAULT NULL,
				metadata_json longtext DEFAULT NULL,
				created_at datetime NOT NULL,
				updated_at datetime NOT NULL,
				PRIMARY KEY  (id),
				UNIQUE KEY gateway_transaction (gateway,gateway_transaction_id),
				KEY user_id (user_id),
				KEY subscription_id (subscription_id),
				KEY status (status),
				KEY paid_at (paid_at)
			) {$collate};",
			"CREATE TABLE {$prefix}dh_platform_sync_state (
				user_id bigint(20) unsigned NOT NULL,
				event_sequence bigint(20) unsigned NOT NULL DEFAULT 0,
				retry_attempt smallint(5) unsigned NOT NULL DEFAULT 0,
				updated_at datetime NOT NULL,
				PRIMARY KEY  (user_id)
			) {$collate};",
		];

		foreach ($statements as $statement) {
			dbDelta($statement);
		}

		update_option(self::OPTION, self::VERSION, false);
	}

	public static function user_has_entitlement(int $user_id, string $key): bool {
		if ($user_id < 1 || $key === '') {
			return false;
		}
		global $wpdb;
		$table = $wpdb->prefix . 'dh_entitlements';
		$now   = gmdate('Y-m-d H:i:s');
		$value = $wpdb->get_var($wpdb->prepare(
			"SELECT e.value FROM {$table} e
			 INNER JOIN {$wpdb->prefix}dh_subscriptions s ON s.id = e.subscription_id
			 WHERE e.user_id = %d AND e.entitlement_key = %s AND s.status = 'active'
			 AND (e.starts_at IS NULL OR e.starts_at <= %s)
			 AND (e.ends_at IS NULL OR e.ends_at > %s)
			 AND (s.current_period_end IS NULL OR s.current_period_end > %s)
			 LIMIT 1",
			$user_id,
			$key,
			$now,
			$now,
			$now
		));

		return $value !== null && $value !== '' && $value !== '0' && $value !== 'false';
	}

	public static function get_user_entitlements(int $user_id): array {
		if ($user_id < 1) {
			return [];
		}
		global $wpdb;
		$table = $wpdb->prefix . 'dh_entitlements';
		$now   = gmdate('Y-m-d H:i:s');
		$rows  = $wpdb->get_results($wpdb->prepare(
			"SELECT e.entitlement_key, e.value FROM {$table} e
			 INNER JOIN {$wpdb->prefix}dh_subscriptions s ON s.id = e.subscription_id
			 WHERE e.user_id = %d AND s.status = 'active'
			 AND (e.starts_at IS NULL OR e.starts_at <= %s)
			 AND (e.ends_at IS NULL OR e.ends_at > %s)
			 AND (s.current_period_end IS NULL OR s.current_period_end > %s)",
			$user_id,
			$now,
			$now,
			$now
		), ARRAY_A);

		$entitlements = [];
		foreach ((array) $rows as $row) {
			$entitlements[$row['entitlement_key']] = maybe_unserialize($row['value']);
		}
		return $entitlements;
	}
}
