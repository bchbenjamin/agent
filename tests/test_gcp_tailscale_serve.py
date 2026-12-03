from pathlib import Path


ROOT = Path(__file__).parents[1]
NGINX = ROOT / "deployment/gcp/device_access/nginx.conf"
INSTALLER = ROOT / "deployment/gcp/device_access/install-gcp.sh"
BEEPER = ROOT / "deployment/systemd/beeper.service"


def test_oracle_routes_use_verified_private_serve_tls():
    config = NGINX.read_text()
    assert config.count("proxy_pass https://100.124.153.66:443/;") == 2
    assert config.count("proxy_ssl_name hermes-agent.tail7fd6e5.ts.net;") == 2
    assert config.count("proxy_ssl_verify on;") == 2
    assert config.count("proxy_ssl_trusted_certificate /etc/ssl/certs/ca-certificates.crt;") == 2
    assert "proxy_pass http://127.0.0.1:18081/;" not in config
    assert "proxy_buffering off;" in config
    assert "proxy_request_buffering off;" in config


def test_gcp_proxy_includes_oracle_oauth_routes():
    config = NGINX.read_text()
    snippet = (ROOT / "deployment/gcp/hermes_auth/nginx-oauth.locations.conf").read_text()
    installer = INSTALLER.read_text()
    assert config.count("include /etc/device-access/hermes-auth.locations.conf;") == 1
    assert "proxy_pass http://100.124.153.66:18083;" in snippet
    assert "location = /pi/token/introspection { return 404; }" in snippet
    assert 'AUTH_SNIPPET="$SCRIPT_DIR/../hermes_auth/nginx-oauth.locations.conf"' in installer
    assert 'install -o root -g device-access -m 0640 "$AUTH_SNIPPET" /etc/device-access/hermes-auth.locations.conf' in installer


def test_device_relay_preserves_security_and_session_headers():
    config = NGINX.read_text()
    for header in (
        "Authorization $http_authorization",
        "Origin $http_origin",
        "X-Hermes-Session-Id $http_x_hermes_session_id",
        "X-Hermes-Session-Key $http_x_hermes_session_key",
        "X-Session-Id $http_x_session_id",
        "Mcp-Session-Id $http_mcp_session_id",
        "Mcp-Protocol-Version $http_mcp_protocol_version",
        "Last-Event-ID $http_last_event_id",
    ):
        assert config.count(f"proxy_set_header {header};") == 2
    assert "listen 100.86.220.83:18080;" in config
    assert "deny all;" in config
    assert "location / {\n            return 404;" in config


def test_gcp_installer_validates_serve_endpoint_and_installs_oauth_include():
    installer = INSTALLER.read_text()
    assert 'HERMES_SERVE_IP="${HERMES_SERVE_IP:-100.124.153.66}"' in installer
    assert 'HERMES_SERVE_DNS_NAME="${HERMES_SERVE_DNS_NAME:-hermes-agent.tail7fd6e5.ts.net}"' in installer
    assert 'ip_network("100.64.0.0/10")' in installer
    assert r'\.ts\.net' in installer
    assert "nginx.conf.pre-install." in installer
    assert "KEEP_HERMES_AUTH_ROUTES" not in installer
    assert "include /etc/device-access/hermes-auth.locations.conf;" in installer


def test_beeper_unit_uses_stable_appimage_and_graphical_session():
    unit = BEEPER.read_text()
    assert "ExecStart=/home/bchbenjamin/Applications/Beeper.AppImage" in unit
    assert "Restart=on-failure" in unit
    assert "StartLimitBurst=4" in unit
    assert "/run/user/1000/wayland-0" in unit
    assert "/run/user/1000/bus" in unit
