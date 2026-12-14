# WordPress membership synchronization

This plugin is the membership source for WordPress users. It sends a short-lived HS256 signed snapshot to `POST /api/v1/identity/external/sync`. The platform maps the WordPress numeric user ID as the external subject and stores the ordered event cursor and subscription projection in PostgreSQL. Browser supplied VIP claims are never used.

## Configuration

Configure these constants in WordPress `wp-config.php` and the matching backend environment, then restart the backend:

```php
define('ABV_MEMBERSHIP_SYNC_URL', 'https://video.example/api/v1/identity/external/sync');
define('ABV_MEMBERSHIP_SYNC_SECRET', 'replace-with-a-random-secret-at-least-32-characters');
define('ABV_MEMBERSHIP_SYNC_ISSUER', 'https://site.example');
define('ABV_MEMBERSHIP_SYNC_AUDIENCE', 'aboodvideo-membership-sync');
define('ABV_MEMBERSHIP_PLAN_MAP', ['vip' => 'VIP', 'premium' => 'VIP', 'free' => 'FREE']);
```

Backend values must match `EXTERNAL_IDENTITY_SECRET`, `EXTERNAL_IDENTITY_ISSUER`, and `EXTERNAL_IDENTITY_AUDIENCE`. Do not commit secrets. Only HTTPS endpoints are accepted except `localhost`/`127.0.0.1` during local development. Plan slugs not in the explicit map fail down to FREE. VIP requires a finite end date. The platform rejects signed events older than its stored sequence; duplicate delivery is idempotent. Retries always re-read the current WordPress membership state.

## Private platform media

The existing theme calls `DHM_Private_Media` for private sources. This adapter returns a short-lived signed URL only when the source has an explicit `platform_video_id` UUID (HLS) or both `platform_video_id` and `platform_relative_path` (a single rendition file). It discards the stored origin URL. The platform rechecks the WordPress identity link, current PostgreSQL subscription, private video visibility, quality, codec, and rendition flag on every request. A source without this mapping remains unavailable; do not put a platform secret or a private origin URL in browser metadata.

Set matching, separate media-signing settings in `wp-config.php` and the API environment:

```php
define('ABV_PRIVATE_MEDIA_BASE_URL', 'https://video.example');
define('ABV_PRIVATE_MEDIA_KEY_ID', 'wp-media-2026');
define('ABV_PRIVATE_MEDIA_HMAC_KEY', '64-to-128-hex-characters-from-a-random-key');
define('ABV_PRIVATE_MEDIA_ISSUER', 'https://site.example');
define('ABV_PRIVATE_MEDIA_COOKIE_DOMAIN', '.example'); // only when WP and video use sibling hosts
define('ABV_PRIVATE_MEDIA_COOKIE_SAMESITE', 'Lax');
```

Configure backend `WP_PRIVATE_MEDIA_KEY_ID`, `WP_PRIVATE_MEDIA_HMAC_KEY`, and `WP_PRIVATE_MEDIA_ALLOWED_ORIGIN` to match. The media HMAC key must be independent from the membership-sync secret. When WordPress and the media API use different sibling hostnames, set a cookie domain covering both. The adapter fails closed if the hosts cannot share the HttpOnly session cookie. Keep HTTPS for public hostnames; loopback HTTP is accepted only for local testing.

The legacy episode-source editor has no field for the platform UUID/path mapping. Existing private rows therefore cannot be converted automatically or assumed to map by URL. Populate a reviewed mapping through the existing source metadata/import integration before enabling those sources; no raw private URL is returned as a fallback.

WordPress membership remains independent from local platform subscriptions: an explicit local subscription takes precedence for that platform account. An external-only identity is created from the signed provider subject without email-based account linking. Expiration is also reconciled by the hourly WordPress cron scan; `wp dhm sync-memberships` sends snapshots for existing subscription owners.

## Local verification status

PHP syntax is checked with `php -l`. End-to-end synchronization and private playback must be tested using a disposable WordPress user, isolated API/database, and fresh test-only secrets at both ends. If configuration is absent, the plugin intentionally fails closed. Never treat a locally mocked request as proof of two-sided production configuration.
