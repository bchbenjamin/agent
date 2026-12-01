#!/opt/personal-ai/.venv/bin/python
"""Bounded desktop access using the installed computer-use-linux MCP and grim.
No root, service sandbox changes, public listener, or arbitrary upstream tool call.
Screenshot metadata maps displayed pixels to the full Wayland capture.
"""
from __future__ import annotations
import asyncio, base64, io, json, os, subprocess, sys
from pathlib import Path

ACTIONS = {
    "windows": ("list_windows", set()),
    "apps": ("list_apps", set()),
    "focus": ("activate_window", {"app_id","pid","window_title","wm_class"}),
    "state": ("get_app_state", {"app_id","pid","app_name_or_bundle_identifier"}),
    "click": ("click", {"x","y","app_id","pid","window_title","button","click_count","name","role"}),
    "type": ("type_text", {"text","app_id","pid","window_title","name","role","element_identifier"}),
    "key": ("press_key", {"key","app_id","pid","window_title"}),
    "scroll": ("scroll", {"direction","pages","x","y","app_id","pid","window_title"}),
    "drag": ("drag", {"start_x","start_y","end_x","end_y","app_id","pid","window_title"}),
    "screenshot": (None,set()),
    "doctor": ("doctor",set()),
}
ENV_KEYS = ("DISPLAY","WAYLAND_DISPLAY","XDG_RUNTIME_DIR","DBUS_SESSION_BUS_ADDRESS","XDG_CURRENT_DESKTOP")

def validated(action, args):
    if action not in ACTIONS or not isinstance(args,dict):raise ValueError("Unsupported desktop action")
    name,allowed=ACTIONS[action]
    if set(args)-allowed:raise ValueError("Unsupported desktop arguments")
    for k,v in args.items():
        if k in ("x","y","start_x","start_y","end_x","end_y"):
            if type(v) is not int or not 0<=v<=16384:raise ValueError("Coordinates must be capture pixels")
        elif k in ("pid","pages","click_count"):
            if type(v) is not int or not 1<=v<=1000000:raise ValueError("Invalid numeric argument")
        elif not isinstance(v,str) or not v or len(v)>(4000 if k=="text" else 512) or "\x00" in v:
            raise ValueError("Invalid text argument")
    if action in ("focus","type","key") and "window_title" in args:
        args={**args,"title":args["window_title"]}
        del args["window_title"]
    if action=="state":
        args={**args,"include_screenshot":False,"interactive_only":True,"max_nodes":150}
    if action in ("click","type","key","scroll","drag","focus"):
        args={**args,"screenshot_after":False}
    return name,args

def environment():
    import yaml
    profile=yaml.safe_load((Path.home()/".hermes-pi/config.yaml").read_text())
    config=profile["mcp_servers"]["computer-use-linux"]
    # Never export other upstream config/env credentials.
    return {**{k:v for k,v in os.environ.items() if k in ("HOME","PATH","LANG","USER","LOGNAME")},
            **{k:str(v) for k,v in config.get("env",{}).items() if k in ENV_KEYS}}

def screenshot(env):
    r=subprocess.run(["grim","-t","png","-"],env=env,capture_output=True,timeout=12,check=True)
    # Pillow is installed in Raspberry Pi OS's system Python, not our API venv.
    helper="""import sys,io,json,base64
from PIL import Image
im=Image.open(io.BytesIO(sys.stdin.buffer.read())).convert('RGB')
w,h=im.size
for bound in (1000,800,640,480,360):
 out=im.copy();out.thumbnail((bound,bound))
 for quality in (65,45,30):
  buf=io.BytesIO();out.save(buf,format='JPEG',quality=quality,optimize=True)
  if buf.tell()<=17000:
   print(json.dumps({'mime':'image/jpeg','base64':base64.b64encode(buf.getvalue()).decode(),'capture_width':w,'capture_height':h,'image_width':out.width,'image_height':out.height}));sys.exit(0)
raise SystemExit('Could not fit screenshot within task result limit')
"""
    p=subprocess.run(["/usr/bin/python3","-c",helper],input=r.stdout,capture_output=True,timeout=15,check=True)
    return json.loads(p.stdout)

async def invoke(action,args):
    name,args=validated(action,args)
    env=environment()
    if action=="screenshot":return {"ok":True,"action":action,"image":screenshot(env)}
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client
    async with stdio_client(StdioServerParameters(command="/usr/local/bin/computer-use-linux",args=["mcp"],env=env)) as (r,w):
        async with ClientSession(r,w) as s:
            await s.initialize()
            schemas={t.name:t.inputSchema for t in (await s.list_tools()).tools}
            if name not in schemas or set(args)-set(schemas[name].get("properties",{})):
                raise RuntimeError("Installed desktop backend does not support these arguments")
            result=await s.call_tool(name,args)
            content=[x.text for x in result.content if x.type=="text"]
            # Preserve structured text where possible; no truncation masquerading as complete JSON.
            text="\n".join(content)
            return {"ok":not result.isError,"action":action,"text":text[:18000],"truncated":len(text)>18000}

def main():
    try:
        if len(sys.argv)!=3 or len(sys.argv[2])>12000:raise ValueError("Usage: hermes-desktop ACTION JSON")
        result=asyncio.run(asyncio.wait_for(invoke(sys.argv[1],json.loads(sys.argv[2])),timeout=35))
        print(json.dumps(result,ensure_ascii=False))
        if not result["ok"]:raise SystemExit(1)
    except Exception as e:
        while isinstance(e,BaseExceptionGroup) and e.exceptions:
            e=e.exceptions[0]
        print(json.dumps({"ok":False,"error":str(e)[:500]}))
        raise SystemExit(1)
if __name__=="__main__":main()
