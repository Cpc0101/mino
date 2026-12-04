"""Offline frozen work-package to Scout source binding checks."""
import copy
import hashlib
import importlib.util
import json
from pathlib import Path
import unittest

path=Path(__file__).resolve().parents[1]/'scripts'/'prepare_case_binding.py'
spec=importlib.util.spec_from_file_location('prepare_case_binding',path)
module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)

class CaseBindingTests(unittest.TestCase):
    def setUp(self):
        raw={'case_id':'C1','preconditions':'P1: 已登录','steps':'S1: 打开','expectations':'E1: 显示😀'}
        digest=hashlib.sha256(json.dumps(raw,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()).hexdigest()
        self.value={'case_id':'C1','source_case':{'complete':True,'text':raw,'text_hash':digest,
                    'content_hash':'a'*64,'source_read_id':'read-fixture','source_ref':'fixture:original'}}
    def test_exact_original(self):
        result=module.prepare(self.value)
        self.assertEqual(result['source_text'],self.value['source_case']['text'])
        self.assertEqual(result['content_sha256'],'a'*64)
        self.assertEqual(result['source_read_id'],'read-fixture')
    def test_envelope(self):
        self.assertEqual(module.prepare({'data':self.value}),module.prepare(self.value))
    def test_omitted_or_partial_source(self):
        for value in ({}, {**self.value,'source_case':{**self.value['source_case'],'complete':False}}):
            with self.assertRaises(ValueError):module.prepare(value)
    def test_reject_forged_text(self):
        value=copy.deepcopy(self.value);value['source_case']['text']['expectations']='changed'
        with self.assertRaises(ValueError):module.prepare(value)
    def test_reject_changed_case(self):
        with self.assertRaises(ValueError):module.prepare({**self.value,'case_id':'C2'})
    def test_reject_missing_identity(self):
        for key in ('source_read_id','source_ref','content_hash'):
            value=copy.deepcopy(self.value);value['source_case'].pop(key)
            with self.subTest(key=key),self.assertRaises(ValueError):module.prepare(value)

if __name__=='__main__':unittest.main()
