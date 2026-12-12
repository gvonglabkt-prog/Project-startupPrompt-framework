"""从已登记的通用文本源创建独立 Project 工程。仅依赖 Python 3.10+ 标准库。"""
import argparse
from hashlib import sha256
import json
from pathlib import Path, PurePosixPath
import subprocess
import sys
import tempfile
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo


ROOT = Path(__file__).resolve().parents[1]
KIT = '01_TEMPLATES/Project启动工程/'
FILES = KIT + '母版/'
PARTS = KIT + '表格/'
GRILL = '.agents/skills/grill-me/'
BOOK = 'A_项目总控.xlsx'
CATALOG = '02_管理工具/母版清单.json'


def sources():
    """只使用中央清单中的源文件，忽略未登记的本地文件。"""
    seen = set()
    for line in (ROOT / 'MANIFEST.sha256').read_text(encoding='utf-8').splitlines():
        digest, name = line.split('  ', 1)
        if not name.startswith((FILES, PARTS, GRILL)):
            continue
        path = ROOT / name
        rel = PurePosixPath(name)
        if (rel.as_posix() != name or '..' in rel.parts or '\\' in name or ':' in name
                or path.resolve() != path or not path.is_file() or name.casefold() in seen):
            raise ValueError(f'无效文件或重名 {name}')
        seen.add(name.casefold())
        data = path.read_bytes()
        if sha256(data).hexdigest() != digest:
            raise ValueError(f'内容与发布清单不符 {name}')
        yield name, data


def assemble(stage, template):
    catalog = {}
    with ZipFile(stage / BOOK, 'x') as book:
        for name, data in sources():
            if name.startswith(PARTS):
                part = name.removeprefix(PARTS)
                if not part.endswith(('.xml', '.rels')):
                    raise ValueError(f'未知表格部件 {part}')
                book.writestr(ZipInfo(part), data, compress_type=ZIP_DEFLATED)
            else:
                rel = name.removeprefix(FILES)
                target = stage / rel
                target.parent.mkdir(parents=True, exist_ok=True)
                with target.open('xb') as f:
                    f.write(data)
                catalog[rel] = sha256(data).hexdigest()
    catalog[BOOK] = sha256((stage / BOOK).read_bytes()).hexdigest()
    for name in ('AGENTS.md', '从这里开始.html', '02_管理工具/项目.py', '02_管理工具/核对.py',
                 GRILL + 'SKILL.md', '.agents/skills/prompt-optimizer/SKILL.md'):
        if name not in catalog:
            raise ValueError(f'缺少必需文件 {name}')
    if template:
        (stage / CATALOG).write_bytes(
            (json.dumps(catalog, ensure_ascii=False, sort_keys=True, indent=2) + '\n').encode('utf-8'))
    subprocess.run([sys.executable, '-B', '-X', 'utf8', str(stage / '02_管理工具/核对.py')], check=True)


def create(destination, template=False):
    dest = Path(destination).expanduser().absolute()
    if dest.is_symlink() or dest.exists() or not dest.parent.is_dir():
        raise ValueError('目标目录须尚不存在，且父目录须存在。请勿指定现有项目。')
    dest = dest.resolve()
    if dest.is_relative_to(ROOT):
        raise ValueError('请在 AI-OS 仓库外创建独立工程。')
    with tempfile.TemporaryDirectory(dir=dest.parent, prefix='.new-project-') as scratch:
        stage = Path(scratch) / 'new'
        stage.mkdir()
        assemble(stage, template)
        if dest.exists() or dest.is_symlink():
            raise ValueError('目标目录已被占用。')
        stage.rename(dest)
    print('空白母版已创建。' if template else '独立项目已创建。', '请打开', dest / '从这里开始.html')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('destination', help='仓库外尚不存在的新目录')
    parser.add_argument('--template', action='store_true', help='附加文件校验清单，生成可重复复制的空白母版')
    args = parser.parse_args()
    try:
        create(args.destination, args.template)
    except (OSError, ValueError, subprocess.CalledProcessError) as exc:
        sys.exit(f'未创建项目。{exc}')
