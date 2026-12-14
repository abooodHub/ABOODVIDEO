<?php
defined('ABSPATH') || exit;

/** Signed package URLs for media stored by ABOODVIDEO; all rendition checks remain server-side. */
final class DHM_Private_Media {
	private const COOKIE = 'abv_media_session';
	private const DOMAIN = 'okdonghua/private-media/v1.';
	private const SAFE_SEGMENT = '/^[A-Za-z0-9_.-]+$/';

	public static function ready(): bool {
		$base = self::base_url();
		$key = self::key();
		$issuer = defined('ABV_PRIVATE_MEDIA_ISSUER') ? (string) ABV_PRIVATE_MEDIA_ISSUER : '';
		return $base !== '' && $key !== null && $issuer !== '' && strlen($issuer) <= 256
			&& defined('ABV_PRIVATE_MEDIA_KEY_ID')
			&& preg_match('/^[a-z0-9_-]{1,32}$/', (string) ABV_PRIVATE_MEDIA_KEY_ID) === 1
			&& self::same_site_media_host();
	}

	/** Set the scoped HttpOnly proof before episode markup starts streaming. */
	public static function prepare_viewer_cookie(): void {
		if (!self::ready() || !is_user_logged_in() || !self::same_site_media_host()) return;
		self::viewer_cookie(get_current_user_id());
	}

	/** Return a current signed platform URL or fail closed; never return a private origin URL. */
	public static function playable(int $episode_id, array $source, int $viewer_user_id): ?array {
		if (!self::ready() || $episode_id < 1 || $viewer_user_id < 1
			|| $viewer_user_id !== get_current_user_id()
			|| !DHM_Entitlements::user_has($viewer_user_id, 'premium_max_access')
			|| !DHM_Entitlements::user_has($viewer_user_id, 'premium_server_access')) return null;

		$video_id = strtolower(trim((string) ($source['platform_video_id'] ?? '')));
		if (!preg_match('/^[0-9a-f]{8}-[0-9a-f]{4}-[1-8][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/', $video_id)) return null;
		$type = strtolower(trim((string) ($source['type'] ?? '')));
		if (in_array($type, ['hls', 'm3u8'], true)) {
			$relative = 'master.m3u8';
			$scope = 'package';
		} else {
			$relative = self::safe_relative_path((string) ($source['platform_relative_path'] ?? ''));
			if ($relative === '') return null;
			$scope = 'file';
		}

		$cookie = self::viewer_cookie($viewer_user_id);
		if ($cookie === '') return null;
		$key = self::key();
		if ($key === null) return null;
		$session_id = bin2hex(random_bytes(16));
		$resource = 'e' . $episode_id . '/' . $session_id . '/' . $video_id . '/' . $relative;
		$now = time();
		$claims = [
			'v' => 2,
			'kid' => (string) ABV_PRIVATE_MEDIA_KEY_ID,
			'ep' => $episode_id,
			'sid' => $session_id,
			'res' => $resource,
			'scope' => $scope,
			'sub' => hash_hmac('sha256', 'session|' . $cookie, $key),
			'iss' => (string) ABV_PRIVATE_MEDIA_ISSUER,
			'ext' => (string) $viewer_user_id,
			'iat' => $now,
			'exp' => $now + 120,
		];
		$payload = self::b64url(wp_json_encode($claims, JSON_UNESCAPED_SLASHES | JSON_UNESCAPED_UNICODE));
		$signature = hash_hmac('sha256', self::DOMAIN . $payload, $key);
		$source['url'] = self::base_url() . '/private-media/' . $payload . '.' . $signature . '/' . $resource;
		$source['type'] = $scope === 'package' ? 'hls' : $type;
		unset($source['platform_video_id'], $source['platform_relative_path']);
		return $source;
	}

