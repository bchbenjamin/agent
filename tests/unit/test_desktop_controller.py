import json,base64
import pytest
from integrations.desktop import controller as c
from pai_mcp import server as m

def test_exact_window_selector_translation():
    name,args=c.validated("focus",{"window_title":"fixture"})
    assert name=="activate_window" and args["title"]=="fixture"
    assert args["screenshot_after"] is False
    with pytest.raises(ValueError):
        c.validated("click",{"screenshot_file_path":"/etc/shadow"})

def test_native_click_maps_single_output_and_rejects_outside(monkeypatch):
    import asyncio
    calls=[]
    async def call(env,tool,args):
        calls.append((tool,args))
        if tool=="desktop_info":
            return {"outputs":[{"transform":"Normal","scale":1.0,"logical":{"x":0,"y":0,"width":1440,"height":900}}]}
        return {"dispatched":True}
    monkeypatch.setattr(c,"native_call",call)
    assert asyncio.run(c.native_input("click",{"x":320,"y":131},{}))["dispatched"]
    assert calls[-1]==("click",{"x":320,"y":131,"space":"logical"})
    with pytest.raises(ValueError):asyncio.run(c.native_input("click",{"x":1440,"y":0},{}))
    assert calls[-1][0]=="desktop_info"

def test_native_key_normalizes_legacy_chord_names(monkeypatch):
    import asyncio
    calls=[]
    async def call(env,tool,args):
        calls.append((tool,args))
        if tool=="desktop_info":
            return {"outputs":[{"transform":"Normal","scale":1.0,"logical":{"x":0,"y":0,"width":1440,"height":900}}]}
        return {"dispatched":True}
    monkeypatch.setattr(c,"native_call",call)
    assert asyncio.run(c.native_input("key",{"key":"CTRL+L"},{}))["dispatched"]
    assert calls[-1]==("key",{"keys":["ctrl","l"]})

def test_native_focus_confirmation_requires_exact_target():
    assert c._focus_was_confirmed({"ok":True,"focus":{"exact_window_focused":True}})
    assert not c._focus_was_confirmed({"ok":True,"focus":{"exact_window_focused":False}})
    assert not c._focus_was_confirmed({"ok":True})

def test_native_input_focuses_target_before_dispatch(monkeypatch,tmp_path):
    import asyncio
    (tmp_path/".local/bin").mkdir(parents=True)
    (tmp_path/".local/bin/wayland-mcp").touch()
    monkeypatch.setattr(c.Path,"home",lambda:tmp_path)
    monkeypatch.setattr(c,"environment",lambda:{"WAYLAND_DISPLAY":"wayland-0"})
    calls=[]
    async def focus(env,title):
        calls.append(("focus",title))
        return {"ok":True,"focus":{"exact_window_focused":True}}
    async def native(action,args,env):
        calls.append(("input",action,args))
        return {"dispatched":True}
    monkeypatch.setattr(c,"focus_native_target",focus)
    monkeypatch.setattr(c,"native_input",native)
    out=asyncio.run(c.invoke("type",{"text":"harmless probe","window_title":"Probe"}))
    assert out["ok"] is True
    assert calls==[("focus","Probe"),("input","type",{"text":"harmless probe"})]

def test_desktop_result_image_content(monkeypatch):
    jpeg=base64.b64encode(b"\xff\xd8test").decode()
    monkeypatch.setattr(m,"_api",lambda *args,**kwargs:{"status":"completed","operation":"exec","payload":{"argv":["python3","-c","import os,sys; p=os.path.expanduser('~/.local/bin/hermes-desktop'); os.execv(p,[p,*sys.argv[1:]])","screenshot","{}"]},"result":{"stdout":json.dumps({"ok":True,"image":{"mime":"image/jpeg","base64":jpeg,"image_width":480,"image_height":300,"capture_width":1440,"capture_height":900}})}})
    out=m.desktop_result("task")
    assert out[1].type=="image" and out[1].data==jpeg
    assert json.loads(out[0].text)["image_metadata"]["capture_width"]==1440

