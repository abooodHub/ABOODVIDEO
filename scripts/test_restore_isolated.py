#!/usr/bin/env python3
"""Verify a trusted dump in a disposable PostgreSQL container with no network."""
import argparse
import hashlib
import os
from pathlib import Path
import re
import subprocess
import tempfile
import uuid


def run_isolated_restore_test(dump_path=None, test_db_name="aboodvideo_restore_test"):
    if not re.fullmatch(r"[a-z_][a-z0-9_]{0,62}", test_db_name):
        raise ValueError("Invalid temporary database name")
    name = "abv-restore-" + uuid.uuid4().hex
    with tempfile.TemporaryDirectory(prefix="abv-restore-") as work:
        source = Path(dump_path) if dump_path else Path(work) / "snapshot.dump"
        if not dump_path:
            with source.open("xb") as out:
                subprocess.run(["docker", "exec", os.getenv("PG_CONTAINER", "aboodvideo_postgres"),
                                "sh", "-ec", 'pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" -Fc'],
                               stdout=out, check=True)
        checksum = Path(str(source) + ".sha256")
        if checksum.exists():
            with source.open("rb") as stream:
                if hashlib.file_digest(stream, "sha256").hexdigest() != checksum.read_text().split()[0]:
                    raise ValueError("Backup checksum mismatch")
        subprocess.run(["docker", "run", "--rm", "-d", "--network", "none", "--name", name,
                        "-e", "POSTGRES_HOST_AUTH_METHOD=trust", "-e", "POSTGRES_DB=" + test_db_name,
                        "postgres:16-alpine"], check=True)
        try:
            subprocess.run(["docker", "exec", name, "sh", "-ec",
                            "until pg_isready -q -h 127.0.0.1 -U postgres; do sleep 1; done"],
                           check=True, timeout=90)
            with source.open("rb") as stream:
                subprocess.run(["docker", "exec", "-i", name, "pg_restore", "-U", "postgres",
                                "-d", test_db_name, "--no-owner", "--no-acl", "--exit-on-error"],
                               stdin=stream, check=True)
            checks = ["SELECT version_num FROM alembic_version;"]
            for table in ("users", "videos", "video_renditions", "video_subtitles", "transcode_jobs",
                          "api_keys", "package_upload_sessions", "package_files"):
                checks.append(f"SELECT '{table}', count(*) FROM {table};")
            subprocess.run(["docker", "exec", name, "psql", "-U", "postgres", "-d", test_db_name,
                            "-v", "ON_ERROR_STOP=1", "-Atc", " ".join(checks)], check=True)
            return True
        finally:
            subprocess.run(["docker", "stop", name], check=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dump-file")
    parser.add_argument("--test-db", default="aboodvideo_restore_test")
    args = parser.parse_args()
    run_isolated_restore_test(args.dump_file, args.test_db)
