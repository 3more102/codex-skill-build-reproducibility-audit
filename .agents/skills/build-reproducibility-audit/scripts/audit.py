#!/usr/bin/env python3
"""Read-only bounded comparison of two explicitly admitted artifact trees (Linux/POSIX)."""
import argparse
import hashlib
import json
import os
import stat
import sys

class Invalid(Exception):
    pass

def canonical(obj):
    return json.dumps(obj,sort_keys=True,ensure_ascii=True,separators=(",",":")).encode("utf-8")

def identity(s):
    # Used for change detection, not equivalence.
    return (s.st_dev,s.st_ino,s.st_mode,s.st_size,s.st_mtime_ns,s.st_ctime_ns)

def open_root(path):
    path=os.path.abspath(path)
    flags=os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW|os.O_CLOEXEC
    fd=os.open("/",flags)
    try:
        for part in path.split("/")[1:]:
            if not part:
                continue
            newfd=os.open(part,flags,dir_fd=fd)
            os.close(fd)
            fd=newfd
        return path,fd
    except BaseException:
        os.close(fd)
        raise

def scan(root_fd,max_entries,max_bytes,max_depth):
    entries={}
    regular_files=0
    total_bytes=0
    root_device=os.fstat(root_fd).st_dev
    visited=0
    def verify(s0,s1,label):
        if identity(s0)!=identity(s1):
            raise Invalid(f"changed during scan: {label}")
    def walk(dir_fd,prefix,depth):
        nonlocal visited,total_bytes,regular_files
        dir_before=os.fstat(dir_fd)
        if dir_before.st_dev!=root_device:
            raise Invalid(f"filesystem boundary: {prefix or '.'}")
        with os.scandir(dir_fd) as iterator:
            names=[]
            for entry in iterator:
                visited+=1
                if visited>max_entries:
                    raise Invalid("entry limit exceeded")
                names.append(entry.name)
        for name in sorted(names):
            label=f"{prefix}/{name}" if prefix else name
            if depth+1>max_depth:
                raise Invalid(f"depth limit exceeded: {label}")
            before=os.stat(name,dir_fd=dir_fd,follow_symlinks=False)
            if before.st_dev!=root_device:
                raise Invalid(f"filesystem boundary: {label}")
            mode=format(stat.S_IMODE(before.st_mode),"04o")
            if stat.S_ISDIR(before.st_mode):
                child=os.open(name,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW|os.O_CLOEXEC,dir_fd=dir_fd)
                try:
                    verify(before,os.fstat(child),label)
                    entries[label]={"type":"directory","mode":mode}
                    walk(child,label,depth+1)
                    verify(before,os.fstat(child),label)
                finally:
                    os.close(child)
            elif stat.S_ISREG(before.st_mode):
                if before.st_size>max_bytes-total_bytes:
                    raise Invalid(f"byte limit exceeded: {label}")
                # Nonblocking prevents a raced replacement with a FIFO from hanging.
                child=os.open(name,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK|os.O_CLOEXEC,dir_fd=dir_fd)
                try:
                    opened=os.fstat(child)
                    verify(before,opened,label)
                    h=hashlib.sha256()
                    read=0
                    while True:
                        data=os.read(child,min(1024*1024,before.st_size-read+1))
                        if not data:
                            break
                        read+=len(data)
                        if read>before.st_size:
                            raise Invalid(f"file grew during scan: {label}")
                        h.update(data)
                    if read!=before.st_size:
                        raise Invalid(f"file truncated during scan: {label}")
                    verify(before,os.fstat(child),label)
                    entries[label]={"type":"file","mode":mode,"size":read,"sha256":h.hexdigest()}
                    total_bytes+=read
                    regular_files+=1
                finally:
                    os.close(child)
            else:
                raise Invalid(f"unsupported non-regular entry: {label}")
            verify(before,os.stat(name,dir_fd=dir_fd,follow_symlinks=False),label)
        verify(dir_before,os.fstat(dir_fd),prefix or ".")
    walk(root_fd,"",0)
    return {"manifest_sha256":hashlib.sha256(canonical(entries)).hexdigest(),
            "regular_files":regular_files,"entry_count":visited,"total_bytes":total_bytes,
            "entries":entries}

def compare(left,right):
    lentries=left["entries"]
    rentries=right["entries"]
    missing=sorted(lentries.keys()-rentries.keys())
    extra=sorted(rentries.keys()-lentries.keys())
    changed=[]
    for path in sorted(lentries.keys()&rentries.keys()):
        a,b=lentries[path],rentries[path]
        fields=sorted(k for k in a.keys()|b.keys() if a.get(k)!=b.get(k))
        if fields:
            changed.append({"path":path,"fields":fields})
    if not missing and not extra and not changed and not left["regular_files"]:
        raise Invalid("no regular artifacts in matching trees")
    return {"status":"DIFFERENT" if missing or extra or changed else "MATCH",
        "baseline":left,"candidate":right,"missing":missing,"extra":extra,"changed":changed,
        "limitation":"Observed file bytes, modes and directory entries only; not authenticated source provenance or an atomic snapshot."}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("baseline")
    p.add_argument("candidate")
    p.add_argument("--max-entries",type=int,default=10000)
    p.add_argument("--max-bytes",type=int,default=134217728)
    p.add_argument("--max-depth",type=int,default=20)
    a=p.parse_args()
    fds=[]
    try:
        if sys.platform!="linux":
            raise Invalid("this implementation requires Linux descriptor-relative operations")
        if not 1<=a.max_entries<=100000 or not 1<=a.max_bytes<=1073741824 or not 1<=a.max_depth<=50:
            raise Invalid("limits must be positive; maxima entries=100000 bytes=1073741824 depth=50")
        lp,lfd=open_root(a.baseline)
        fds.append(lfd)
        rp,rfd=open_root(a.candidate)
        fds.append(rfd)
        if os.path.commonpath((lp,rp)) in (lp,rp):
            raise Invalid("artifact roots must be distinct and non-overlapping")
        li,ri=os.fstat(lfd),os.fstat(rfd)
        if (li.st_dev,li.st_ino)==(ri.st_dev,ri.st_ino):
            raise Invalid("artifact roots refer to the same directory")
        left=scan(lfd,a.max_entries,a.max_bytes,a.max_depth)
        right=scan(rfd,a.max_entries,a.max_bytes,a.max_depth)
        # Reopen original path bindings in case a root moved or was replaced.
        for path,initial in ((lp,li),(rp,ri)):
            _,fd=open_root(path)
            fds.append(fd)
            if identity(initial)!=identity(os.fstat(fd)):
                raise Invalid("artifact root changed during comparison")
        result=compare(left,right)
    except (OSError,Invalid,ValueError) as exc:
        # OSError can contain an absolute user path: return errno and general diagnosis instead.
        reason=f"filesystem operation failed (errno {exc.errno})" if isinstance(exc,OSError) else str(exc)
        print(json.dumps({"status":"INVALID","reason":reason},sort_keys=True))
        return 2
    finally:
        for fd in fds:
            os.close(fd)
    print(json.dumps(result,sort_keys=True,ensure_ascii=True,indent=2))
    return 0 if result["status"]=="MATCH" else 1

if __name__=="__main__":
    sys.exit(main())
