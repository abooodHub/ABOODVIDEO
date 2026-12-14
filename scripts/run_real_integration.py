"""Create and remove an owned disposable stack, then run isolated pytest.

Usage: python scripts/run_real_integration.py [pytest arguments]
Existing containers, ports, networks and volumes are never replaced.
"""
import json
import os
from pathlib import Path
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import uuid

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tests"))
from real_platform_support import IMAGE, LABEL, NETWORK, VOLUME, assert_owned, docker

# Match the repository Compose dependencies, including their distro/build.
POSTGRES_IMAGE = "postgres:16.4-alpine3.20"
REDIS_IMAGE = "redis:7.2.5-alpine3.20"
NGINX_IMAGE = "abv-real-e2e-nginx:20261210"


def main():
    run_id = uuid.uuid4().hex
    owned = []
    evidence = Path(tempfile.mkdtemp(prefix="abv-integration-run-"))
    print(f"INTEGRATION_EVIDENCE={evidence}", flush=True)
    docker("version", "--format", "{{.Server.Version}}")
    docker("info", "--format", "{{.OSType}}")
    if os.getenv("ABV_INTEGRATION_IMAGE"):
        if docker("image","inspect","--format",'{{ index .Config.Labels "abv.purpose" }}',IMAGE) != LABEL:
            raise RuntimeError("The supplied staging candidate is not labelled for disposable integration")
    # Refuse collisions before making any changes.
    names = {line.lstrip("/") for line in docker("ps", "-a", "--format", "{{.Names}}").splitlines()}
    reserved = {"abv-f16-pg", "abv-f16-redis", "abv-real-e2e-api", "abv-real-e2e-worker-1", "abv-real-e2e-worker-2"}
    if names & reserved:
        raise RuntimeError("Reserved integration container name is already in use")
    if NETWORK in docker("network", "ls", "--format", "{{.Name}}").splitlines():
        raise RuntimeError("Reserved integration network is already in use")
    if VOLUME in docker("volume", "ls", "--format", "{{.Name}}").splitlines():
        raise RuntimeError("Reserved integration volume is already in use")
    def reserve_free_port(candidates):
        for candidate in candidates:
            with socket.socket() as sock:
                try:
                    sock.bind(("127.0.0.1", candidate))
                except OSError:
                    continue
                return candidate
        raise RuntimeError(f"No isolated integration port is available from {candidates}")

    pg_port = reserve_free_port((25432, 35432, 45432, 55432))
    redis_port = reserve_free_port((26379, 36379, 46379, 56379))
    api_port = reserve_free_port((28080, 38080, 48080, 58080))
    https_port = reserve_free_port((28443, 38443, 48443, 58443))
    try:
        if IMAGE not in docker("image", "ls", "--format", "{{.Repository}}:{{.Tag}}").splitlines():
            build = evidence / "build"; build.mkdir()
            shutil.copy2(ROOT / "backend/requirements.txt", build / "requirements.txt")
            (build / "Dockerfile").write_text(
                "FROM python:3.12-slim\nWORKDIR /app\n"
                "RUN apt-get update && apt-get install -y --no-install-recommends ffmpeg libpq5 procps && rm -rf /var/lib/apt/lists/*\n"
                "COPY requirements.txt /tmp/requirements.txt\nRUN pip install --no-cache-dir -r /tmp/requirements.txt\n",
                encoding="utf-8",
            )
            docker("build", "--label", f"abv.purpose={LABEL}", "-t", IMAGE, str(build), timeout=900)
        nginx_image = os.getenv("ABV_INTEGRATION_NGINX_IMAGE", NGINX_IMAGE)
        if "ABV_INTEGRATION_NGINX_IMAGE" not in os.environ and nginx_image not in docker("image", "ls", "--format", "{{.Repository}}:{{.Tag}}").splitlines():
            docker("build", "--label", f"abv.purpose={LABEL}", "-t", nginx_image,
                   "-f", str(ROOT / "nginx/Dockerfile"), str(ROOT / "nginx"), timeout=900)
        os.environ["ABV_INTEGRATION_NGINX_IMAGE"] = nginx_image
        docker("network", "create", "--label", f"abv.purpose={LABEL}", "--label", f"abv.run={run_id}", NETWORK)
        owned.append(("network", NETWORK))
        docker("volume", "create", "--label", f"abv.purpose={LABEL}", "--label", f"abv.run={run_id}", VOLUME)
        owned.append(("volume", VOLUME))
        docker("run", "-d", "--name", "abv-f16-pg", "--network", NETWORK, "--network-alias", "pg",
               "--label", f"abv.purpose={LABEL}", "--label", f"abv.run={run_id}", "-p", f"127.0.0.1:{pg_port}:5432",
               "-e", "POSTGRES_USER=fixture", "-e", "POSTGRES_PASSWORD=fixture_only", "-e", "POSTGRES_DB=aboodvideo_test", POSTGRES_IMAGE)
        owned.append(("container", "abv-f16-pg"))
        docker("run", "-d", "--name", "abv-f16-redis", "--network", NETWORK, "--network-alias", "redis",
               "--label", f"abv.purpose={LABEL}", "--label", f"abv.run={run_id}", "-p", f"127.0.0.1:{redis_port}:6379", REDIS_IMAGE,
               "redis-server","--save","60","1","--loglevel","notice","--maxmemory","512mb","--maxmemory-policy","volatile-lru")
        owned.append(("container", "abv-f16-redis"))
        deadline = time.monotonic() + 45
        while time.monotonic() < deadline:
            # The image's initialization server listens on a Unix socket only;
            # wait for the final TCP server, not that short-lived bootstrap.
            result = subprocess.run(["docker", "exec", "abv-f16-pg", "pg_isready", "-h", "127.0.0.1", "-U", "fixture"], capture_output=True)
            if result.returncode == 0: break
            time.sleep(.2)
        else: raise RuntimeError("Disposable PostgreSQL did not become ready")
        if docker("exec", "abv-f16-redis", "redis-cli", "ping") != "PONG":
            raise RuntimeError("Disposable Redis did not become ready")
        docker("exec", "abv-f16-pg", "createdb", "-U", "fixture", "aboodvideo_e2e_test")
        env = dict(os.environ, ABV_TEST_PG_PORT=str(pg_port), ABV_TEST_REDIS_PORT=str(redis_port),
                   ABV_TEST_HTTP_PORT=str(api_port), ABV_TEST_HTTPS_PORT=str(https_port),
                   ABV_RUN_REAL_INTEGRATION="1", ABOODVIDEO_RUN_BROWSER_TEST="1",
                   ABOODVIDEO_RUN_LIVE_BROWSER_TEST="0", ABV_INTEGRATION_RUN_ID=run_id)
        args = sys.argv[1:] or ["tests", "-q", "--tb=short", "--show-capture=no"]
        # A generic full-suite invocation must never opt into the live server test.
        args += ["--ignore=" + str(ROOT / "tests/test_admin_auth_live_browser_acceptance.py"), "--junitxml=" + str(evidence / "results.xml")]
        with (evidence / "results.log").open("w", encoding="utf-8") as log:
            process = subprocess.Popen([sys.executable, str(ROOT / "scripts/run_f16_isolated.py"), *args], cwd=ROOT, env=env,
                                       stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace")
            try:
                if hasattr(sys.stdout,"reconfigure"):
                    sys.stdout.reconfigure(encoding="utf-8",errors="replace")
                for line in process.stdout:
                    print(line, end="", flush=True); log.write(line); log.flush()
                return process.wait()
            finally:
                if process.poll() is None:
                    process.terminate(); process.wait(timeout=30)
    finally:
        # Remove only containers created in this invocation or attached to its
        # new exclusive network. Every deletion requires the purpose label.
        if ("network", NETWORK) in owned:
            network = json.loads(docker("network", "inspect", NETWORK))[0]
            assert network["Labels"].get("abv.run") == run_id
            for container in network["Containers"]:
                assert_owned(container)
                docker("rm", "-f", "-v", container)
            # Also catch stopped containers, absent from the active endpoint list.
            for container in docker("ps", "-a", "--filter", f"label=abv.run={run_id}", "--format", "{{.ID}}").splitlines():
                assert_owned(container)
                docker("rm", "-f", "-v", container)
        for kind, name in reversed(owned):
            if kind == "volume":
                assert docker("volume", "inspect", "--format", '{{ index .Labels "abv.run" }}', name) == run_id
                docker("volume", "rm", name)
            elif kind == "network":
                docker("network", "rm", name)
        print("DISPOSABLE_STACK_REMOVED=YES", flush=True)


if __name__ == "__main__":
    raise SystemExit(main())
