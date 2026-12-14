from pathlib import Path
from starlette.requests import Request

from app.core import network
from app.core.network import get_real_client_ip

ROOT = Path(__file__).resolve().parents[1]


def _request(peer: str, headers: dict[str, str]) -> Request:
    scope = {
        "type": "http", "method": "GET", "path": "/health", "query_string": b"",
        "headers": [(key.lower().encode(), value.encode()) for key, value in headers.items()],
        "client": (peer, 12345), "server": ("test", 80), "scheme": "http",
    }
    return Request(scope)


def test_production_topology_uses_direct_nginx_and_keeps_proxy_chain():
    nginx = (ROOT / "deploy" / "rc3" / "nginx.default.production.conf").read_text(encoding="utf-8")
    compose = (ROOT / "docker-compose.yml").read_text(encoding="utf-8")
    lan = (ROOT / "compose.v2-lan.yml").read_text(encoding="utf-8")
    release_override = (ROOT / "deploy" / "rc4" / "compose.final3-rc4.yml").read_text(encoding="utf-8")

    assert "listen 80;" in nginx
    assert nginx.count("proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;") == 8
    assert "set_real_ip_from" not in nginx
    assert '"80:80"' in compose
    assert 'name: abv2_net' in lan and '172.30.0.0/16' in lan
    assert "abv2_storage" in lan and "abv2_postgres_data" in lan and "abv2_redis_data" in lan
    assert "aboodvideo-backend:1.1.8-final3-rc4" in release_override
    assert 'cpus: "2.0"' in release_override and 'WEB_CONCURRENCY: "${WEB_CONCURRENCY:-2}"' in release_override
    assert "caddy" not in compose.lower() and "caddy" not in release_override.lower()


def test_untrusted_peer_cannot_override_forwarded_ip(monkeypatch):
    monkeypatch.setattr(network.settings, "TRUSTED_PROXIES", ["172.30.0.0/16"])
    monkeypatch.setattr(network, "_cached_trusted_networks", None)
    monkeypatch.setattr(network, "_cached_trusted_proxies_cfg", None)

    direct = _request("203.0.113.10", {
        "X-Real-IP": "198.51.100.8",
        "X-Forwarded-For": "198.51.100.9",
    })
    assert get_real_client_ip(direct) == "203.0.113.10"


def test_trusted_nginx_appended_chain_ignores_spoofed_left_value(monkeypatch):
    monkeypatch.setattr(network.settings, "TRUSTED_PROXIES", ["172.30.0.0/16"])
    monkeypatch.setattr(network, "_cached_trusted_networks", None)
    monkeypatch.setattr(network, "_cached_trusted_proxies_cfg", None)

    # This is Nginx's proxy_add_x_forwarded_for output: attacker-supplied value,
    # followed by the actual peer address observed by Nginx.
    request = _request("172.30.0.7", {
        "X-Forwarded-For": "198.51.100.9, 203.0.113.44",
    })
    assert get_real_client_ip(request) == "203.0.113.44"
