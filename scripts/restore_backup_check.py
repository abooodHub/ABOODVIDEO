"""Verify an encrypted download in an isolated, temporary PostgreSQL container."""
import argparse
import getpass
import hashlib
import hmac
import os
from pathlib import Path
import subprocess
import tempfile
import time
import uuid

from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes


def decrypt(source, destination, secret):
    key = hmac.new(secret.encode(), b"postgres-backup-encryption-v1", hashlib.sha256).digest()
    with source.open("rb") as inp, destination.open("xb") as out:
        os.chmod(destination, 0o600)
        if inp.read(6) != b"ABVDB1":
            raise ValueError("Invalid backup format")
        nonce = inp.read(12)
        if source.stat().st_size < 34:
            raise ValueError("Incomplete backup")
        inp.seek(-16, os.SEEK_END)
        tag = inp.read(16)
        end = inp.tell() - 16
        inp.seek(18)
        cipher = Cipher(algorithms.AES(key), modes.GCM(nonce, tag)).decryptor()
        while inp.tell() < end:
            out.write(cipher.update(inp.read(min(1024**2, end - inp.tell()))))
        out.write(cipher.finalize())


def run(*args, **kwargs):
    return subprocess.run(args, check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE, **kwargs)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("backup", type=Path)
    parser.add_argument("--postgres-image", required=True, help="Existing local PostgreSQL image matching the server major version")
    args = parser.parse_args()
    secret = getpass.getpass("Backup encryption key: ")
    if not secret:
        parser.error("A backup encryption key is required")
    name = "abv-restore-check-" + uuid.uuid4().hex
    started = False
    try:
        with tempfile.TemporaryDirectory(prefix="abv-restore-check-") as tmp:
            dump = Path(tmp) / "database.dump"
            decrypt(args.backup, dump, secret)
            run("docker", "run", "--pull", "never", "-d", "--network", "none", "--memory", "1g",
                "--cpus", "1", "--name", name, "-e", "POSTGRES_HOST_AUTH_METHOD=trust",
                "-e", "POSTGRES_DB=abv_restore_check", args.postgres_image, timeout=90)
            started = True
            for _ in range(90):
                ready = subprocess.run(["docker", "exec", name, "pg_isready", "-h", "127.0.0.1", "-U", "postgres",
                    "-d", "abv_restore_check"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=5)
                if ready.returncode == 0:
                    break
                time.sleep(1)
            else:
                raise RuntimeError("Temporary PostgreSQL did not start")
            with dump.open("rb") as source:
                run("docker", "exec", "-i", name, "pg_restore", "-U", "postgres", "-d",
                    "abv_restore_check", "--no-owner", "--no-acl", "--exit-on-error", stdin=source, timeout=1200)
            result = run("docker", "exec", name, "psql", "-U", "postgres", "-d", "abv_restore_check",
                         "-Atc", "SELECT count(*) FROM videos; SELECT count(*) FROM video_renditions;", timeout=30)
            print("Restore verified. Videos and renditions:", result.stdout.decode().strip().replace("\n", " / "))
    except Exception as exc:
        print("Restore verification failed:", type(exc).__name__)
        return 1
    finally:
        if started:
            subprocess.run(["docker", "rm", "-f", name], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=30)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
