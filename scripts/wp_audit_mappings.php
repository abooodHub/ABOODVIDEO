<?php
/** Read-only inventory of platform mappings in the local Donghua WordPress library. */
$root = getenv('ABV_WP_ROOT') ?: 'C:/laragon/www';
$root = rtrim(str_replace('\\', '/', $root), '/');
require $root . '/wp-load.php';

$episode_ids = get_posts([
	'post_type' => 'episode',
	'post_status' => ['publish', 'private', 'draft', 'pending'],
	'numberposts' => -1,
	'fields' => 'ids',
]);
$source_count = 0;
$mapped_episode_ids = [];
$source_types = [];
$sources_with_id = 0;
$valid_video_ids = 0;
$sources_with_path = 0;
$private_sources = 0;

foreach ($episode_ids as $episode_id) {
	$sources = get_post_meta($episode_id, '_episode_watch_servers', true);
	if (!is_array($sources)) continue;
	foreach ($sources as $source) {
		if (!is_array($source)) continue;
		$source_count++;
		$type = strtolower(trim((string) ($source['type'] ?? 'unknown')));
		$source_types[$type] = ($source_types[$type] ?? 0) + 1;
		$video_id = trim((string) ($source['platform_video_id'] ?? ''));
		if ($video_id !== '') {
			$sources_with_id++;
			$mapped_episode_ids[$episode_id] = true;
		}
		if (preg_match('/^[0-9a-f]{8}-[0-9a-f]{4}-[1-8][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/i', $video_id)) {
			$valid_video_ids++;
		}
		if (trim((string) ($source['platform_relative_path'] ?? '')) !== '') $sources_with_path++;
		if (class_exists('DonghuaCore\\Meta\\EpisodeMeta')
			&& \DonghuaCore\Meta\EpisodeMeta::source_access($source) === 'private') {
			$private_sources++;
		}
	}
}

ksort($source_types);
echo json_encode([
	'episodes' => count($episode_ids),
	'linked_episodes' => count($mapped_episode_ids),
	'source_rows' => $source_count,
	'source_types' => $source_types,
	'sources_with_platform_id' => $sources_with_id,
	'valid_platform_video_uuids' => $valid_video_ids,
	'sources_with_relative_path' => $sources_with_path,
	'private_sources' => $private_sources,
], JSON_UNESCAPED_SLASHES | JSON_UNESCAPED_UNICODE) . PHP_EOL;
