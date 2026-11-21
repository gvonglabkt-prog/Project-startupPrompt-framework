"""Validate the central release inventory, links, ignore rules and optional local overlays."""
import hashlib
import json
import re
import sys
from pathlib import Path
from urllib.parse import unquote

from portable import ROOT, entries, git, lint


REQUIRED = ['AGENTS.md', 'CLAUDE.md', 'README.md', 'VERSION', 'local/machine.example.yaml',
            '.github/CODEOWNERS', 'docs/CLIENT_SETUP.md', 'scripts/task.py', 'scripts/sync.py',
            '.agents/skills/grill-me/SKILL.md', '.agents/skills/ai-os-kickoff/SKILL.md',
            'scripts/init_project.py']
for folder, words in {
    '00_GLOBAL': 'AI_MANUAL USER_PROFILE AI_RULES AI_TOOLS_MAP PROJECT_MAP PROJECT_REGISTRY CHANGELOG LESSONS_GLOBAL',
    '01_TEMPLATES': 'TASK_CONTRACT PLAN ACCEPTANCE REVIEW REPORT STUDY_NOTE DECISION_RECORD LESSON_RECORD OS_METRICS',
    '02_AGENTS': 'PLANNER RESEARCHER EXECUTOR TESTER REVIEWER',
    '03_QA': 'QA_LOOP SCORING_RUBRIC EVIDENCE_STANDARD LESSONS_GLOBAL',
    '04_WORKFLOWS': 'START_HERE SOFTWARE_CHANGE RESEARCH LEARNING PROJECT_REVIEW',
    '05_PROJECT_ADAPTERS': 'README PROJECT_KIT',
}.items():
    REQUIRED.extend(f'{folder}/{name}.md' for name in words.split())
LINK = re.compile(r'!?\[[^\]]*\]\((<[^>]+>|[^\s)]+)(?:\s+"[^"]*")?\)')


def file_sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def link_findings(root, files):
    problems, markdown_count, links = [], 0, 0
    allowed = set(files)
    for rel in files:
        p = root / rel
        if p.suffix.lower() != '.md':
            continue
        markdown_count += 1
        body = p.read_text(encoding='utf-8')
        if not body.strip() or '\ufffd' in body:
            problems.append(f'empty or invalid text: {rel}')
        if rel != 'CLAUDE.md' and not re.search(r'^#\s+\S', body, re.M):
            problems.append(f'missing title: {rel}')
        fence = None
        for line in body.splitlines():
            match = re.match(r'^\s*(`{3,}|~{3,})', line)
            if match:
                mark = match.group(1)
                if fence is None:
                    fence = mark
                elif fence[0] == mark[0] and len(mark) >= len(fence):
                    fence = None
                continue
            if fence:
                continue
            for match in LINK.finditer(line):
                target = unquote(match.group(1).strip('<>')).split('#', 1)[0]
                if not target or target.startswith(('http://', 'https://', 'mailto:')):
                    continue
                links += 1
                dest = (p.parent / target).resolve()
                if Path(target).is_absolute() or not dest.is_relative_to(root):
                    problems.append(f'non-relative link: {rel}: {target}')
                elif dest.is_file():
                    if dest.relative_to(root).as_posix() not in allowed:
                        problems.append(f'link to unpublished file: {rel}: {target}')
                elif not dest.is_dir() or not any(n.startswith(dest.relative_to(root).as_posix() + '/') for n in allowed):
                    problems.append(f'broken link: {rel}: {target}')
        if fence:
            problems.append(f'unclosed fence: {rel}')
    return problems, markdown_count, links


