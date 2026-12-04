#!/usr/bin/env python3
"""Validate an explicitly supplied machine-read source and add its canonical SHA256."""
import argparse
import hashlib
import json
from pathlib import Path


def prepare(value):
    if not isinstance(value, dict) or value.get('completeness') != 'complete':
        raise ValueError('Original source completeness must be explicitly complete')
    if not value.get('source_ref') or not value.get('source_revision'):
        raise ValueError('Original resource identity and revision are required')
    table, columns, expected = value.get('table'), value.get('columns'), value.get('expected_units')
    if not isinstance(table, list) or len(table) > 10000 or not isinstance(columns, dict) or not {'external_case_no', 'steps_raw', 'expected_raw'} <= set(columns):
        raise ValueError('Machine-read table and column mapping required')
    header = value.get('header_rows', 1)
    if type(header) is not int or not 0 <= header <= 100 or any(type(i) is not int or not 0 <= i < 256 for i in columns.values()):
        raise ValueError('Invalid source positions')
    ids = []
    for row in table[header:]:
        if not isinstance(row, list) or len(row) > 256:
            raise ValueError('Invalid original row')
        if not any(v is not None and str(v).strip() for v in row):
            continue
        index = columns['external_case_no']
        number = row[index] if index < len(row) else None
        if not isinstance(number, str) or not number or number != number.strip():
            raise ValueError('Case IDs must be exact stable original strings')
        ids.append(number)
    if len(ids) != len(set(ids)) or expected != ids:
        raise ValueError('Exact ordered original manifest does not match the table')
    blob = json.dumps(table, sort_keys=True, ensure_ascii=False, separators=(',', ':'), allow_nan=False).encode()
    return {**value, 'content_hash': hashlib.sha256(blob).hexdigest()}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path)
    parser.add_argument('--output', type=Path)
    args = parser.parse_args()
    try:
        value = prepare(json.loads(args.source.read_text()))
        content = json.dumps(value, ensure_ascii=False, indent=2) + '\n'
        if args.output:
            with args.output.open('x', encoding='utf-8') as handle:
                handle.write(content)
        else:
            print(content, end='')
    except (ValueError, OSError) as exc:
        parser.exit(2, str(exc) + '\n')


if __name__ == '__main__':
    main()
