<?php
defined('ABSPATH') || exit;

/** Signed, ordered projection of WordPress membership state into ABOODVIDEO. */
final class DHM_Platform_Sync {
	private const CRON_HOOK = 'dhm_platform_membership_sync';
	private const RETRY_HOOK = 'dhm_platform_membership_retry';

	public static function init(): void {
		add_action('init', [self::class, 'schedule_expiry_scan']);
		add_action(self::CRON_HOOK, [self::class, 'sync_expired_members']);
		add_action(self::RETRY_HOOK, [self::class, 'retry_user'], 10, 2);
		if (defined('WP_CLI') && WP_CLI) {
			\WP_CLI::add_command('dhm sync-memberships', [self::class, 'cli_sync_memberships']);
		}
	}

	public static function changed_user(int $user_id): void {
		if ($user_id > 0) {
			self::deliver_user($user_id, 0);
		}
	}

	public static function changed_plan(int $plan_id): void {
		global $wpdb;
		if ($plan_id < 1) {
			return;
		}
		$table = $wpdb->prefix . 'dh_subscriptions';
		$users = $wpdb->get_col($wpdb->prepare("SELECT DISTINCT user_id FROM {$table} WHERE plan_id = %d", $plan_id));
		foreach ((array) $users as $user_id) {
			self::changed_user((int) $user_id);
		}
	}

	public static function schedule_expiry_scan(): void {
		if (!wp_next_scheduled(self::CRON_HOOK)) {
			wp_schedule_event(time() + 300, 'hourly', self::CRON_HOOK);
		}
	}

	public static function sync_expired_members(): void {
		global $wpdb;
		$table = $wpdb->prefix . 'dh_subscriptions';
		$users = $wpdb->get_col("SELECT DISTINCT user_id FROM {$table} WHERE status = 'active' AND current_period_end IS NOT NULL AND current_period_end <= UTC_TIMESTAMP() LIMIT 500");
		foreach ((array) $users as $user_id) {
			self::deliver_user((int) $user_id, 0);
		}
	}

	public static function retry_user(int $user_id, int $attempt): void {
		self::deliver_user($user_id, max(0, $attempt));
	}

	private static function deliver_user(int $user_id, int $attempt): bool {
		if (!defined('ABV_MEMBERSHIP_SYNC_URL') || !defined('ABV_MEMBERSHIP_SYNC_SECRET')
			|| !defined('ABV_MEMBERSHIP_SYNC_ISSUER') || !defined('ABV_MEMBERSHIP_SYNC_AUDIENCE')
			|| strlen((string) ABV_MEMBERSHIP_SYNC_SECRET) < 32) {
			return false;
		}
		$endpoint = (string) ABV_MEMBERSHIP_SYNC_URL;
		$parts = wp_parse_url($endpoint);
		$local_host = in_array(strtolower((string) ($parts['host'] ?? '')), ['localhost', '127.0.0.1'], true);
		if (!$parts || empty($parts['host']) || (!($parts['scheme'] === 'https' || ($local_host && $parts['scheme'] === 'http')))) {
			return false;
		}
		$user = get_user_by('id', $user_id);
		if (!$user) {
			return false;
		}
		$membership = self::membership_snapshot($user_id);
		$sequence = self::next_sequence($user_id);
		if ($sequence < 1) {
			self::schedule_retry($user_id, $attempt);
			return false;
		}
		$now = time();
		$claims = [
			'iss' => (string) ABV_MEMBERSHIP_SYNC_ISSUER,
			'aud' => (string) ABV_MEMBERSHIP_SYNC_AUDIENCE,
			'sub' => (string) $user_id,
			'iat' => $now,
			'exp' => $now + 180,
			'jti' => bin2hex(random_bytes(16)),
			'seq' => $sequence,
			'plan' => $membership['plan'],
			'membership_exp' => $membership['expires_at'],
			'name' => (string) $user->display_name,
		];
		$header = self::b64url(wp_json_encode(['alg' => 'HS256', 'typ' => 'JWT']));
		$payload = self::b64url(wp_json_encode($claims));
		$input = $header . '.' . $payload;
		$signature = self::b64url(hash_hmac('sha256', $input, (string) ABV_MEMBERSHIP_SYNC_SECRET, true));
		$response = wp_remote_post($endpoint, [
			'timeout' => 4,
			'redirection' => 0,
			'headers' => ['Content-Type' => 'application/json', 'Cache-Control' => 'no-store'],
			'body' => wp_json_encode(['assertion' => $input . '.' . $signature]),
			'data_format' => 'body',
		]);
		if (!is_wp_error($response) && (int) wp_remote_retrieve_response_code($response) >= 200
			&& (int) wp_remote_retrieve_response_code($response) < 300) {
			self::set_attempt($user_id, 0);
			return true;
		}
		self::schedule_retry($user_id, $attempt);
		return false;
	}

