"""Store verified source fingerprints for duplicate review."""
from alembic import op
import sqlalchemy as sa
import hashlib

revision = "0024_video_fingerprints"
down_revision = "0023_storage_replicas"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("videos", sa.Column("source_sha256", sa.String(64), nullable=True))
    op.add_column("videos", sa.Column("source_fingerprint_kind", sa.String(32), nullable=True))
    op.create_index("ix_videos_source_fingerprint", "videos",
                    ["source_fingerprint_kind", "source_sha256"])
    # Existing verified upload hashes can be reused without rereading media.
    op.execute("""
        UPDATE videos v SET source_sha256 = lower(u.final_sha256),
            source_fingerprint_kind = 'file_sha256'
        FROM (SELECT DISTINCT ON (video_id) video_id, final_sha256
              FROM upload_sessions
              WHERE status::text = 'COMPLETED' AND final_sha256 ~ '^[0-9a-fA-F]{64}$'
              ORDER BY video_id, updated_at DESC) u
        WHERE v.id = u.video_id
    """)
    # Direct imports store their verified hash in the audit record.
    op.execute("""
        UPDATE videos v SET source_sha256 = lower(a.sha),
            source_fingerprint_kind = CASE WHEN a.media_type = 'hls'
                THEN 'hls_bundle_sha256' ELSE 'file_sha256' END
        FROM (SELECT DISTINCT ON (target_id) target_id,
                    metadata_json->>'source_sha256' AS sha,
                    metadata_json->>'media_type' AS media_type
              FROM audit_logs WHERE action IN ('VIDEO_DIRECT_IMPORTED', 'VIDEO_READY_FILE_STORED')
                AND target_entity = 'video'
                AND metadata_json->>'source_sha256' ~ '^[0-9a-fA-F]{64}$'
              ORDER BY target_id, created_at DESC) a
        WHERE v.id::text = a.target_id AND v.source_sha256 IS NULL
    """)
    # Only promoted packages matching the active generation have verified files.
    connection = op.get_bind()
    sessions = connection.execute(sa.text("""
        SELECT s.id, s.video_id FROM package_upload_sessions s
        JOIN videos v ON v.id = s.video_id AND v.active_generation_id = s.target_generation_id
        WHERE s.status = 'READY'
    """))
    for session in sessions:
        files = connection.execute(sa.text("""
            SELECT relative_path, expected_sha256 FROM package_files
            WHERE package_session_id = :id AND status = 'COMPLETED'
              AND lower(relative_path) ~ '\\.(ts|m4s|mp4)$'
        """), {"id": session.id}).all()
        records = sorted((p.replace("\\", "/"), h.lower()) for p, h in files)
        if records:
            digest = hashlib.sha256("".join(f"{p}:{h}\n" for p, h in records).encode()).hexdigest()
            connection.execute(sa.text("""
                UPDATE videos SET source_sha256 = :digest,
                    source_fingerprint_kind = 'segment_bundle_sha256' WHERE id = :id
            """), {"digest": digest, "id": session.video_id})


def downgrade():
    op.drop_index("ix_videos_source_fingerprint", table_name="videos")
    op.drop_column("videos", "source_fingerprint_kind")
    op.drop_column("videos", "source_sha256")
