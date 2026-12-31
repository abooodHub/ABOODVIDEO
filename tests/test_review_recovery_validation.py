from studio.core.recovery_validation import package_file, valid_manifest_files, valid_playlists


def test_recovery_validates_files_and_playlist(tmp_path):
    root = tmp_path / 'package'
    root.mkdir()
    (root / 'segment.ts').write_bytes(b'abc')
    (root / 'index.m3u8').write_text('#EXTM3U\n#EXT-X-ENDLIST\n', encoding='utf-8')
    assert valid_manifest_files(root, [{'path': 'segment.ts', 'size_bytes': 3}])
    assert valid_playlists(root, [{'playlist_path': 'index.m3u8'}])
    assert not valid_manifest_files(root, [{'path': 'segment.ts', 'size_bytes': 4}])
    assert not valid_manifest_files(root, [])


def test_recovery_rejects_files_outside_package(tmp_path):
    root = tmp_path / 'package'
    root.mkdir()
    outside = tmp_path / 'outside.m3u8'
    outside.write_text('#EXT-X-ENDLIST', encoding='utf-8')
    assert package_file(root, '../outside.m3u8') is None
    assert package_file(root, str(outside)) is None
    assert not valid_playlists(root, [{'playlist_path': '../outside.m3u8'}])
    assert not valid_manifest_files(root, [None])
