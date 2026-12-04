import json

from control_plane.config import api_base_url
from pai_mcp.server import _helper_launcher, server
from personal_ai_api.routes.health import health


def test_coneale_api_url_precedes_legacy_alias():
    assert api_base_url({"CONEALE_API_URL": "http://coneale.local/", "PAI_API_URL": "http://legacy/"}) == "http://coneale.local"


def test_legacy_api_url_remains_supported():
    assert api_base_url({"PAI_API_URL": "http://legacy/"}) == "http://legacy"


def test_coneale_default_keeps_legacy_domain_until_dns_cutover():
    assert api_base_url({}) == "https://api.hermes.bchbenjamin.in"


def test_mcp_and_health_expose_coneale_with_compatibility_service_name():
    assert server.name == "Coneale Personal AI"
    result = health()
    assert result["product"] == "coneale"
    assert result["service"] == "personal-ai-api"


def test_helper_launcher_prefers_coneale_and_keeps_hermes_fallback():
    command = _helper_launcher("coneale-desktop", "hermes-desktop")
    assert command[:2] == ["python3", "-c"]
    assert command[3:] == ["coneale-desktop", "hermes-desktop"]
    assert "os.path.isfile" in command[2]


def test_chatgpt_plugin_metadata_uses_coneale_display_identity():
    with open("deployment/clients/chatgpt-plugin/plugin.json", encoding="utf-8") as f:
        data = json.load(f)
    interface = data["extensions"]["com.openai"]["interface"]
    assert interface["displayName"] == "Coneale Personal AI"
