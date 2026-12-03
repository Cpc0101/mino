from copy import deepcopy
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import unittest

SCRIPT = Path(__file__).resolve().parents[1] / 'scripts' / 'resolve_source_authority.py'
spec = importlib.util.spec_from_file_location('source_authority', SCRIPT)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
TARGET = {'app_id': 'app', 'environment': 'test', 'version': 'v1'}


def source(ident, kind, value, **changes):
    return {'id': ident, 'kind': kind, 'value': value, 'text': 'Original ' + str(value),
            'anchor': 'source:' + ident, 'revision': 'v1', 'target': deepcopy(TARGET),
            'timezone': 'Asia/Shanghai', 'confirmed': True,
            'confirmation_anchor': 'message:' + ident, **changes}


def request(*sources, **changes):
    return {'domain': 'functional', 'question': 'Which deadline?', 'target': deepcopy(TARGET),
            'timezone': 'Asia/Shanghai', 'case_ids': ['CASE-1'], 'sources': list(sources), **changes}


class SourceAuthorityTests(unittest.TestCase):
    def test_both_priority_orders_for_every_pair(self):
        for domain, order in module.PRIORITIES.items():
            for index, higher in enumerate(order):
                for lower in order[index + 1:]:
                    with self.subTest(domain=domain, higher=higher, lower=lower):
                        result = module.resolve(request(source('higher', higher, '15'),
                                                        source('lower', lower, '10'), domain=domain))
                        self.assertEqual(result['status'], 'resolved')
                        self.assertEqual(result['expected'], '15')
                        self.assertEqual(result['overridden_source_ids'], ['lower'])

    def test_unconfirmed_chat_and_missing_confirmation_do_not_override_prd(self):
        for fields in ({'confirmed': False}, {'confirmation_anchor': ''}):
            result = module.resolve(request(source('chat', 'chat', '15', **fields),
                                            source('prd', 'prd', '10')))
            self.assertEqual(result['selected_source_ids'], ['prd'])
            self.assertEqual(result['expected'], '10')
            self.assertEqual(len(result['excluded']), 1)

    def test_later_timestamp_alone_does_not_resolve_same_rank(self):
        result = module.resolve(request(source('old', 'chat', '10', timestamp='2026-12-01'),
                                        source('new', 'chat', '15', timestamp='2026-12-03')))
        self.assertEqual(result['reason'], 'requirement_conflict')
        self.assertEqual(result['execution'], 'not_performed')
        self.assertEqual(result['selected_source_ids'], [])
        self.assertEqual(result['conflicting_source_ids'], ['old', 'new'])
        self.assertNotIn('expected', result)

    def test_explicit_same_rank_replacement_resolves(self):
        result = module.resolve(request(source('old', 'chat', '10'),
            source('new', 'chat', '15', supersedes=[{'source_id': 'old', 'anchor': 'message:replace-old'}])))
        self.assertEqual(result['expected'], '15')
        self.assertEqual(result['selected_source_ids'], ['new'])
        self.assertEqual(result['overridden_source_ids'], ['old'])

    def test_lower_rank_cannot_supersede_higher(self):
        result = module.resolve(request(source('chat', 'chat', '15'), source('prd', 'prd', '10',
            supersedes=[{'source_id': 'chat', 'anchor': 'prd:later'}])))
        self.assertEqual(result['expected'], '15')

    def test_same_value_different_sources_agree(self):
        result = module.resolve(request(source('a', 'prd', {'day': 15, 'month': 12}),
                                        source('b', 'prd', {'month': 12, 'day': 15})))
        self.assertEqual(result['selected_source_ids'], ['a', 'b'])
        self.assertEqual(result['status'], 'resolved')

    def test_target_version_and_timezone_exclude_inapplicable_sources(self):
        for fields in ({'target': {**TARGET, 'version': 'v0'}}, {'timezone': 'UTC'}):
            result = module.resolve(request(source('chat', 'chat', '15', **fields),
                                            source('prd', 'prd', '10')))
            self.assertEqual(result['expected'], '10')
            self.assertEqual(result['excluded'][0]['reason'], 'target_or_timezone_mismatch')

    def test_missing_decision_blocks_only_listed_cases(self):
        result = module.resolve(request(source('prd', 'prd', None)))
        self.assertEqual(result['reason'], 'requirement_pending')
        self.assertEqual(result['case_ids'], ['CASE-1'])
        self.assertNotIn('PASS', json.dumps(result))

    def test_lower_rank_conflict_is_not_blocking(self):
        result = module.resolve(request(source('chat', 'chat', '15'), source('a', 'prd', '10'),
                                        source('b', 'prd', '20')))
        self.assertEqual(result['status'], 'resolved')
        self.assertEqual(result['expected'], '15')

    def test_missing_source_quotation_is_rejected_before_resolution(self):
        for kind in module.PRIORITIES['functional']:
            for text in ('', None):
                with self.subTest(kind=kind, text=text), self.assertRaisesRegex(ValueError, 'source.text'):
                    module.resolve(request(source('a', kind, '15', text=text)))
        data = request(source('a', 'prd', '15'))
        data['sources'][0].pop('text')
        with self.assertRaisesRegex(ValueError, 'source.text'):
            module.resolve(data)

    def test_audit_is_complete_and_input_not_mutated(self):
        data = request(source('a', 'chat', '15'), source('b', 'prd', '10'))
        original = deepcopy(data)
        result = module.resolve(data)
        self.assertEqual(data, original)
        self.assertEqual(result['sources'], original['sources'])
        result['sources'][0]['text'] = 'changed'
        self.assertEqual(data, original)

    def test_circular_replacement_remains_conflict_even_with_another_source(self):
        result = module.resolve(request(
            source('a', 'chat', '10', supersedes=[{'source_id': 'b', 'anchor': 'message:a'}]),
            source('b', 'chat', '15', supersedes=[{'source_id': 'a', 'anchor': 'message:b'}]),
            source('c', 'chat', '20')))
        self.assertEqual(result['reason'], 'requirement_conflict')

    def test_incomplete_provenance_runtime_and_mixed_domain_rejected(self):
        for data in (request(source('a', 'runtime', '15')),
                     request(source('a', 'prd', '15', anchor='')),
                     request(source('a', 'prd', '15'), domain='mixed'),
                     request(source('a', 'prd', '15'), source('a', 'prd', '10')),
                     request(source('a', 'prd', '15', supersedes=[{'source_id': 'missing', 'anchor': 'a'}]))):
            with self.subTest(data=data), self.assertRaises(ValueError):
                module.resolve(data)

    def test_cli_reads_stdin_and_reports_invalid_input_without_verdict(self):
        result = subprocess.run([sys.executable, str(SCRIPT), '-'], input=json.dumps(
            request(source('chat', 'chat', '15'), source('prd', 'prd', '10'))),
            text=True, capture_output=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout)['expected'], '15')
        for data in ('{}', '{', '[]'):
            result = subprocess.run([sys.executable, str(SCRIPT), '-'], input=data,
                                    text=True, capture_output=True)
            self.assertEqual(result.returncode, 2)
            self.assertEqual(result.stdout, '')


if __name__ == '__main__':
    unittest.main()
