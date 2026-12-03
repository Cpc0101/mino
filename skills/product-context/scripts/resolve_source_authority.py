#!/usr/bin/env python3
"""Resolve reviewed, source-backed decisions; never infer semantics or test verdicts."""
from __future__ import annotations

import argparse
from copy import deepcopy
import json
from pathlib import Path
import sys

PRIORITIES = {
    'functional': ('chat', 'prd', 'technical', 'figma', 'test_case'),
    'ui': ('chat', 'figma', 'prd', 'technical', 'test_case'),
}


def _text(value, field):
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f'{field} must be a nonempty string')
    return value


def resolve(request: dict) -> dict:
    """Return a decision audit for one question and its explicitly affected cases."""
    domain = request.get('domain')
    if domain not in PRIORITIES:
        raise ValueError('domain must be functional or ui; split mixed questions')
    _text(request.get('question'), 'question')
    target = request.get('target')
    if not isinstance(target, dict) or not target:
        raise ValueError('target must identify the applicable version/environment/surface')
    timezone = request.get('timezone')
    if timezone is not None:
        _text(timezone, 'timezone')
    cases = request.get('case_ids')
    if not isinstance(cases, list) or not cases or len(set(cases)) != len(cases):
        raise ValueError('case_ids must be a nonempty unique list of affected cases')
    for case in cases:
        _text(case, 'case_id')
    sources = request.get('sources')
    if not isinstance(sources, list):
        raise ValueError('sources must be a list')
    ids, eligible, excluded = set(), [], []
    for source in sources:
        if not isinstance(source, dict):
            raise ValueError('source must be an object')
        ident = _text(source.get('id'), 'source.id')
        if ident in ids:
            raise ValueError('source IDs must be unique')
        ids.add(ident)
        for field in ('anchor', 'revision', 'text'):
            _text(source.get(field), 'source.' + field)
        if source.get('kind') not in PRIORITIES[domain]:
            raise ValueError('source.kind is not an authority source; runtime/code are observations')
        if not isinstance(source.get('target'), dict) or not source['target']:
            raise ValueError('source.target is required')
        reason = None
        if source['target'] != target or source.get('timezone') != timezone:
            reason = 'target_or_timezone_mismatch'
        elif source['kind'] == 'chat' and source.get('confirmed') is not True:
            reason = 'chat_not_confirmed'
        elif source['kind'] == 'chat' and not (isinstance(source.get('confirmation_anchor'), str)
                                              and source['confirmation_anchor'].strip()):
            reason = 'chat_confirmation_evidence_missing'
        elif source.get('value') is None:
            reason = 'no_explicit_decision'
        else:
            json.dumps(source['value'], sort_keys=True, ensure_ascii=False, allow_nan=False)
        if reason:
            excluded.append({'id': ident, 'reason': reason})
        else:
            eligible.append(source)
    result = {key: deepcopy(request.get(key)) for key in ('domain', 'question', 'target', 'timezone', 'case_ids')}
    result.update(policy='source-authority-v1', sources=deepcopy(sources), excluded=excluded)
    if not eligible:
        return {**result, 'status': 'blocked', 'reason': 'requirement_pending',
                'execution': 'not_performed', 'selected_source_ids': [], 'overridden_source_ids': []}
    rank = {kind: index for index, kind in enumerate(PRIORITIES[domain])}
    best = min(rank[source['kind']] for source in eligible)
    top = [source for source in eligible if rank[source['kind']] == best]
    top_ids = {source['id'] for source in top}
    replaced, edges = set(), {}
    for source in top:
        replacements = source.get('supersedes', [])
        if not isinstance(replacements, list):
            raise ValueError('supersedes must list source_id and the explicit replacement anchor')
        for replacement in replacements:
            if not isinstance(replacement, dict):
                raise ValueError('supersedes entry must be an object')
            prior = _text(replacement.get('source_id'), 'supersedes.source_id')
            _text(replacement.get('anchor'), 'supersedes.anchor')
            if prior not in ids or prior == source['id']:
                raise ValueError('supersedes must reference a different known source')
            if prior in top_ids:
                replaced.add(prior)
                edges.setdefault(source['id'], set()).add(prior)
    remaining = [source for source in top if source['id'] not in replaced]
    indegrees = {node: 0 for node in top_ids}
    for priors in edges.values():
        for prior in priors:
            indegrees[prior] += 1
    ready, visited = [node for node, degree in indegrees.items() if degree == 0], 0
    while ready:
        node = ready.pop()
        visited += 1
        for prior in edges.get(node, ()):
            indegrees[prior] -= 1
            if indegrees[prior] == 0:
                ready.append(prior)
    # Cyclic replacements do not establish an active authority order.
    if not remaining or visited != len(top_ids):
        remaining = top
    values = {json.dumps(source['value'], sort_keys=True, ensure_ascii=False, allow_nan=False)
              for source in remaining}
    selected = [source['id'] for source in remaining]
    overridden = [source['id'] for source in eligible if source['id'] not in selected]
    if len(values) != 1:
        return {**result, 'status': 'blocked', 'reason': 'requirement_conflict',
                'execution': 'not_performed', 'selected_source_ids': [],
                'conflicting_source_ids': selected, 'overridden_source_ids': overridden}
    return {**result, 'status': 'resolved', 'reason': 'highest_applicable_explicit_authority',
            'expected': deepcopy(remaining[0]['value']), 'selected_source_ids': selected,
            'overridden_source_ids': overridden}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('input', help='Reviewed JSON decision file, or - for stdin')
    args = parser.parse_args()
    try:
        raw = sys.stdin.read() if args.input == '-' else Path(args.input).read_text(encoding='utf-8')
        request = json.loads(raw)
        if not isinstance(request, dict):
            raise ValueError('request must be an object')
        print(json.dumps(resolve(request), ensure_ascii=False, indent=2, allow_nan=False))
    except (ValueError, TypeError, OSError) as exc:
        parser.exit(2, f'Invalid decision input: {exc}\n')


if __name__ == '__main__':
    main()