	private static function viewer_cookie(int $user_id): string {
		if ($user_id < 1 || $user_id !== get_current_user_id()) return '';
		$session = function_exists('wp_get_session_token') ? (string) wp_get_session_token() : '';
		$key = self::key();
		if ($session === '' || $key === null) return '';
		$value = hash_hmac('sha256', 'wordpress-session|' . (string) ABV_PRIVATE_MEDIA_ISSUER . '|' . $user_id . '|' . $session, $key);
		if (!headers_sent() && (!isset($_COOKIE[self::COOKIE]) || !hash_equals($value, (string) $_COOKIE[self::COOKIE]))) {
			$host = strtolower((string) wp_parse_url(self::base_url(), PHP_URL_HOST));
			$domain = defined('ABV_PRIVATE_MEDIA_COOKIE_DOMAIN') ? trim((string) ABV_PRIVATE_MEDIA_COOKIE_DOMAIN) : '';
			if ($domain !== '' && !self::host_matches_domain($host, $domain)) return '';
			$https = wp_parse_url(self::base_url(), PHP_URL_SCHEME) === 'https';
			$same_site = defined('ABV_PRIVATE_MEDIA_COOKIE_SAMESITE') ? (string) ABV_PRIVATE_MEDIA_COOKIE_SAMESITE : 'Lax';
			if (!in_array($same_site, ['Lax', 'Strict', 'None'], true) || ($same_site === 'None' && !$https)) return '';
			setcookie(self::COOKIE, $value, [
				'expires' => time() + 900,
				'path' => '/private-media/',
				'domain' => $domain,
				'secure' => $https,
				'httponly' => true,
				'samesite' => $same_site,
			]);
			$_COOKIE[self::COOKIE] = $value;
		}
		return hash_equals($value, (string) ($_COOKIE[self::COOKIE] ?? '')) ? $value : '';
	}

	private static function base_url(): string {
		$base = defined('ABV_PRIVATE_MEDIA_BASE_URL') ? rtrim(trim((string) ABV_PRIVATE_MEDIA_BASE_URL), '/') : '';
		$parts = wp_parse_url($base);
		if (!$parts || empty($parts['host']) || isset($parts['user']) || isset($parts['pass']) || isset($parts['query']) || isset($parts['fragment']) || !in_array($parts['path'] ?? '', ['', '/'], true)) return '';
		$host = strtolower((string) $parts['host']);
		$local = in_array($host, ['localhost', '127.0.0.1', '::1'], true);
		if (($parts['scheme'] ?? '') !== 'https' && !($local && ($parts['scheme'] ?? '') === 'http')) return '';
		return $base;
	}

	private static function key(): ?string {
		$hex = defined('ABV_PRIVATE_MEDIA_HMAC_KEY') ? (string) ABV_PRIVATE_MEDIA_HMAC_KEY : '';
		if (!preg_match('/^(?:[a-fA-F0-9]{64}|[a-fA-F0-9]{96}|[a-fA-F0-9]{128})$/', $hex)) return null;
		return hex2bin($hex) ?: null;
	}

	private static function safe_relative_path(string $path): string {
		$path = str_replace('\\', '/', trim($path));
		if ($path === '' || str_starts_with($path, '/') || preg_match('/^[A-Za-z]:/', $path)) return '';
		$parts = explode('/', $path);
		foreach ($parts as $part) if ($part === '' || $part === '.' || $part === '..' || preg_match(self::SAFE_SEGMENT, $part) !== 1) return '';
		return implode('/', $parts);
	}

	private static function same_site_media_host(): bool {
		$host = strtolower((string) wp_parse_url(self::base_url(), PHP_URL_HOST));
		$wp_host = strtolower((string) wp_parse_url(home_url(), PHP_URL_HOST));
		$domain = defined('ABV_PRIVATE_MEDIA_COOKIE_DOMAIN') ? trim((string) ABV_PRIVATE_MEDIA_COOKIE_DOMAIN) : '';
		if ($host === '' || $wp_host === '') return false;
		if ($host === $wp_host) return $domain === '' || self::host_matches_domain($host, $domain);
		return $domain !== '' && self::host_matches_domain($host, $domain)
			&& self::host_matches_domain($wp_host, $domain);
	}

	private static function host_matches_domain(string $host, string $domain): bool {
		$domain = strtolower(ltrim($domain, '.'));
		return $domain !== '' && ($host === $domain || str_ends_with($host, '.' . $domain));
	}

	private static function b64url(string $value): string {
		return rtrim(strtr(base64_encode($value), '+/', '-_'), '=');
	}
}