	private static function membership_snapshot(int $user_id): array {
		global $wpdb;
		$subs = $wpdb->prefix . 'dh_subscriptions';
		$plans = $wpdb->prefix . 'dh_plans';
		$row = $wpdb->get_row($wpdb->prepare(
			"SELECT s.status, s.current_period_end, p.slug, p.status AS plan_status FROM {$subs} s LEFT JOIN {$plans} p ON p.id = s.plan_id WHERE s.user_id = %d ORDER BY s.updated_at DESC, s.id DESC LIMIT 1",
			$user_id
		));
		if (!$row || $row->status !== 'active' || $row->plan_status !== 'active'
			|| ($row->current_period_end && strtotime($row->current_period_end . ' UTC') <= time())) {
			return ['plan' => 'FREE', 'expires_at' => null];
		}
		$map = defined('ABV_MEMBERSHIP_PLAN_MAP') && is_array(ABV_MEMBERSHIP_PLAN_MAP)
			? ABV_MEMBERSHIP_PLAN_MAP : ['vip' => 'VIP', 'premium' => 'VIP', 'free' => 'FREE'];
		$plan = isset($map[$row->slug]) && in_array($map[$row->slug], ['FREE', 'VIP'], true)
			? $map[$row->slug] : 'FREE';
		$expiry = $row->current_period_end ? strtotime($row->current_period_end . ' UTC') : null;
		if ($plan === 'VIP' && $expiry === null) {
			// A VIP state without a bounded period is rejected instead of becoming permanent.
			$plan = 'FREE';
		}
		return ['plan' => $plan, 'expires_at' => $plan === 'VIP' ? $expiry : null];
	}

	private static function next_sequence(int $user_id): int {
		global $wpdb;
		$table = $wpdb->prefix . 'dh_platform_sync_state';
		$now = gmdate('Y-m-d H:i:s');
		$sql = $wpdb->prepare(
			"INSERT INTO {$table} (user_id, event_sequence, retry_attempt, updated_at) VALUES (%d, 1, 0, %s) ON DUPLICATE KEY UPDATE event_sequence = event_sequence + 1, updated_at = VALUES(updated_at)",
			$user_id, $now
		);
		if ($wpdb->query($sql) === false) {
			return 0;
		}
		return (int) $wpdb->get_var($wpdb->prepare("SELECT event_sequence FROM {$table} WHERE user_id = %d", $user_id));
	}

	private static function set_attempt(int $user_id, int $attempt): void {
		global $wpdb;
		$table = $wpdb->prefix . 'dh_platform_sync_state';
		$wpdb->update($table, ['retry_attempt' => $attempt], ['user_id' => $user_id]);
	}

	private static function schedule_retry(int $user_id, int $attempt): void {
		if ($attempt >= 5) {
			return;
		}
		$next = $attempt + 1;
		self::set_attempt($user_id, $next);
		if (!wp_next_scheduled(self::RETRY_HOOK, [$user_id, $next])) {
			wp_schedule_single_event(time() + min(900, 30 * (2 ** $attempt)), self::RETRY_HOOK, [$user_id, $next]);
		}
	}

	private static function b64url(string $value): string {
		return rtrim(strtr(base64_encode($value), '+/', '-_'), '=');
	}

	public static function cli_sync_memberships(): void {
		global $wpdb;
		$users = $wpdb->get_col("SELECT DISTINCT user_id FROM {$wpdb->prefix}dh_subscriptions ORDER BY user_id");
		foreach ((array) $users as $user_id) {
			self::deliver_user((int) $user_id, 0);
		}
		\WP_CLI::success('Membership synchronization requests have been queued/sent.');
	}
}