def compare(root, overlay, whitelist, files):
    """Require an explanation bound to both hashes for every differing common file."""
    findings = []
    common = {rel for rel in files if (overlay / rel).is_file()}
    differences = {rel for rel in common if file_sha(root / rel) != file_sha(overlay / rel)}
    if differences != set(whitelist):
        findings.extend(f'unlisted overlay difference: {p}' for p in sorted(differences - set(whitelist)))
        findings.extend(f'stale overlay exception: {p}' for p in sorted(set(whitelist) - differences))
    for rel in sorted(differences.intersection(whitelist)):
        entry = whitelist[rel]
        actual = (file_sha(root / rel), file_sha(overlay / rel))
        if (not entry.get('reason', '').strip()
                or (entry.get('central_sha256'), entry.get('overlay_sha256')) != actual):
            findings.append(f'overlay exception does not match current hashes or lacks reason: {rel}')
    return findings, len(common), len(differences)


def overlay_findings(tree, host_root, files):
    """Compare a release tree against this client's private project overlays."""
    overlay = host_root/'local'/'overrides.json'
    findings, stats = [], []
    if overlay.exists():
        record = json.loads(overlay.read_text(encoding='utf-8'))
        for project in record['projects']:
            location = (host_root / project['root']).resolve()
            if not location.is_dir():
                findings.append('configured project overlay is unavailable')
                continue
            p, count, diff = compare(tree, location, project['exceptions'], files)
            findings.extend(p)
            stats.append({'common_files': count, 'explained_differences': diff})
    return findings, stats


def ignored(root, path):
    import subprocess
    return subprocess.run(['git', '-C', str(root), 'check-ignore', '--no-index', '--', path],
                          capture_output=True, timeout=20).returncode == 0


def main():
    out = {'root': str(ROOT), 'findings': [], 'required_count': len(REQUIRED)}
    findings = out['findings']
    try:
        files = entries()
        findings.extend(lint())
        findings.extend(f'missing release file: {rel}' for rel in REQUIRED if rel not in files)
        p, markdown_count, links = link_findings(ROOT, files)
        findings.extend(p)
        out.update(markdown_count=markdown_count, checked_local_links=links, release_files=len(files))
        if (ROOT/'CLAUDE.md').read_text(encoding='utf-8').splitlines()[0] != '@AGENTS.md':
            findings.append('CLAUDE.md must import AGENTS.md on its first line')
        if len((ROOT/'AGENTS.md').read_text(encoding='utf-8').splitlines()) > 200:
            findings.append('AGENTS.md exceeds 200 lines')
        ids = re.findall(r'^\| (R\d\d) \|', (ROOT/'00_GLOBAL/AI_RULES.md').read_text(encoding='utf-8'), re.M)
        if ids != [f'R{n:02}' for n in range(1,16)]:
            findings.append('Rule ID sequence must be R01 to R15')
        top = git(ROOT, 'rev-parse', '--show-toplevel').decode('utf-8').strip()
        if Path(top).resolve() != ROOT:
            findings.append('Git root is not current OS root')
        samples = ['.env', '.env.production', 'private/patient.csv', 'secrets/api-token.json',
                   'models/model.safetensors', 'data/export.sql', 'checkpoints/a.pt', 'tasks/demo/evidence/screen.png',
                   'key.pem', 'credentials/service.json', 'node_modules/a/index.js', '__pycache__/a.pyc',
                   'local/machine.yaml', 'local/lessons.md', 'local/tasks/example/task.json', 'local/archive/record.md',
                   '06_PROJECT_OS/project/README.md']
        out['ignore_samples'] = {rel: ignored(ROOT, rel) for rel in samples}
        findings.extend(f'not ignored: {rel}' for rel, status in out['ignore_samples'].items() if not status)
        if ignored(ROOT, 'local/machine.example.yaml'):
            findings.append('machine example must be publishable')
        p, summaries = overlay_findings(ROOT, ROOT, files)
        findings.extend(p)
        if summaries:
            out['overlays'] = summaries
        else:
            out['overlay_status'] = 'no machine-local overlay configured'
    except (ValueError, OSError, KeyError, TypeError, IndexError) as exc:
        findings.append(str(exc))
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 1 if findings else 0


if __name__ == '__main__':
    raise SystemExit(main())
