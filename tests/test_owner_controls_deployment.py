from pathlib import Path


ROOT = Path(__file__).parents[1]


def test_owner_controls_firewall_is_limited_to_gcp_issuer_upstream():
    installer = (ROOT / "deployment/oracle/update-owner-controls.sh").read_text()
    assert 'source address="100.86.220.83/32"' in installer
    assert 'port="18083"' in installer
    assert 'port="18084"' not in installer
    assert "firewall-before.txt" in installer


def test_oauth_proxy_routes_are_included_and_introspection_stays_private():
    nginx = (ROOT / "deployment/gcp/device_access/nginx.conf").read_text()
    locations = (ROOT / "deployment/gcp/hermes_auth/nginx-oauth.locations.conf").read_text()
    assert nginx.count("include /etc/device-access/hermes-auth.locations.conf;") == 1
    assert "proxy_pass http://100.124.153.66:18083;" in locations
    assert "location = /pi/token/introspection { return 404; }" in locations


def test_approval_bridge_reuses_protected_existing_telegram_configuration():
    installer = (ROOT / "deployment/oracle/update-owner-controls.sh").read_text()
    assert "/home/opc/.hermes-pi/.env" in installer
    assert "TELEGRAM_BOT_TOKEN" in installer
    assert "p.lstat()" in installer
    assert "stat.S_ISREG(st.st_mode)" in installer
    assert "st.st_uid!=1000" in installer
    assert "stat.S_IMODE(st.st_mode)&0o077" in installer
    assert "getChat" in installer
    assert "getUpdates" not in installer


def test_owner_controls_installer_copies_runtime_config_imported_by_mcp():
    installer = (ROOT / "deployment/oracle/update-owner-controls.sh").read_text()
    mcp = (ROOT / "pai_mcp/server.py").read_text()
    assert "from control_plane.config import api_base_url" in mcp
    assert "control-plane/config.py" in installer
