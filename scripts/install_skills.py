"""Connect the canonical skill folders to an explicitly selected local host."""
import argparse
import os
import subprocess
from pathlib import Path

from portable import ROOT


HOSTS = {'codex': Path.home()/'.agents'/'skills', 'claude': Path.home()/'.claude'/'skills'}


def create_link(source, target):
    try:
        target.symlink_to(source, target_is_directory=True)
    except OSError:
        if os.name != 'nt':
            raise
        env = {**os.environ, 'AIOS_SOURCE_SKILL': str(source), 'AIOS_TARGET_SKILL': str(target)}
        subprocess.run(['powershell.exe', '-NoProfile', '-NonInteractive', '-Command',
            'New-Item -ItemType Junction -Path $env:AIOS_TARGET_SKILL -Target $env:AIOS_SOURCE_SKILL -ErrorAction Stop | Out-Null'],
            env=env, check=True, timeout=20)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--host', required=True, choices=HOSTS)
    parser.add_argument('--destination', type=Path, help='Override the host skills directory')
    parser.add_argument('--apply', action='store_true', help='Apply the displayed link plan')
    args = parser.parse_args()
    dest = (args.destination or HOSTS[args.host]).expanduser().resolve()
    source = ROOT/'.agents'/'skills'
    pairs = [(source/name, dest/name) for name in ['ai-os-kickoff', 'grill-me']]
    for src, target in pairs:
        if not (src/'SKILL.md').is_file():
            parser.error(f'Missing canonical skill: {src}')
        if (target.exists() or target.is_symlink()) and target.resolve() != src.resolve():
            parser.error(f'Existing copy requires manual comparison and backup: {target}')
        print(f'{target} -> {src}')
    if args.apply:
        dest.mkdir(parents=True, exist_ok=True)
        for src, target in pairs:
            if not target.exists():
                create_link(src, target)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
