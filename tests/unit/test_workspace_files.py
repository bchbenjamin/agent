import pytest
from integrations.files import controller as c
from pai_mcp import server as m

def test_create_read_edit_and_stale_hash(tmp_path,monkeypatch):
    monkeypatch.setattr(c,"ROOTS",{"workspace":tmp_path})
    assert c.operate("mkdir","workspace","test",{})["ok"]
    h=c.operate("write","workspace","test/a.txt",{"content":"hello"})["sha256"]
    assert c.operate("read","workspace","test/a.txt",{})["text"]=="hello"
    with pytest.raises(FileExistsError):c.operate("write","workspace","test/a.txt",{"content":"overwrite"})
    c.operate("edit","workspace","test/a.txt",{"old":"hello","new":"world","expected_sha256":h})
    with pytest.raises(ValueError):c.operate("edit","workspace","test/a.txt",{"old":"world","new":"bad","expected_sha256":h})
    assert c.operate("read","workspace","test/a.txt",{})["text"]=="world"

@pytest.mark.parametrize("path",["../secret","/etc/passwd",".env","a/.git/config","a//b"])
def test_path_rejected(path):
    with pytest.raises(ValueError):c.parts(path)

def test_symlink_not_followed(tmp_path,monkeypatch):
    monkeypatch.setattr(c,"ROOTS",{"workspace":tmp_path})
    (tmp_path/"link").symlink_to("/etc/passwd")
    with pytest.raises(OSError):c.operate("read","workspace","link",{})
    (tmp_path/"outside").symlink_to("/etc",target_is_directory=True)
    with pytest.raises(OSError):c.operate("read","workspace","outside/passwd",{})

def test_file_scope(monkeypatch):
    monkeypatch.setattr(m,"client_capabilities",lambda:{"scopes":["files:read","terminal:execute"]})
    monkeypatch.setattr(m,"submit_task",lambda n,o,p:(n,o,p))
    assert m.file_action("pi5","read","workspace","a",{})[1]=="exec"
    with pytest.raises(PermissionError):m.file_action("pi5","write","workspace","a",{})
