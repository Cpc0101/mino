"""Offline source delivery contracts; no provider invocation."""
import copy
import hashlib
import importlib.util
import json
import unittest
from pathlib import Path

path = Path(__file__).resolve().parents[1] / 'scripts' / 'prepare_delivery.py'
spec = importlib.util.spec_from_file_location('prepare_delivery', path)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


class DeliveryTests(unittest.TestCase):
    def setUp(self):
        self.value = {'completeness': 'complete', 'source_ref': 'fixture:sheet', 'source_revision': 'r1',
                      'table': [['id', 'title', 'steps', 'expected'], ['C2', '中文😀', '操作', '显示'], ['C1', '第二例', '执行', '结果']],
                      'columns': {'external_case_no': 0, 'name': 1, 'steps_raw': 2, 'expected_raw': 3},
                      'expected_units': ['C2', 'C1'], 'header_rows': 1}

    def test_order_and_unicode_hash(self):
        output = module.prepare(self.value)
        blob = json.dumps(self.value['table'], ensure_ascii=False, sort_keys=True, separators=(',', ':')).encode('utf-8')
        self.assertEqual(output['content_hash'], hashlib.sha256(blob).hexdigest())
        self.assertEqual(output['expected_units'], ['C2', 'C1'])
        self.assertNotIn('content_hash', self.value)

    def test_reject_unverified_completeness(self):
        for state in ('unknown', 'partial', None):
            with self.subTest(state=state), self.assertRaises(ValueError):
                module.prepare({**self.value, 'completeness': state})

    def test_reject_missing_revision(self):
        with self.assertRaises(ValueError):
            module.prepare({**self.value, 'source_revision': ''})

    def test_reject_subset_or_sorted_manifest(self):
        for units in (['C2'], ['C1', 'C2']):
            with self.subTest(units=units), self.assertRaises(ValueError):
                module.prepare({**self.value, 'expected_units': units})

    def test_reject_duplicate_ids(self):
        value = copy.deepcopy(self.value)
        value['table'][2][0] = 'C2'
        value['expected_units'] = ['C2', 'C2']
        with self.assertRaises(ValueError):
            module.prepare(value)

    def test_reject_non_text_and_trimmed_ids(self):
        for number in (2, ' C2', 'C2 ', ''):
            value = copy.deepcopy(self.value)
            value['table'][1][0] = number
            with self.subTest(number=number), self.assertRaises(ValueError):
                module.prepare(value)

    def test_ignore_blank_original_rows(self):
        value = copy.deepcopy(self.value)
        value['table'].insert(2, ['', None, '', ''])
        self.assertEqual(module.prepare(value)['expected_units'], ['C2', 'C1'])

    def test_reject_invalid_mapping(self):
        with self.assertRaises(ValueError):
            module.prepare({**self.value, 'columns': {'external_case_no': True}})


if __name__ == '__main__':
    unittest.main()
