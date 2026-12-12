"""Exercise two isolated Git clients and their local overlays against fixture releases."""
import base64
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from xml.etree import ElementTree
from zipfile import ZipFile

from portable import MANIFEST, ROOT, entries, git, manifest, verify
from validate_os import compare


def syspython(root, *args, expected=0):
    run = subprocess.run([sys.executable, '-X', 'utf8', *args], cwd=root,
                         env={**os.environ, 'AI_OS_ROOT': str(root)},
                         capture_output=True, encoding='utf-8', timeout=240)
    if run.returncode != expected:
        raise AssertionError(f'{args}: expected {expected}, got {run.returncode}\n{run.stdout}\n{run.stderr}')
    return run.stdout + run.stderr


def commit_fixture(repo, tag, parent=None):
    git(repo, 'add', '--all')
    tree = git(repo, 'write-tree').decode().strip()
    args = ['-c', 'user.name=AI-OS fixture', '-c', 'user.email=fixture@example.invalid', 'commit-tree', tree]
    if parent:
        args += ['-p', parent]
    tip = git(repo, *args, '-m', f'Isolated release fixture {tag}').decode().strip()
    git(repo, 'update-ref', 'refs/heads/main', tip)
    git(repo, 'tag', tag, tip)
    return tip


def snapshot(path):
    return {item.relative_to(path).as_posix(): hashlib.sha256(item.read_bytes()).hexdigest()
            for item in path.rglob('*') if item.is_file()}


def fixture_releases(base):
    remote = base/'origin-fixture'
    remote.mkdir()
    git(remote, 'init', '-q', '-b', 'main')
    for name in entries():
        target = remote/name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(ROOT/name,target)
    (remote/'VERSION').write_bytes(b'1.0.0\n')
    (remote/MANIFEST).write_bytes(manifest(remote))
    first = commit_fixture(remote, 'v1.0.0')
    clients = []
    for n in (1,2):
        client=base/f'client-{n}'
        git(base, 'clone', '--no-local', '--no-checkout', str(remote), str(client))
        git(client, 'switch', '--detach', 'v1.0.0')
        verify(client, tracked_only=True)
        assert json.loads(syspython(client, 'scripts/validate_os.py'))['findings'] == []
        overlay = client/'local'
        (overlay/'machine.yaml').write_text(f'client: {n}\n', encoding='utf-8')
        (overlay/'lessons.md').write_text(f'fixture learning {n}\n', encoding='utf-8')
        clients.append((client, snapshot(overlay)))
    assert (clients[0][0]/MANIFEST).read_bytes() == (clients[1][0]/MANIFEST).read_bytes()
    (remote/'VERSION').write_bytes(b'1.0.1\n')
    (remote/MANIFEST).write_bytes(manifest(remote))
    second = commit_fixture(remote, 'v1.0.1', first)
    pinned, _ = clients[0]
    shared = base/'project-binding'
    shared.mkdir()
    (shared/'VERSION').write_bytes(b'project pin\n')
    rule = {'central_sha256': hashlib.sha256(b'1.0.0\n').hexdigest(),
            'overlay_sha256': hashlib.sha256(b'project pin\n').hexdigest(), 'reason': 'old fixture pin'}
    config = {'projects': [{'root': str(shared), 'exceptions': {'VERSION': rule}}]}
    override = pinned/'local'/'overrides.json'
    override.write_text(json.dumps(config),encoding='utf-8')
    out = syspython(pinned, 'scripts/sync.py', '--to', 'v1.0.1', expected=1)
    assert 'Review the machine overlay whitelist' in out
    assert git(pinned, 'rev-parse', 'HEAD').decode().strip() == first
    rule['central_sha256'] = hashlib.sha256(b'1.0.1\n').hexdigest()
    override.write_text(json.dumps(config),encoding='utf-8')
    clients[0] = (pinned, snapshot(pinned/'local'))
    for client, local_before in clients:
        out = syspython(client, 'scripts/sync.py', '--to', 'v1.0.1')
        assert 'Pinned v1.0.1' in out
        assert git(client, 'rev-parse', 'HEAD').decode().strip() == second
        assert snapshot(client/'local') == local_before
    assert (clients[0][0]/MANIFEST).read_bytes() == (clients[1][0]/MANIFEST).read_bytes()
    manifest_hash = hashlib.sha256((clients[0][0]/MANIFEST).read_bytes()).hexdigest()
    (remote/'VERSION').write_bytes(b'1.0.2\n')
    commit_fixture(remote, 'v1.0.2', second)
    actual = clients[0][0]
    out = syspython(actual, 'scripts/sync.py', '--to', 'v1.0.2', expected=1)
    assert 'manifest mismatch' in out and git(actual, 'rev-parse', 'HEAD').decode().strip() == second
    assert snapshot(actual/'local') == clients[0][1]
    return {'clients': 2, 'tag': 'v1.0.1', 'manifest_sha256': manifest_hash,
            'bad_manifest_rejected': True, 'local_overlays_preserved': True,
            'stale_overlay_rejected_before_switch': True}


