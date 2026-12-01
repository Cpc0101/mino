#!/usr/bin/env python3
"""Verify or restore fixed upstream references; never install or advance versions."""
from __future__ import annotations
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import ssl
import tempfile
import urllib.request


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--restore', action='store_true', help='restore the locked bytes, not a newer upstream revision')
    args = parser.parse_args()
    references = Path(__file__).resolve().parents[1] / 'references'
    lock = json.loads((references / 'upstream.lock.json').read_text('utf-8'))
    if lock['repository'] != 'larksuite/cli' or not re.fullmatch(r'[0-9a-f]{40}', lock['commit']):
        raise ValueError('upstream_lock_invalid')
    root = references / 'upstream'
    invalid = []
    for item in lock['files']:
        if Path(item['file']).name != item['file'] or not re.fullmatch(r'[0-9a-f]{64}', item['sha256']):
            raise ValueError('upstream_lock_path_invalid')
        target = root / item['file']
        expected = f"https://raw.githubusercontent.com/{lock['repository']}/{lock['commit']}/{item['upstream_path']}"
        if item['url'] != expected or '..' in Path(item['upstream_path']).parts:
            raise ValueError('upstream_lock_url_invalid')
        present = target.is_file() and hashlib.sha256(target.read_bytes()).hexdigest() == item['sha256']
        if not present and args.restore:
            context = ssl.create_default_context()
            try:
                import certifi
                context.load_verify_locations(certifi.where())
            except ImportError:
                pass
            with urllib.request.urlopen(expected, timeout=30, context=context) as response:
                data = response.read(200001)
            if len(data) != item['bytes'] or hashlib.sha256(data).hexdigest() != item['sha256']:
                raise ValueError('upstream_content_mismatch')
            root.mkdir(parents=True, exist_ok=True)
            with tempfile.NamedTemporaryFile(dir=root, delete=False) as stream:
                stream.write(data); temporary = stream.name
            os.replace(temporary, target)
            present = True
        if not present:
            invalid.append(item['file'])
    print(json.dumps({'ok': not invalid, 'commit': lock['commit'], 'files': len(lock['files']),
                      'invalid': invalid, 'installed_or_upgraded': False}))
    return int(bool(invalid))


if __name__ == '__main__':
    raise SystemExit(main())
