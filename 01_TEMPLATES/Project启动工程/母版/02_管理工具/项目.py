"""从经过校验的母版创建独立工程。Python 3.10+，仅标准库。"""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

root = Path(__file__).resolve().parents[1]
manifest = root / '02_管理工具' / '母版清单.json'

def digest(p):
    with p.open('rb') as f:
        h = hashlib.sha256()
        for chunk in iter(lambda:f.read(1048576), b''):
            h.update(chunk)
        return h.hexdigest()

def new(dst):
    if not manifest.is_file():
        raise ValueError('请从保留母版清单的原始空白包启动。')
    dest = Path(dst).expanduser().absolute()
    if dest.exists() or dest.is_symlink() or not dest.parent.is_dir():
        raise ValueError('目标须尚不存在，并且上一级目录应存在。请勿指定已有项目。')
    dest = dest.resolve()
    if dest.is_relative_to(root):
        raise ValueError('新工程必须位于母版之外。')
    catalog = json.loads(manifest.read_text(encoding='utf8'))
    if not all(k in catalog for k in ('A_项目总控.xlsx','从这里开始.html','02_管理工具/核对.py','AGENTS.md')):
        raise ValueError('母版清单不完整。')
    with tempfile.TemporaryDirectory(dir=dest.parent,prefix='.project-copy-') as scratch:
        stage = Path(scratch) / 'new'
        stage.mkdir()
        for name, expected in catalog.items():
            rel = Path(name)
            if '..' in rel.parts or rel.is_absolute() or rel.anchor or ':' in name:
                raise ValueError('无效条目 '+name)
            src = root / rel
            if src.resolve()!=src or not src.is_file() or digest(src)!=expected:
                raise ValueError('母版文件已变更。请使用原始空白包，检查 '+name)
            p = stage / rel
            p.parent.mkdir(exist_ok=True,parents=True)
            shutil.copyfile(src,p)
            if digest(p)!=expected:
                raise ValueError('复制校验失败 '+name)
        for sub in ('openspec/changes/archive','openspec/specs'):
            (stage / sub).mkdir(exist_ok=True,parents=True)
        subprocess.run([sys.executable,'-B','-X','utf8',str(stage/'02_管理工具'/'核对.py')],check=True)
        if dest.exists() or dest.is_symlink():
            raise ValueError('目标已被占用。')
        stage.rename(dest)
    print('新工程已创建。请打开',dest/'从这里开始.html')

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('mode',choices=['new'])
    parser.add_argument('destination',help='新项目根目录，必须不存在')
    try:
        new(parser.parse_args().destination)
    except (ValueError,OSError,subprocess.CalledProcessError) as exc:
        print('未创建项目。',exc,file=sys.stderr)
        sys.exit(1)
