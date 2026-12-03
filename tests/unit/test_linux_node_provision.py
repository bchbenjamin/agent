import importlib.util
import sqlite3
from pathlib import Path

import pytest
from control_plane.storage import SQLiteStore

spec=importlib.util.spec_from_file_location("provision_linux",Path(__file__).parents[2]/"deployment/install/provision-linux-node.py")
module=importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


def test_provision_does_not_overwrite(tmp_path):
    store=SQLiteStore(str(tmp_path/"db"))
    token=module.provision(store,"laptop-linux","laptop","x86_64",8192,"100.92.30.35")
    assert store.verify_node_token("laptop-linux",token)
    assert store.get_node("laptop-linux")["status"] == "offline"
    with pytest.raises(sqlite3.IntegrityError):
        module.provision(store,"laptop-linux","other","x86_64",8192,"100.92.30.35")
    assert store.verify_node_token("laptop-linux",token)
    assert store.verify_audit_chain()

def test_windows_provision_capabilities(tmp_path):
    store=SQLiteStore(str(tmp_path/"db"))
    module.provision(store,"windows-test","windows","AMD64",8192,"100.92.30.35","windows")
    assert store.get_node("windows-test")["capabilities"] == ["terminal","windows","interactive-session","desktop-qa"]
