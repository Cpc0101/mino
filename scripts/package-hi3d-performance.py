"""Export reviewed workspace deltas without publishing or changing installed services."""
from __future__ import annotations
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import zipfile

REPOS = {'mino': ('skills/', 'docs/hi3d-p3-', 'scripts/package-hi3d-performance.py'),
         'MinoNexus': ('mino_nexus/', 'docs/接口/协议.md', 'tools/check_batch_progress.py', 'tools/check_execution_dispatch.py'),
         'MinoScout': ('mino_scout/', 'docs/PROTOCOL.md', 'scripts/check_flow_progress.py', 'scripts/check_web_network.py'),
         'MinoWorkbench': ('src/',)}


def git(root, *args):
    return subprocess.check_output(['git', '-C', str(root), *args])


def digest(data):
    return hashlib.sha256(data).hexdigest()


def main(output):
    base = Path(__file__).resolve().parents[2]
    output = output.resolve()
    if any(output.is_relative_to(base / repo) for repo in REPOS):
        raise ValueError('output must be outside source repositories')
    output.mkdir(parents=True, exist_ok=True)
    manifest = {'kind': 'source-review-bundle-not-installable', 'published': False,
                'business_scripts_migrated': False, 'repositories': {}, 'artifacts': {}}
    for name, prefixes in REPOS.items():
        root = base / name
        tracked = [p.decode() for p in git(root, 'diff', 'HEAD', '--name-only', '-z').split(b'\0') if p]
        untracked = [p.decode() for p in git(root, 'ls-files', '--others', '--exclude-standard', '-z').split(b'\0') if p]
        selected = sorted(p for p in set(tracked + untracked) if p.startswith(prefixes))
        if any((root / p).is_symlink() for p in selected):
            raise ValueError('symlink not permitted in bundle')
        patch = git(root, 'diff', '--binary', 'HEAD', '--', *[p for p in selected if p in tracked]) if any(p in tracked for p in selected) else b''
        patch_name = name + '.patch'
        (output / patch_name).write_bytes(patch)
        manifest['artifacts'][patch_name] = digest(patch)
        zip_name = name + '-changed-files.zip'
        entries = []
        with zipfile.ZipFile(output / zip_name, 'w', zipfile.ZIP_DEFLATED) as z:
            for p in selected:
                source = root / p
                if not source.exists():
                    entries.append({'path': p, 'deleted': True}); continue
                data = source.read_bytes()
                z.writestr(p, data)
                entries.append({'path': p, 'sha256': digest(data), 'untracked': p in untracked})
        # Reopen and hash every archived file; untracked modules are explicit.
        with zipfile.ZipFile(output / zip_name) as z:
            for entry in entries:
                if not entry.get('deleted'):
                    assert digest(z.read(entry['path'])) == entry['sha256']
        manifest['artifacts'][zip_name] = digest((output / zip_name).read_bytes())
        manifest['repositories'][name] = {'base_commit': git(root, 'rev-parse', 'HEAD').decode().strip(),
            'files': entries, 'excluded_changes': sorted(set(tracked + untracked) - set(selected))}
    (output / 'manifest.json').write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + '\n')
    print(str(output / 'manifest.json'))


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--output', type=Path, required=True)
    main(parser.parse_args().output)
