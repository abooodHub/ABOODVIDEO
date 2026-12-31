"""Streaming authenticated encryption for PostgreSQL custom-format backups."""
import hashlib
import hmac
import os
from pathlib import Path
import tempfile
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
from app.core.config import settings

MAGIC = b"ABVDB1"
CHUNK = 1024 * 1024


def backup_key():
    key = settings.BACKUP_ENCRYPTION_KEY or settings.SECRET_KEY
    return hmac.new(key.encode(), b"postgres-backup-encryption-v1", hashlib.sha256).digest()


def encrypt_file(source, destination):
    nonce = os.urandom(12)
    cipher = Cipher(algorithms.AES(backup_key()), modes.GCM(nonce)).encryptor()
    with open(source, "rb") as inp, open(destination, "xb") as out:
        os.chmod(destination, 0o600)
        out.write(MAGIC + nonce)
        for chunk in iter(lambda: inp.read(CHUNK), b""):
            out.write(cipher.update(chunk))
        out.write(cipher.finalize())
        out.write(cipher.tag)


def decrypt_file(source, destination):
    destination = Path(destination)
    if destination.exists():
        raise FileExistsError("Destination already exists")
    fd, tmp = tempfile.mkstemp(prefix=".abv-restore-", dir=destination.parent)
    try:
        with os.fdopen(fd, "wb") as out, open(source, "rb") as inp:
            if inp.read(len(MAGIC)) != MAGIC:
                raise ValueError("Invalid backup format")
            nonce = inp.read(12)
            inp.seek(-16, os.SEEK_END)
            tag = inp.read(16)
            end = inp.tell() - 16
            inp.seek(len(MAGIC) + 12)
            cipher = Cipher(algorithms.AES(backup_key()), modes.GCM(nonce, tag)).decryptor()
            while inp.tell() < end:
                out.write(cipher.update(inp.read(min(CHUNK, end - inp.tell()))))
            out.write(cipher.finalize())
        if destination.exists():
            raise FileExistsError("Destination already exists")
        os.replace(tmp, destination)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


def dump_database(destination):
    import subprocess
    from sqlalchemy.engine import make_url
    url = make_url(settings.DATABASE_URL_SYNC)
    env = os.environ.copy()
    env.update(PGHOST=url.host or "localhost", PGPORT=str(url.port or 5432),
               PGDATABASE=url.database or "", PGUSER=url.username or "", PGPASSWORD=url.password or "")
    for key in ("sslmode", "sslrootcert", "sslcert", "sslkey"):
        if key in url.query:
            env["PG" + key.upper()] = str(url.query[key])
    lib = "/opt/pgclient/lib"
    env["LD_LIBRARY_PATH"] = lib
    bin_dir = "/opt/pgclient/bin"
    subprocess.run([bin_dir + "/pg_dump", "--format=custom", "--no-owner", "--no-acl", "--file", str(destination)],
                   env=env, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, timeout=7200)
    subprocess.run([bin_dir + "/pg_restore", "--list", str(destination)], env=env, check=True,
                   stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, timeout=600)


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description="Decrypt an ABOODVIDEO PostgreSQL backup")
    parser.add_argument("source")
    parser.add_argument("destination")
    args = parser.parse_args()
    decrypt_file(args.source, args.destination)
