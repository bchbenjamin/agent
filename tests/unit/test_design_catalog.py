from pathlib import Path
import pytest
from integrations.design.search import search,DOMAINS
ROOT=Path(__file__).resolve().parents[2]/"pai_mcp/shared_skills/ui-design-catalog/data"
def test_catalog():
    assert all((ROOT/p).is_file() for p in DOMAINS.values())
    rows=search(ROOT,"colors","dashboard")
    assert rows and len(rows)<=3
    with pytest.raises(ValueError):search(ROOT,"../secret","x")
    with pytest.raises(ValueError):search(ROOT,"colors","x",100)
