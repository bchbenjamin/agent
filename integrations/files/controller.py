#!/usr/bin/env python3
"""Bounded workspace file operations. No shell, hidden paths or symlink traversal."""
from __future__ import annotations
import hashlib, json, os, secrets, stat, sys
from pathlib import Path

ROOTS = {"workspace": Path.home()/"hermes-workspace",
         "infrastructure": Path.home()/"personal-ai-infrastructure"}
MAX_FILE = 1024*1024
MAX_PAGE = 10000

def parts(path):
    if not isinstance(path,str) or len(path)>1024 or "\x00" in path or path.startswith("/"):
        raise ValueError("Use a relative workspace path")
    p=path.split("/") if path else []
    if any(not x or x.startswith(".") or len(x)>255 for x in p):
        raise ValueError("Hidden paths, empty components and traversal are not allowed")
    return p

def directory(root, components):
    if root not in ROOTS:raise ValueError("Unknown workspace root")
    fd=os.open(ROOTS[root],os.O_DIRECTORY|os.O_NOFOLLOW)
    try:
        for p in components:
            child=os.open(p,os.O_DIRECTORY|os.O_NOFOLLOW,dir_fd=fd)
            os.close(fd);fd=child
        return fd
    except Exception:
        os.close(fd);raise

def read_bytes(fd,name):
    f=os.open(name,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK,dir_fd=fd)
    with os.fdopen(f,"rb") as stream:
        info=os.fstat(stream.fileno())
        if not stat.S_ISREG(info.st_mode) or info.st_size>MAX_FILE:raise ValueError("Not a bounded regular file")
        data=stream.read(MAX_FILE+1)
        if len(data)>MAX_FILE:raise ValueError("File too large")
        return data

def digest(data):return hashlib.sha256(data).hexdigest()

def save(fd,name,data,expected):
    if len(data)>MAX_FILE:raise ValueError("File too large")
    tmp=".hermes-write-"+secrets.token_hex(12)
    f=os.open(tmp,os.O_CREAT|os.O_EXCL|os.O_WRONLY|os.O_NOFOLLOW,0o600,dir_fd=fd)
    try:
        with os.fdopen(f,"wb") as stream:
            stream.write(data);stream.flush();os.fsync(stream.fileno())
        if expected is None:
            os.link(tmp,name,src_dir_fd=fd,dst_dir_fd=fd,follow_symlinks=False)
        else:
            if digest(read_bytes(fd,name))!=expected:raise ValueError("File changed; read it again")
            mode=stat.S_IMODE(os.stat(name,dir_fd=fd,follow_symlinks=False).st_mode)
            os.chmod(tmp,mode & 0o777,dir_fd=fd)
            os.replace(tmp,name,src_dir_fd=fd,dst_dir_fd=fd)
        os.fsync(fd)
    finally:
        try:os.unlink(tmp,dir_fd=fd)
        except FileNotFoundError:pass
    return {"ok":True,"sha256":digest(data),"bytes":len(data)}

def operate(action,root,path,arguments):
    if not isinstance(arguments,dict):raise ValueError("Arguments must be an object")
    allowed={"list":{"offset","limit"},"read":{"offset","limit"},"write":{"content","expected_sha256"},"edit":{"old","new","expected_sha256"},"mkdir":set()}
    if action not in allowed or set(arguments)-allowed[action]:raise ValueError("Unsupported operation or arguments")
    p=parts(path)
    if action=="list":
        fd=directory(root,p)
        try:
            offset=arguments.get("offset",0);limit=arguments.get("limit",50)
            if type(offset)is not int or type(limit)is not int or not 0<=offset<=100000 or not 1<=limit<=100:raise ValueError("Invalid page")
            entries=[]
            names=sorted(n for n in os.listdir(fd) if not n.startswith("."))
            for name in names[offset:offset+limit]:
                info=os.stat(name,dir_fd=fd,follow_symlinks=False)
                kind="directory" if stat.S_ISDIR(info.st_mode) else "file" if stat.S_ISREG(info.st_mode) else "unsupported"
                entries.append({"name":name,"kind":kind,"bytes":info.st_size})
            return {"ok":True,"entries":entries,"next_offset":offset+limit if offset+limit<len(names) else None}
        finally:os.close(fd)
    if not p:raise ValueError("File or directory path required")
    fd=directory(root,p[:-1]);name=p[-1]
    try:
        if action=="mkdir":os.mkdir(name,0o700,dir_fd=fd);return {"ok":True}
        if action=="read":
            data=read_bytes(fd,name);content=data.decode("utf-8")
            offset=arguments.get("offset",0);limit=arguments.get("limit",MAX_PAGE)
            if type(offset)is not int or type(limit)is not int or not 0<=offset<=len(content) or not 1<=limit<=MAX_PAGE:raise ValueError("Invalid page")
            # Bound JSON output even for multibyte/control characters.
            page=content[offset:offset+limit]
            while len(json.dumps(page,ensure_ascii=False).encode())>18000:page=page[:len(page)//2]
            end=offset+len(page)
            return {"ok":True,"text":page,"sha256":digest(data),"bytes":len(data),"next_offset":end if end<len(content) else None}
        expected=arguments.get("expected_sha256")
        if expected is not None and (not isinstance(expected,str) or len(expected)!=64 or any(c not in "0123456789abcdef" for c in expected)):
            raise ValueError("Invalid expected SHA-256")
        if action=="write":
            content=arguments.get("content")
            if not isinstance(content,str):raise ValueError("Text content required")
            return save(fd,name,content.encode(),expected)
        if expected is None:raise ValueError("Edit requires SHA-256 from read")
        data=read_bytes(fd,name)
        if digest(data)!=expected:raise ValueError("File changed; read it again")
        old,new=arguments.get("old"),arguments.get("new")
        if not isinstance(old,str) or not old or not isinstance(new,str):raise ValueError("Exact old and new text required")
        content=data.decode("utf-8")
        if content.count(old)!=1:raise ValueError("Expected exactly one match")
        return save(fd,name,content.replace(old,new,1).encode(),expected)
    finally:os.close(fd)

def main():
    try:
        if len(sys.argv)!=5 or len(sys.argv[4].encode())>12000:raise ValueError("Usage: hermes-files ACTION ROOT PATH JSON")
        result=operate(sys.argv[1],sys.argv[2],sys.argv[3],json.loads(sys.argv[4]))
        print(json.dumps(result,ensure_ascii=False))
    except Exception as e:
        print(json.dumps({"ok":False,"error":str(e)[:400]}))
        raise SystemExit(1)
if __name__=="__main__":main()
