"""Inventory and SHA-256 verification for the central release tree."""
import argparse
import hashlib
import json
import re
import subprocess
from pathlib import Path, PurePosixPath


ROOT = Path(__file__).resolve().parents[1]
MANIFEST = 'MANIFEST.sha256'
TOP_LEVEL = {'.agents', '.github', '00_GLOBAL', '01_TEMPLATES', '02_AGENTS', '03_QA',
             '04_WORKFLOWS', '05_PROJECT_ADAPTERS', 'docs', 'scripts'}
ROOT_FILES = {'.gitignore', '.gitattributes', 'AGENTS.md', 'CLAUDE.md', 'README.md',
              'CONTRIBUTING.md', 'VERSION', '开工prompt.txt', MANIFEST}
EXAMPLE = 'local/machine.example.yaml'
PRIVATE_NAMES = {'evidence', 'tasks', '.tmp', '__pycache__', 'private', 'sensitive', 'credentials'}
PATTERNS = {
    'drive path': re.compile(r'(?i)(?<![\w])(?:[a-z]):[/\\]'),
    'machine home': re.compile(r'(?i)/(?:users|home)/[^\s/<>()\[\]`]+'),
    'internal knowledge URL': re.compile(r'(?i)(?:app[.]notion[.]com|notion[.]so)/'),
    'private network endpoint': re.compile(r'(?i)https?://(?:10\.\d+\.\d+\.\d+|192\.168\.\d+\.\d+|172\.(?:1[6-9]|2\d|3[01])\.\d+\.\d+)(?:[:/\s]|$)'),
    'private key or token': re.compile(r'-----BEGIN (?:[A-Z]+ )*PRIVATE KEY-----|\b(?:gh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{30,}|AKIA[A-Z0-9]{16}|sk-[A-Za-z0-9_-]{25,})\b'),
}


def git(root, *args):
    p = subprocess.run(['git', '-C', str(root), *args], capture_output=True, timeout=90)
    if p.returncode:
        raise ValueError(f'Git {args[0]} failed ({p.returncode}); check repository and permissions')
    return p.stdout


def permitted(rel):
    path = PurePosixPath(rel)
    return (bool(path.parts) and not path.is_absolute() and path.as_posix() == rel
            and '..' not in path.parts and '\\' not in rel and ':' not in rel
            and not any(part in PRIVATE_NAMES for part in path.parts)
            and (rel == EXAMPLE or (len(path.parts) == 1 and rel in ROOT_FILES)
                 or (len(path.parts) > 1 and path.parts[0] in TOP_LEVEL)))


def entries(root=ROOT, tracked_only=False):
    args = ['ls-files', '-z', '--cached']
    if not tracked_only:
        args += ['--others', '--exclude-standard']
    names = sorted(set(git(root, *args).decode('utf-8').split('\0')) - {''})
    case_keys = set()
    for rel in names:
        if not permitted(rel) or any(ord(c) < 32 for c in rel):
            raise ValueError(f'File outside release inventory: {rel}')
        if rel.casefold() in case_keys:
            raise ValueError(f'Nonportable filename collision: {rel}')
        case_keys.add(rel.casefold())
        path = root / rel
        if not path.is_file() or path.is_symlink() or not path.resolve().is_relative_to(root.resolve()):
            raise ValueError(f'Release entry must be a regular local file: {rel}')
    return names


def lint(root=ROOT, tracked_only=False):
    findings = []
    patterns = dict(PATTERNS)
    terms_file = root / 'local' / 'private_terms.json'
    if terms_file.is_file():
        terms = json.loads(terms_file.read_text(encoding='utf-8'))
        if not isinstance(terms, list) or not all(isinstance(term, str) and term for term in terms):
            raise ValueError('Invalid machine-local list of unpublished identifiers')
        if terms:
            patterns['machine-specific identifier'] = re.compile('|'.join(map(re.escape, terms)), re.I)
    for rel in entries(root, tracked_only):
        try:
            text = (root / rel).read_text(encoding='utf-8')
        except UnicodeError:
            findings.append(f'{rel}: release files must be UTF-8 text')
            continue
        for number, line in enumerate(text.splitlines(), 1):
            for label, pattern in patterns.items():
                if pattern.search(line):
                    findings.append(f'{rel}:{number}: {label}')
    return findings


def manifest(root=ROOT, tracked_only=False):
    rows = []
    for rel in entries(root, tracked_only):
        if rel != MANIFEST:
            checksum = hashlib.sha256((root / rel).read_bytes()).hexdigest()
            rows.append(f'{checksum}  {rel}\n')
    return ''.join(rows).encode('utf-8')


def verify(root=ROOT, tracked_only=False):
    target = root / MANIFEST
    if not target.is_file() or target.read_bytes() != manifest(root, tracked_only):
        raise ValueError('Release manifest mismatch, missing paths or changed bytes')


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('operation', choices=['lint', 'generate', 'verify'])
    args = ap.parse_args()
    try:
        problems = lint()
        if problems:
            raise ValueError('\n'.join(problems))
        if args.operation == 'generate':
            (ROOT / MANIFEST).write_bytes(manifest())
        elif args.operation == 'verify':
            verify()
        print(f'{args.operation}: {len(entries())} release files, no findings')
    except (ValueError, OSError, subprocess.SubprocessError) as exc:
        print(str(exc))
        return 1
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
