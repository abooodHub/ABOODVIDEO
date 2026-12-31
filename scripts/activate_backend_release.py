"""Activate an already built, schema-compatible backend image with health rollback."""
import argparse
import json
import os
import re
import subprocess
import time
from pathlib import Path


def command(args, timeout=180):
    result = subprocess.run(args, capture_output=True, timeout=timeout)
    if result.returncode:
        raise RuntimeError("Command failed: " + args[0] + " (" + str(result.returncode) + ")")
    return result.stdout.decode().strip()


def replace_image(source, old, new):
    pattern = re.compile(r"^(\s*image:\s*)" + re.escape(old) + r"[ \t]*$", re.MULTILINE)
    updated, count = pattern.subn(lambda m: m.group(1) + new, source)
    if count != 1:
        raise ValueError("Expected exactly one matching image line")
    return updated


def atomic_write(path, text):
    temp = path.with_name(path.name + ".pending")
    with temp.open("x", encoding="utf-8", newline="") as stream:
        stream.write(text)
    os.chmod(temp, path.stat().st_mode & 0o777)
    os.replace(temp, path)


def preflight(image):
    """Import the candidate without network access or production mounts."""
    check = "from app.main import app; assert '/api/v1/admin/quality-review/integrity' in app.openapi()['paths']"
    command(["docker", "run", "--rm", "--network", "none", "--read-only",
             "--tmpfs", "/tmp", "--tmpfs", "/app/storage:rw,mode=1777",
             "-e", "ENVIRONMENT=test", "-e", "DEBUG=true", "-e", "SECURITY_MODE=lan",
             "-e", "FORCE_HTTPS=false", "-e", "SECRET_KEY=isolated-preflight-test-key-1234567890",
             "-e", "IP_PRIVACY_SALT=isolated-preflight-test-salt-1234567890",
             "-e", "POSTGRES_PASSWORD=isolated", "-e", "DATABASE_URL=postgresql+asyncpg://test:isolated@127.0.0.1/test",
             "-e", "DATABASE_URL_SYNC=postgresql+psycopg://test:isolated@127.0.0.1/test",
             "--entrypoint", "python", image, "-c", check], timeout=180)



def wait_healthy(compose, attempts=90):
    for _ in range(attempts):
        container = compose("ps", "-q", "backend")
        if container:
            state = command(["docker", "inspect", "--format", "{{.State.Health.Status}}", container])
            if state == "healthy":
                return
        time.sleep(2)
    raise RuntimeError("Backend health check timed out")


def activate_with_rollback(compose_path, record_dir, compose, original, updated, image, previous):
    """Restore the previous compose file and verify its health on activation failure."""
    status = record_dir / "status.json"
    try:
        atomic_write(compose_path, updated)
        compose("config", "--quiet")
        compose("up", "-d", "--no-deps", "--pull", "never", "backend")
        wait_healthy(compose)
        status.write_text(json.dumps({"state": "healthy", "image": image,
                                      "previous": previous, "time": time.time()}))
    except Exception:
        try:
            atomic_write(compose_path, original)
            compose("up", "-d", "--no-deps", "--pull", "never", "backend")
            wait_healthy(compose)
        except Exception:
            status.write_text(json.dumps({"state": "rollback_failed", "image": previous}))
            raise
        status.write_text(json.dumps({"state": "rolled_back", "image": previous}))
        raise


def main():
    import fcntl
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--compose", type=Path, default=Path("/opt/aboodvideo/compose.yml"))
    parser.add_argument("--project", default="aboodvideo")
    parser.add_argument("--expected", required=True)
    parser.add_argument("--image", required=True)
    parser.add_argument("--record-dir", type=Path, required=True)
    parser.add_argument("--schema-compatible", action="store_true", required=True)
    args = parser.parse_args()
    args.record_dir.mkdir(parents=True, exist_ok=True, mode=0o700)
    with (args.compose.parent / ".backend-release.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        def compose(*parts):
            return command(["docker", "compose", "-p", args.project, "-f", str(args.compose), *parts])
        config = json.loads(compose("config", "--format", "json"))
        if config["services"]["backend"]["image"] != args.expected:
            raise RuntimeError("Backend image differs from expected")
        command(["docker", "image", "inspect", args.image])
        preflight(args.image)
        original = args.compose.read_text(encoding="utf-8")
        updated = replace_image(original, args.expected, args.image)
        backup = args.record_dir / "compose.before.yml"
        if backup.exists():
            raise RuntimeError("Release record already exists")
        backup.write_text(original, encoding="utf-8")
        os.chmod(backup, 0o600)
        activate_with_rollback(args.compose, args.record_dir, compose, original, updated,
                               args.image, args.expected)
        print("Backend healthy")


if __name__ == "__main__":
    main()
