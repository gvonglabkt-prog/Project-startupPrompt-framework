"""只读清点项目的 03_原始素材。按文件内容对照总表中的 SHA-256。"""
import hashlib
import json
import os
from pathlib import Path
import re
import sys
from 核对 import ROOT, MAT, read_xlsx
from zipfile import BadZipFile
from xml.etree import ElementTree

def linked(p):
    return p.is_symlink() or getattr(p.lstat(),'st_file_attributes',0)&0x400

def digest(path):
    h=hashlib.sha256()
    before=path.stat()
    with path.open('rb') as f:
        for b in iter(lambda:f.read(1048576),b''):
            h.update(b)
    after=path.stat()
    if (before.st_size,before.st_mtime_ns)!=(after.st_size,after.st_mtime_ns):
        raise ValueError('文件读取中发生变化，请重新核对')
    return after.st_size,h.hexdigest()

def fail(e):
    raise e

def scan():
    base=ROOT/'03_原始素材'
    if linked(base) or not base.is_dir():
        raise ValueError('素材根不是本地普通目录')
    rows=read_xlsx().get(MAT,[])
    if not any(n==6 and row.get('E',('',))[0]=='路径' and row.get('G',('',))[0]=='版本或摘要' for n,row in rows):
        raise ValueError('请先核对素材表结构')
    registered={}
    for n,row in rows:
        if n<7 or row.get('H',('',))[0]=='已替代':continue
        rel=row.get('E',('',))[0].replace(chr(92),'/').removeprefix('./')
        if rel.startswith(base.name+'/'):
            registered.setdefault(rel,[]).append((row.get('B',('',))[0],row.get('G',('',))[0]))
    report=[]
    matched=set()
    for d,dirs,names in os.walk(base,followlinks=False,onerror=fail):
        parent=Path(d)
        for sub in list(dirs):
            if linked(parent/sub):
                dirs.remove(sub)
                report.append(dict(路径=(parent/sub).relative_to(ROOT).as_posix(),核对='跳过链接目录'))
        for name in sorted(names):
            path=parent/name
            rel=path.relative_to(ROOT).as_posix()
            if path==base/'README.md' or name.startswith('~$'):continue
            if linked(path) or not path.is_file():
                report.append(dict(路径=rel,核对='跳过链接或特殊文件'))
                continue
            size,sha=digest(path)
            matched.add(rel)
            for key,mark in registered.get(rel,[('', '')]):
                known=re.fullmatch(r'(?:sha-?256[:： ]+)?([0-9a-f]{64})',mark,re.I)
                status=('未登记' if rel not in registered else '待核对版本' if not known else '摘要一致' if known[1].lower()==sha else '内容变化')
                report.append(dict(素材ID=key,路径=rel,字节=size,SHA256=sha,核对=status))
    for rel in sorted(registered.keys()-matched):
        for key,_ in registered[rel]:
            report.append(dict(素材ID=key,路径=rel,核对='未找到或未读取'))
    return report

if __name__=='__main__':
    try:
        print(json.dumps(scan(),ensure_ascii=False,indent=2))
    except (OSError,BadZipFile,ElementTree.ParseError,ValueError) as exc:
        print('清点未完成',exc,file=sys.stderr)
        sys.exit(1)