def test_coneale_desktop_result_accepts_branded_launcher(monkeypatch):
    jpeg=base64.b64encode(b"\xff\xd8\xfffixture").decode()
    monkeypatch.setattr(m,"_api",lambda *args,**kwargs:{"status":"completed","operation":"exec","payload":{"argv":[
        "python3","-c","import os,sys; base=os.path.expanduser('~/.local/bin/')",
        "coneale-desktop","hermes-desktop","screenshot","{}"
    ]},"result":{"stdout":json.dumps({"ok":True,"image":{"mime":"image/jpeg","base64":jpeg}})}})
    out=m.desktop_result("task")
    assert json.loads(out[0].text)["ok"] is True

def test_get_task_returns_screenshot_as_mcp_image_content(monkeypatch):
    jpeg=base64.b64encode(b"\xff\xd8\xfffixture").decode()
    task={"task_id":"task_fixture","status":"completed","operation":"exec","target_node":"pi5",
          "created_at":"2026-12-04T00:00:00Z","completed_at":"2026-12-04T00:00:01Z",
          "payload":{"argv":["/home/bchbenjamin/.local/bin/coneale-desktop","screenshot","{}"]},
          "result":{"returncode":0,"stdout":json.dumps({"ok":True,"action":"screenshot","image":{"mime":"image/jpeg","base64":jpeg,"capture_width":1440,"capture_height":900}})}}
    monkeypatch.setattr(m,"_api",lambda *args,**kwargs:task)
    result=m.get_task("task_fixture")
    assert [block.type for block in result]==["text","image"]
    assert result[1].mimeType=="image/jpeg" and result[1].data==jpeg
    assert jpeg not in result[0].text

def test_get_task_does_not_promote_arbitrary_command_output_to_image(monkeypatch):
    jpeg=base64.b64encode(b"\xff\xd8\xfffixture").decode()
    task={"task_id":"task_fixture","status":"completed","operation":"exec","target_node":"pi5",
          "payload":{"argv":["python3","-c","print('hello')"]},
          "result":{"returncode":0,"stdout":json.dumps({"image":{"mime":"image/jpeg","base64":jpeg}})}}
    monkeypatch.setattr(m,"_api",lambda *args,**kwargs:task)
    assert m.get_task("task_fixture") is task

def test_discovery_scope_and_routes(monkeypatch):
    monkeypatch.setattr(m,"client_capabilities",lambda:{"scopes":["context:read","terminal:execute"]})
    r=m.discover_addons("desktop")
    row=next(x for x in r["addons"] if x["id"]=="computer-use-linux")
    assert row["tools"]==["desktop_action","desktop_plan","desktop_result"]
    assert not any(x["id"]=="beeper" for x in m.discover_addons()["addons"])

def test_plan_prevalidates_and_stops(monkeypatch):
    import asyncio
    calls=[]
    async def invoke(action,args):
        calls.append(action)
        assert args["window_title"]=="fixture"
        return {"ok":action!="type","backend":"wayland-mcp","result":{"dispatched":True}}
    monkeypatch.setattr(c,"invoke",invoke)
    steps=[{"action":"click","arguments":{"x":2,"y":3}},{"action":"type","arguments":{"text":"test"}},{"action":"click","arguments":{"x":5,"y":6}}]
    out=asyncio.run(c.plan({"window_title":"fixture","steps":steps,"screenshot":False}))
    assert out["failed_step"]==2 and calls==["click","type"]
    calls.clear()
    steps[2]["arguments"]={"x":1}
    with pytest.raises(ValueError):asyncio.run(c.plan({"window_title":"fixture","steps":steps}))
    assert not calls


def test_crop_arguments_validated():
    assert c.validated("screenshot",{"region_x":100,"region_y":200,"region_width":640,"region_height":400})[1]["region_width"]==640
    with pytest.raises(ValueError):
        c.validated("screenshot",{"region_x":-1})
