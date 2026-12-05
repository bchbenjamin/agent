from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

def test_development_workers_allow_jit():
    for name in ("personal-ai-node.service", "personal-ai-node-oracle-staging.service"):
        text = (ROOT / "deployment/systemd" / name).read_text()
        assert "MemoryDenyWriteExecute=false" in text
        assert "User=pai-agent" in text
        assert "ProtectSystem=full" in text

def test_control_plane_retains_memory_hardening():
    for name in ("personal-ai-api.service", "personal-ai-mcp.service"):
        text = (ROOT / "deployment/systemd" / name).read_text()
        assert "MemoryDenyWriteExecute=true" in text
