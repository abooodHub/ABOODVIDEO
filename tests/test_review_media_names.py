
from studio.core.episode_scanner import discover_season_videos, find_season_subtitles, media_suffix
from studio.core.import_discovery import discover_import

def test_directional_marks_preserve_real_paths(tmp_path):
    video = tmp_path / 'Show - 242.mkv‏'
    sub = tmp_path / 'Show - 242.ass‏'
    video.touch()
    sub.touch()
    assert media_suffix(video.name) == '.mkv'
    assert discover_season_videos(tmp_path) == [video]
    assert find_season_subtitles(tmp_path) == [sub]
    result = discover_import(video, 'file')
    assert result['episodes'][0]['source_path'] == str(video.resolve())

def test_unrelated_suffix_is_rejected(tmp_path):
    (tmp_path / 'video.mkv.exe').touch()
    assert discover_season_videos(tmp_path) == []

