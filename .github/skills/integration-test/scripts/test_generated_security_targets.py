"""The diagnostic inventory is generated output; no additional requirement input is needed."""
from pathlib import Path
import copy
import json
import shutil
import sys
import tempfile
import unittest

ROOT=Path(__file__).resolve().parents[4]
sys.path.insert(0,str(ROOT/'.github'))
import dynamic_security as security
import dynamic_security_targets as target_builder

FUNCTIONAL='''# Existing requirements
同じ機能を提供する Web API

| ID | 利用者区分 | 説明 | 認証要否 |
| --- | --- | --- | --- |
| ACT-901 | 来訪者 | Anonymous | 不要 |
| ACT-902 | 管理者 | Authenticated | 要 |

| ID | 機能名 | 起動方式 | 利用者区分 |
| --- | --- | --- | --- |
| FR-901 | Browse | 画面操作 | ACT-901, ACT-902 |
| FR-902 | Internal calculation | イベント契機 | ACT-902 |
| FR-903 | Seed | 運用者による実行 | ACT-902 |
'''
UI='''# Existing screen requirements
| ID | 画面名 | 利用者区分 |
| --- | --- | --- |
| SCR-901 | List | 来訪者、管理者 |

| ID | 操作 |
| --- | --- |
| SCR-901-OP01 | Open |
'''


class GeneratedTargetsTests(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory();self.addCleanup(temp.cleanup);self.root=Path(temp.name)
        for name,text in [('functional_requirements.md',FUNCTIONAL),('ui_report_requirements.md',UI),('non_functional_requirements.md','# NFR-SC-901\n')]:
            path=self.root/'docs/requirements'/name;path.parent.mkdir(parents=True,exist_ok=True);path.write_text(text,encoding='utf-8')
        path=self.root/security.POLICY;path.parent.mkdir(parents=True);shutil.copyfile(ROOT/security.POLICY,path)

    def test_first_use_generates_reports_and_does_not_add_or_modify_requirement_files(self):
        before={p.name:p.read_bytes() for p in (self.root/'docs/requirements').iterdir()}
        policy,catalog=security.load_contract(self.root)
        self.assertTrue((self.root/target_builder.OUTPUT).exists())
        self.assertFalse((self.root/'docs/requirements/dynamic-security-targets.json').exists())
        self.assertEqual(before,{p.name:p.read_bytes() for p in (self.root/'docs/requirements').iterdir()})
        self.assertEqual({'API-FR-901','SCREEN-SCR-901'},{t['target_id'] for t in catalog['targets']})

    def test_actor_and_surface_coverage_comes_from_existing_sources(self):
        data=target_builder.derive(self.root)
        api,screen=data['targets']
        self.assertEqual(['ANONYMOUS','ADMIN'],api['required_roles'])
        self.assertEqual(['SCR-901-OP01'],screen['required_surface_ids'])
        self.assertEqual(['ANONYMOUS','ADMIN'],screen['required_roles'])

    def test_generation_is_deterministic_and_does_not_rewrite_identical_output(self):
        path=security.generate_targets(self.root);before=path.read_bytes();stamp=path.stat().st_mtime_ns
        security.generate_targets(self.root)
        self.assertEqual(before,path.read_bytes());self.assertEqual(stamp,path.stat().st_mtime_ns)

    def test_old_requirement_side_input_is_not_read(self):
        legacy=self.root/'docs/requirements/dynamic-security-targets.json';legacy.write_text('invalid obsolete input')
        security.generate_targets(self.root)
        self.assertEqual('invalid obsolete input',legacy.read_text())

    def test_locked_inventory_does_not_silently_follow_changed_requirements(self):
        security.generate_targets(self.root)
        lock=self.root/'reports/integration-test/dynamic-security/contract-lock.json';security.save(lock,{'locked':True})
        source=self.root/'docs/requirements/functional_requirements.md';source.write_text(FUNCTIONAL+'\nchanged\n',encoding='utf-8')
        with self.assertRaisesRegex(ValueError,'Frozen'):security.generate_targets(self.root)

    def test_missing_or_ambiguous_api_exposure_is_rejected(self):
        source=self.root/'docs/requirements/functional_requirements.md';source.write_text(FUNCTIONAL.replace('同じ機能を提供する Web API',''),encoding='utf-8')
        with self.assertRaises(ValueError):target_builder.derive(self.root)


if __name__=='__main__':unittest.main()
