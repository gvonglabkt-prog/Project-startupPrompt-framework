"""Fetch and verify an explicit release before fast-forwarding a pinned client."""
import argparse
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

from portable import ROOT, entries, git, lint, verify
from validate_os import overlay_findings


def text(root, *args):
    return git(root, *args).decode('utf-8').strip()


def commit(root, ref):
    return text(root, 'rev-parse', '--verify', ref + '^{commit}')


def release_check(path, *arguments):
    completed = subprocess.run([sys.executable, '-X', 'utf8', *arguments], cwd=path, timeout=120)
    if completed.returncode:
        raise ValueError(f'Release check failed ({completed.returncode}): {arguments[0]}')


def sync(root, version):
    if not re.fullmatch(r'v(?:0|[1-9]\d*)\.(?:0|[1-9]\d*)\.(?:0|[1-9]\d*)', version):
        raise ValueError('Pass an explicit version tag such as v1.0.0')
    if Path(text(root, 'rev-parse', '--show-toplevel')).resolve() != root:
        raise ValueError('AI_OS_ROOT must point to the Git checkout root')
    if subprocess.run(['git', '-C', str(root), 'symbolic-ref', '-q', 'HEAD'], capture_output=True).returncode == 0:
        raise ValueError('Client HEAD must be detached at a release tag')
    if not any(re.fullmatch(r'v\d+\.\d+\.\d+', t) for t in text(root, 'tag', '--points-at', 'HEAD').splitlines()):
        raise ValueError('Client HEAD is not pinned to a release tag')
    if text(root, 'status', '--porcelain=v1', '--untracked-files=all'):
        raise ValueError('Clean the central checkout first; keep client files under local/')
    verify(root, tracked_only=True)
    original = commit(root, 'HEAD')
    ref = 'refs/tags/' + version
    git(root, 'fetch', '--tags', 'origin')
    proposed = commit(root, ref)
    remote_tag = text(root, 'ls-remote', '--exit-code', '--refs', 'origin', ref).split()
    if len(remote_tag) != 2 or remote_tag[1] != ref or remote_tag[0] != text(root, 'rev-parse', '--verify', ref):
        raise ValueError('Target tag does not match the tag currently advertised by origin')
    git(root, 'merge-base', '--is-ancestor', original, proposed)
    with tempfile.TemporaryDirectory(prefix='ai-os-verify-') as td:
        trial = Path(td) / 'candidate'
        git(root, 'clone', '--no-hardlinks', '--no-checkout', '--', str(root), str(trial))
        tree = git(trial, 'ls-tree', '-rz', proposed).decode('utf-8').split('\0')
        if any(not item.startswith('100644 blob ') and not item.startswith('100755 blob ') for item in tree if item):
            raise ValueError('Target release contains nonregular Git entries')
        git(trial, 'checkout', '--detach', proposed)
        findings = lint(trial, tracked_only=True)
        if findings:
            raise ValueError('\n'.join(findings))
        verify(trial, tracked_only=True)
        pending, _ = overlay_findings(trial, root, entries(trial, tracked_only=True))
        if pending:
            raise ValueError('Review the machine overlay whitelist before upgrading: ' + '; '.join(pending))
        if (trial / 'VERSION').read_text(encoding='utf-8').strip() != version[1:]:
            raise ValueError('VERSION does not match the selected tag')
        release_check(trial, 'scripts/validate_os.py')
        release_check(trial, 'scripts/test_task.py')
    if commit(root, 'HEAD') != original or text(root, 'status', '--porcelain=v1', '--untracked-files=all'):
        raise ValueError('Client changed during verification')
    git(root, 'merge', '--ff-only', '--no-overwrite-ignore', '--no-edit', proposed)
    verify(root, tracked_only=True)
    print(f'Pinned {version} at {proposed}')


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--to', required=True)
    args = ap.parse_args()
    try:
        root = Path(os.environ.get('AI_OS_ROOT', str(ROOT))).expanduser().resolve()
        sync(root, args.to)
    except (ValueError, OSError, subprocess.SubprocessError) as exc:
        print(f'Upgrade stopped: {exc}', file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
