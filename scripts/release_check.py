"""Regenerate release inventory bytes and match the triggering version tag."""
import os

from portable import ROOT, verify


if __name__ == '__main__':
    version = (ROOT/'VERSION').read_text(encoding='utf-8').strip()
    if os.environ.get('GITHUB_REF_NAME') != 'v' + version:
        raise SystemExit('The release tag and VERSION must match')
    verify(ROOT, tracked_only=True)
    print('Release manifest matches the version tag')