def overlay_regression(base):
    shared, project = base/'shared', base/'project'
    shared.mkdir()
    project.mkdir()
    (shared/'AGENTS.md').write_bytes(b'a')
    (project/'AGENTS.md').write_bytes(b'b')
    rows = ['AGENTS.md']
    assert compare(shared,project,{},rows)[0]
    allowed = {'AGENTS.md': {'reason': 'fixture', 'central_sha256': hashlib.sha256(b'a').hexdigest(),
                             'overlay_sha256': hashlib.sha256(b'b').hexdigest()}}
    assert compare(shared,project,allowed,rows) == ([],1,1)
    (project/'AGENTS.md').write_bytes(b'c')
    assert compare(shared,project,allowed,rows)[0]


def project_regression(base):
    """Exercise both project creation paths on a clean checkout."""
    client = base / 'client-1'
    template, direct, copy = base / '母版', base / '直接新建', base / '复制 空白项目'
    syspython(client, 'scripts/new_project.py', '--template', str(template))
    syspython(client, 'scripts/new_project.py', str(direct))
    log = syspython(template, '02_管理工具/项目.py', 'new', str(copy))
    assert '业务记录 0 条' in log and '新工程已创建' in log
    assert snapshot(direct) == snapshot(copy)
    assert not (direct / '02_管理工具/母版清单.json').exists()
    for folder in ('agentOutput_Codex', 'agentOutput_WorkBuddy', 'openspec/specs'):
        assert (direct / folder).is_dir()
    for skill in ('grill-me', 'prompt-optimizer'):
        assert (direct / '.agents/skills' / skill / 'SKILL.md').is_file()
    html = (direct / '从这里开始.html').read_text(encoding='utf-8')
    script, = re.findall(r'<script>(.*?)</script>', html, re.S)
    digest = base64.b64encode(hashlib.sha256(script.encode()).digest()).decode()
    assert f"'sha256-{digest}'" in html
    with ZipFile(direct / 'A_项目总控.xlsx') as book:
        assert book.testzip() is None
        assert len(ElementTree.fromstring(book.read('xl/workbook.xml')).findall('.//{*}sheet')) == 13
        for name in book.namelist():
            xml = ElementTree.fromstring(book.read(name))
            if name.endswith('.rels'):
                for rel in xml:
                    if rel.get('TargetMode') == 'External':
                        target = rel.attrib['Target']
                        assert rel.attrib['Type'].endswith('/hyperlink')
                        if not target.startswith('https://github.com/'):
                            path = (direct / target).resolve()
                            assert path.is_relative_to(direct.resolve()) and path.exists(), target
    assert '业务记录 0 条' in syspython(direct, '02_管理工具/核对.py')
    syspython(copy, '02_管理工具/核对.py', '--final', expected=1)
    before = snapshot(direct)
    syspython(client, 'scripts/new_project.py', str(direct), expected=1)
    syspython(client, 'scripts/new_project.py', str(client / 'nested'), expected=1)
    assert not (client / 'nested').exists() and snapshot(direct) == before
    (template / 'AGENTS.md').write_bytes(b'changed')
    syspython(template, '02_管理工具/项目.py', 'new', str(base / 'invalid'), expected=1)
    assert not (base / 'invalid').exists()


if __name__ == '__main__':
    with tempfile.TemporaryDirectory(prefix='ai-os-fixture-') as folder:
        base = Path(folder)
        result = fixture_releases(base)
        overlay_regression(base)
        project_regression(base)
        print(json.dumps({**result, 'overlay_whitelist_regression': 'pass', 'project_starter': 'pass'}))
