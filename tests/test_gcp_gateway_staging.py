from pathlib import Path


ROOT = Path(__file__).parents[1]
SNIPPET = ROOT / "deployment/gcp/ai_gateway/gateway-staging.nginx.conf"


def test_gateway_stage_only_allows_documented_inference_paths():
    config = SNIPPET.read_text()
    for path in (
        "claude/v1/(?:messages|models|capabilities)",
        "codex/v1/(?:responses|chat/completions|models|capabilities)",
        "v1/(?:models|responses|chat/completions)",
    ):
        assert path in config
    assert "location /gateway/" in config
    assert "return 404" in config
    assert "proxy_buffering off" in config
    assert "proxy_pass http://127.0.0.1:18082" in config


def test_gateway_stage_never_routes_admin_or_personal_device_paths():
    config = SNIPPET.read_text()
    assert "/api/" not in config
    assert "_ingress" not in config
    assert "personal-ai" not in config


def test_device_installer_keeps_gateway_snippet_optional():
    installer = (ROOT / "deployment/gcp/device_access/install-gcp.sh").read_text()
    assert 'elif [[ ! -e /etc/device-access/ai-gateway-staging.conf ]]' in installer
    assert "install -o root -g device-access -m 0640 /dev/null" in installer
