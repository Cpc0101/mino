#!/usr/bin/env python3
"""Generate a native CASE_SOURCE literal from one complete, frozen work package."""
import argparse
import hashlib
import json
from pathlib import Path
import pprint
import re


def prepare(value):
    if not isinstance(value, dict):
        raise ValueError('Work package must be an object')
    if isinstance(value.get('data'), dict):
        value = value['data']
    source = value.get('source_case') or {}
    raw = source.get('text')
    if source.get('complete') is not True or not isinstance(raw, dict) or set(raw) != {'case_id', 'preconditions', 'steps', 'expectations'}:
        raise ValueError('Complete source_case.text from the locked work package is required')
    if any(not isinstance(v, str) for v in raw.values()) or raw['case_id'] != value.get('case_id') or not raw['expectations'].strip():
        raise ValueError('Original case identity and expectations are required')
    hashed = hashlib.sha256(json.dumps(raw, ensure_ascii=False, sort_keys=True, separators=(',', ':'), allow_nan=False).encode()).hexdigest()
    if hashed != source.get('text_hash') or not re.fullmatch('[a-f0-9]{64}', source.get('content_hash', '')):
        raise ValueError('Frozen source text/content hashes are invalid')
    read_id, reference = source.get('source_read_id'), source.get('source_ref')
    if not isinstance(read_id, str) or not read_id or not isinstance(reference, str) or not reference:
        raise ValueError('Original source receipt and reference are required')
    return {'kind': 'native_snapshot', 'url': reference, 'case_id': raw['case_id'], 'source_read_id': read_id,
            'content_sha256': source['content_hash'], 'source_text': dict(raw), 'source_text_hash': hashed}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('work_package', type=Path)
    parser.add_argument('--output', type=Path)
    parser.add_argument('--format', choices=('python', 'json'), default='python')
    args = parser.parse_args()
    try:
        binding = prepare(json.loads(args.work_package.read_text(encoding='utf-8')))
        text = ('CASE_SOURCE = ' + pprint.pformat(binding, sort_dicts=False, width=100) if args.format == 'python'
                else json.dumps(binding, ensure_ascii=False, indent=2)) + '\n'
        if args.output:
            with args.output.open('x', encoding='utf-8') as stream:
                stream.write(text)
        else:
            print(text, end='')
    except (ValueError, OSError) as exc:
        parser.exit(2, str(exc) + '\n')

if __name__ == '__main__':
    main()
