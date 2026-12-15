"""Source-bound scope, real runner, snapshot, and failure-gate regression tests."""
from __future__ import annotations
import copy
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT / '.github'))
import execution_scope as scope
import run_scoped_tests as runner
import integration_test_snapshots as snapshots
import validate_integration_test as validator


class ScopeTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        for relative in ('.github/skills/requirements/scripts/validate_requirements_structure.py', '.github/execution_scope.py', '.github/run_scoped_tests.py'):
            target = self.root / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(ROOT / relative, target)
        requirements=self.root/'docs/requirements';requirements.mkdir(parents=True)
        (requirements/'functional_requirements.md').write_text('# Fixture\n## 4. Functional\n| ID | 機能名 |\n| --- | --- |\n| FR-910 | Read fixture |\n| FR-911 | Update fixture |\n',encoding='utf-8')
        (requirements/'non_functional_requirements.md').write_text('# Fixture\n## 4. Verification\n| ID | 要件項目 | 目標値（単位付き） | 検証方法 | 測定条件 |\n| --- | --- | --- | --- | --- |\n| NFR-TEST-901 | Timing | 1秒 | 性能テスト | fixture |\n| NFR-TEST-902 | Integrity | 整合 | 負荷テスト。同時送信の整合性 | fixture |\n| NFR-SC-903 | Authorization | deny | セキュリティテスト | fixture |\n| NFR-TEST-904 | Lint | zero | 静的解析 | fixture |\n| NFR-TEST-905 | Future | policy | 文書レビュー | 本番運用 |\n| NFR-TEST-906 | Current | policy | 文書レビュー | 検証環境 |\n',encoding='utf-8')
        scope.save(self.root/scope.POLICY_FILE,{'schema_version':1,'scope_id':'FIXTURE_FUNCTIONAL_STATIC','sources':{'functional':'docs/requirements/functional_requirements.md','non_functional':'docs/requirements/non_functional_requirements.md'},'verification_overrides':{'NFR-TEST-902':{'verification_basis':'負荷テスト。同時送信の整合性','reason':'Keep functional integrity','add_functional':True},'NFR-TEST-905':{'verification_basis':'文書レビュー','reason':'Future production document unavailable','defer_static_to_future':True}}})
        scope.save(self.root/scope.SCOPE_FILE,scope.build(self.root))
        self.original_scope_bytes=(self.root/scope.SCOPE_FILE).read_bytes()
        self.registry = scope.load(self.root)
        self.cases = []
        for requirement in self.registry['requirements']:
            for category in requirement['categories']:
                self.cases.append({'case_id': f'AI-IT-{len(self.cases)+1:03d}', 'title': 'Scope control fixture', 'origin': 'AI_GENERATED', 'generation_stage': 'INITIAL', 'requirement_id': requirement['requirement_id'], 'execution_scope': {'category': category, 'basis_requirement_id': requirement['requirement_id'], 'reason': requirement['verification_basis']}, 'execution_type': 'AUTOMATABLE', 'steps': 'Execute the assigned verification', 'expected_result': 'Real assertion passes', 'integration_point': 'API -> DB', 'test_category': 'API', 'criterion': 'api', 'coverage_key': f'COV-{len(self.cases)+1:03d}', 'related_adr': None, 'execution_conditions': ['Isolated fixture data']})
        self.plan = {'run_id': 'RUN-SCOPE-001', 'execution_scope': scope.context(self.root), 'cases': self.cases}
        self.reports = self.root / 'reports/integration-test'
        self.plan_path = self.reports / 'integration-test-plan.json'
        self.evidence_path = self.reports / 'integration-test-evidence.json'
        scope.save(self.plan_path, self.plan)

    def evidence(self, status='PASS'):
        rows = []
        for case in self.cases:
            excluded = scope.excluded(case)
            row = {key: case[key] for key in ('case_id', 'origin', 'generation_stage', 'execution_scope')}
            row.update(result='EXCLUDED' if excluded else status, executed=not excluded)
            if not excluded:
                row['junit'] = [{'classname': 'tests.test_work', 'name': 'test_target'}]
            rows.append(row)
        return {'run_id': self.plan['run_id'], 'execution_round': 1, 'execution_scope': scope.context(self.root), 'case_results': rows, 'execution_summary': scope.counts(self.cases, rows)}

    def frozen(self, status='PASS'):
        scope.freeze(self.root, self.plan)
        evidence = self.evidence(status)
        xml = '<testsuites><testsuite><testcase classname="tests.test_work" name="test_target">' + ('<failure/>' if status=='FAIL' else '') + '</testcase></testsuite></testsuites>'
        (self.reports / 'junit.xml').write_text(xml, encoding='utf-8')
        evidence.update(plan_sha256=scope.digest(self.plan_path), junit_sha256=scope.digest(self.reports/'junit.xml'))
        scope.save(self.reports/'scoped-execution.json', evidence)
        scope.save(self.evidence_path, evidence)
        return evidence

    def test_canonical_inventory_preserves_all_fr_and_nfr_aspects(self):
        self.assertEqual(8, len(self.registry['requirements']))
        self.assertEqual(2, sum(row['requirement_id'].startswith('FR-') for row in self.registry['requirements']))
        self.assertEqual([], scope.plan_errors(self.root, self.plan))
        rows = {r['requirement_id']:r for r in self.registry['requirements']}
        self.assertIn('FUNCTIONAL', rows['NFR-TEST-902']['categories'])
        self.assertIn('LOAD', rows['NFR-TEST-902']['categories'])
        self.assertEqual(['STATIC_QUALITY'], rows['NFR-TEST-904']['categories'])
        self.assertIn('FUNCTIONAL', rows['NFR-SC-903']['categories'])

    def test_missing_excluded_case_design_is_still_a_coverage_error(self):
        self.plan['cases'] = [c for c in self.cases if not scope.excluded(c)]
        self.assertTrue(any('missing case design' in e for e in scope.plan_errors(self.root,self.plan)))

    def test_fr_cannot_be_excluded_by_an_nfr_category(self):
        self.cases[0]['execution_scope']['category']='PERFORMANCE'
        self.assertTrue(scope.plan_errors(self.root,self.plan))

    def test_policy_tamper_and_requirement_source_drift_are_rejected(self):
        path=self.root/scope.SCOPE_FILE
        value=scope.read(path);value['rules']['gate_denominator']='PASS_ONLY';scope.save(path,value)
        with self.assertRaisesRegex(ValueError,'differs'): scope.load(self.root)
        path.write_bytes(self.original_scope_bytes)
        path=self.root/'docs/requirements/non_functional_requirements.md'
        path.write_text(path.read_text(encoding='utf-8')+'\nchanged\n',encoding='utf-8')
        with self.assertRaisesRegex(ValueError,'differs'): scope.load(self.root)

    def test_frozen_scope_cannot_change_or_drop_and_added_cases_need_gap_fill(self):
        scope.freeze(self.root,self.plan)
        original=copy.deepcopy(self.cases[0]['execution_scope'])
        self.cases[0]['execution_scope']['reason']='changed after results'
        self.assertTrue(scope.lock_errors(self.root,self.plan))
        self.cases[0]['execution_scope']=original
        extra=copy.deepcopy(self.cases[0]);extra['case_id']='AI-IT-999';self.cases.append(extra)
        with self.assertRaisesRegex(ValueError,'GAP_FILL'):scope.freeze(self.root,self.plan)
        extra['generation_stage']='GAP_FILL'
        scope.freeze(self.root,self.plan)
        self.assertEqual([],scope.lock_errors(self.root,self.plan))
        extra['execution_scope']['reason']='changed after added execution'
        self.assertTrue(scope.lock_errors(self.root,self.plan))

    def test_excluded_case_cannot_pass_or_carry_junit(self):
        case=next(c for c in self.cases if scope.excluded(c))
        row={'result':'PASS','executed':True,'execution_scope':case['execution_scope'],'junit':[{'classname':'x','name':'y'}]}
        self.assertGreaterEqual(len(scope.result_errors(case,row)),2)

    def test_unexecuted_target_does_not_inflate_pass_rate(self):
        evidence=self.evidence();target=next(r for r in evidence['case_results'] if r['result']=='PASS')
        target.update(result='NOT_RUN',executed=False);target.pop('junit')
        metrics=scope.counts(self.cases,evidence['case_results'])
        self.assertLess(metrics['execution_pass_rate'],100)
        self.assertEqual(len(self.cases),metrics['planned_total'])
        self.assertEqual(metrics['execution_target_total']+metrics['excluded_total'],metrics['planned_total'])
        self.assertLess(metrics['all_planned_pass_rate'],metrics['execution_pass_rate'])

    def test_zero_targets_cannot_pass(self):
        self.plan['cases']=[c for c in self.cases if scope.excluded(c)]
        self.assertTrue(any('At least one' in e for e in scope.plan_errors(self.root,self.plan)))
        self.assertIsNone(scope.counts(self.plan['cases'],[])['execution_pass_rate'])

    def test_junit_unmapped_and_excluded_execution_are_rejected(self):
        evidence=self.frozen()
        path=self.reports/'junit.xml';path.write_text(path.read_text().replace('</testsuite>','<testcase classname="excluded" name="test_perf"/></testsuite>'),encoding='utf-8')
        self.assertTrue(any('unmapped' in e for e in scope.evidence_errors(self.root,self.plan,evidence,[path])))

    def test_reported_pass_must_match_real_junit(self):
        evidence=self.frozen('FAIL')
        target=next(r for r in evidence['case_results'] if r['result']=='FAIL');target['result']='PASS'
        self.assertTrue(any('actual JUnit' in e for e in scope.evidence_errors(self.root,self.plan,evidence,[self.reports/'junit.xml'],final=False)))

    def test_stale_runner_junit_hash_is_rejected(self):
        self.frozen();path=self.reports/'junit.xml';path.write_text(path.read_text()+'\n',encoding='utf-8')
        self.assertTrue(any('hash' in e for e in scope.bundle_errors(self.root,'integration')))

    def test_round_one_failure_and_completion_keep_both_denominators(self):
        first=self.frozen('FAIL')
        start=snapshots.capture(self.reports,self.plan['run_id'],'start',self.plan_path,self.evidence_path,self.root)
        initial_bytes=start.read_bytes()
        final=self.frozen('PASS');final['execution_round']=2
        scope.save(self.reports/'scoped-execution.json',final);scope.save(self.evidence_path,final)
        snapshots.capture(self.reports,self.plan['run_id'],'completion',self.plan_path,self.evidence_path,self.root)
        self.assertEqual(initial_bytes,start.read_bytes())
        self.assertEqual([],snapshots.validate_snapshots(self.reports,self.plan,final,self.plan_path,self.evidence_path,self.root))
        index=scope.read(self.reports/snapshots.INDEX_NAME)
        self.assertEqual(0,index['comparison']['first_execution_target_pass_rate'])
        self.assertEqual(100,index['comparison']['completion_target_pass_rate'])
        self.assertLess(index['comparison']['completion_pass_rate'],100)
        self.assertEqual(['テスト項目番号','テスト項目概要','実施条件1'],list(scope.read(start)['items'][0])[:3])

    def test_scope_aware_case_validator_accepts_exclusions_but_rejects_target_failure(self):
        evidence=self.evidence()
        policy=validator.read_yaml(ROOT/'.github/skills/integration-test/policy/integration-test-policy.yaml')
        self.assertEqual([],validator.validate_case_results(evidence,{c['case_id']:c for c in self.cases},policy))
        next(r for r in evidence['case_results'] if r['result']=='PASS')['result']='FAIL'
        self.assertTrue(validator.validate_case_results(evidence,{c['case_id']:c for c in self.cases},policy))

    def test_runner_rejects_excluded_nodes_and_broad_selection_before_execution(self):
        spec={'case_nodes':{c['case_id']:['tests/test_work.py::test_target'] for c in self.cases if not scope.excluded(c)}}
        excluded=next(c for c in self.cases if scope.excluded(c));spec['case_nodes'][excluded['case_id']]=['tests/test_work.py::test_perf']
        with self.assertRaisesRegex(ValueError,'no excluded'):runner.validate_spec(self.root,self.plan,spec,'integration')
        del spec['case_nodes'][excluded['case_id']]
        spec['case_nodes'][self.cases[0]['case_id']]=['tests/']
        with self.assertRaisesRegex(ValueError,'explicit'):runner.validate_spec(self.root,self.plan,spec,'integration')

    def test_full_integration_validator_accepts_scoped_completion_and_rejects_missing_target(self):
        evidence=self.frozen('FAIL')
        snapshots.capture(self.reports,self.plan['run_id'],'start',self.plan_path,self.evidence_path,self.root)
        evidence=self.frozen();evidence['execution_round']=2
        evidence['traceability']=[{**{key:c.get(key) for key in ('case_id','origin','requirement_id','related_adr','integration_point')},'result':r['result']} for c,r in zip(self.cases,evidence['case_results'])]
        skill=ROOT/'.github/skills/integration-test'
        criteria=validator.discover_criteria(skill/'criteria','*.criterion.md')
        evidence['criteria_coverage']=[{'criterion':name,'applicable':name=='api','result':'PASS' if name=='api' else 'NOT_APPLICABLE','reason':'This control fixture only checks API integration'} for name in criteria]
        scope.save(self.evidence_path,evidence)
        snapshots.capture(self.reports,self.plan['run_id'],'completion',self.plan_path,self.evidence_path,self.root)
        policy=validator.read_yaml(skill/'policy/integration-test-policy.yaml')
        for name in policy['reports']['required']:
            path=self.reports/name
            if not path.exists():path.write_text('{}\n',encoding='utf-8')
        required=[{'coverage_id':f'RC-{i:03d}','coverage_key':c['coverage_key'],'requirement_id':c['requirement_id'],'integration_point':c['integration_point'],'test_category':c['test_category'],'criterion':c['criterion'],'expected_behavior':c['expected_result']} for i,c in enumerate(self.cases,1)]
        total=len(self.cases)
        scope.save(self.reports/'coverage-gap-report.json',{'required_coverage':required,'initial_metrics':{'required':total,'common':0,'ai_only':total,'external_only':0,'missing':0,'ai_initial_coverage_rate':100,'external_coverage_rate':None,'combined_initial_coverage_rate':100},'final_metrics':{'covered':total,'missing':0,'final_coverage_rate':100},'gaps':[]})
        scope.save(self.reports/'case-comparison.json',{'items':[{'coverage_key':c['coverage_key'],'classification':'AI_ONLY'} for c in self.cases],'summary':{'common':0,'ai_only':total,'external_only':0,'missing':0}})
        scope.save(self.reports/'error-report.json',{'errors':[],'summary':{'total_errors':0}})
        args=(skill/'policy/integration-test-policy.yaml',skill/'criteria',self.reports,self.plan_path,self.reports/'case-comparison.json',self.reports/'coverage-gap-report.json',self.evidence_path,self.reports/'error-report.json',[str(self.reports/'junit.xml')])
        errors,result=validator.validate(*args,repo_root=self.root)
        self.assertEqual([],errors)
        self.assertEqual(100,result['execution_summary']['execution_pass_rate'])
        self.assertLess(result['execution_summary']['all_planned_pass_rate'],100)
        evidence['case_results'].pop(0);scope.save(self.evidence_path,evidence)
        errors,result=validator.validate(*args,repo_root=self.root)
        self.assertEqual('FAIL',result['status'])

    def test_unit_bundle_preserves_static_and_functional_scope(self):
        unit=self.root/'reports/unit-test'
        scope.save(unit/'unit-test-plan.json',self.plan)
        scope.freeze(self.root,self.plan,'unit')
        evidence=self.evidence()
        (unit/'junit.xml').write_text('<testsuite><testcase classname="tests.test_work" name="test_target"/></testsuite>',encoding='utf-8')
        evidence.update(plan_sha256=scope.digest(unit/'unit-test-plan.json'),junit_sha256=scope.digest(unit/'junit.xml'))
        scope.save(unit/'scoped-execution.json',evidence)
        self.assertEqual([],scope.bundle_errors(self.root,'unit'))
        target=next(r for r in evidence['case_results'] if r['result']=='PASS');target.update(result='NOT_RUN',executed=False);target.pop('junit')
        evidence['execution_summary']=scope.counts(self.cases,evidence['case_results']);scope.save(unit/'scoped-execution.json',evidence)
        self.assertTrue(scope.bundle_errors(self.root,'unit'))

    def test_review_scope_guard_keeps_real_failures_and_requires_scope_identity(self):
        report_path=self.root/'review.json';scope.save(report_path,{'execution_scope':scope.context(self.root)})
        @scope.guard('quality')
        def review(repo_root,report_path):
            errors=['real static quality failure']
            return errors,{'status':'FAIL','errors':errors}
        errors,result=review(self.root,report_path)
        self.assertEqual(['real static quality failure'],errors)
        self.assertEqual('FAIL',result['status'])
        scope.save(report_path,{})
        errors,result=review(self.root,report_path)
        self.assertEqual(2,len(errors))

    def test_case_result_executed_flag_and_missing_result_are_enforced(self):
        evidence=self.frozen()
        target=next(r for r in evidence['case_results'] if r['result']=='PASS');target['executed']=False
        self.assertTrue(any('executed=true' in e for e in scope.evidence_errors(self.root,self.plan,evidence,final=False)))
        evidence['case_results'].pop()
        self.assertTrue(any('exactly one' in e for e in scope.evidence_errors(self.root,self.plan,evidence,final=False)))

    def test_recorder_freezes_scope_at_run_start(self):
        sys.path.insert(0,str(ROOT/'.github/skills/evaluation/scripts'))
        import experiment_recorder as recorder
        first=recorder.append(self.root,'RUN-001','start','RUN_STARTED',{'phase':'REQUIREMENTS'})
        self.assertEqual(scope.context(self.root),first['payload']['execution_scope'])
        (self.root/scope.SCOPE_FILE).unlink();(self.root/scope.POLICY_FILE).unlink()
        with self.assertRaisesRegex(ValueError,'scope changed'):
            recorder.append(self.root,'RUN-001','next','CHECKPOINT',{})

    def test_phase_decision_binds_scope_and_exclusion_is_not_a_retry(self):
        sys.path.insert(0,str(ROOT/'.github/skills/failure-triage/scripts'))
        import loop_control
        relative='.github/skills/failure-triage/policy/loop-policy.json'
        target=self.root/relative;target.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(ROOT/relative,target)
        checks={name:f'reports/check-{name}.json' for name in scope.read(target)['required_checks']['REQUIREMENTS']}
        for relative in checks.values():scope.save(self.root/relative,{'status':'PASS','errors':[],'execution_scope':scope.context(self.root)})
        decision=loop_control.phase_decision(self.root,'REQUIREMENTS',checks)
        self.assertEqual(scope.context(self.root),decision['execution_scope'])
        self.assertTrue(loop_control.verify_transition(self.root,'REQUIREMENTS')['quality_pass'])
        with self.assertRaisesRegex(ValueError,'not repair'):
            loop_control.record(self.root,{'classification':'EXECUTION_EXCLUDED'})

    def test_trace_views_separate_case_design_from_excluded_execution(self):
        from types import SimpleNamespace
        sys.path.insert(0,str(ROOT/'.github/skills/traceability-audit/scripts'))
        import trace_check
        fake=SimpleNamespace(root=self.root,tests=lambda:[],workflow_unresolved=[],source_snapshot=lambda:{},elements={},sources=[],expected_fr=[],excluded_fr=[],plan=[],scope='INTEGRATION_TEST')
        def row(identifier):
            return {'要件ID':identifier,'要件名':'Control fixture','単体テスト':[],'結合テスト':[],'コード':[],'リンク':'なし','テスト':'なし'}
        rows=trace_check.Auditor.check_rows(fake,[row('NFR-TEST-901'),row('NFR-TEST-902')])
        self.assertEqual('実施対象外',rows[0]['合否'])
        self.assertEqual('本実験では未検証',rows[0]['判定'])
        self.assertNotEqual('実施対象外',rows[1]['合否'])
        mapped=trace_check.Auditor.trace_map(fake)
        self.assertEqual(scope.context(self.root),mapped['execution_scope'])
        self.assertEqual(len(self.cases),len(mapped['integration_case_design_scope']))

    def test_framework_is_disabled_without_project_policy_or_registry(self):
        (self.root/scope.SCOPE_FILE).unlink();(self.root/scope.POLICY_FILE).unlink()
        self.assertFalse(scope.enabled(self.root))
        self.assertIsNone(scope.context(self.root))
        self.assertEqual([],scope.plan_errors(self.root,{'cases':[]}))

    def test_registry_requires_project_policy_and_policy_alone_requires_build(self):
        (self.root/scope.POLICY_FILE).unlink()
        with self.assertRaises(OSError):scope.load(self.root)
        scope.save(self.root/scope.POLICY_FILE,{'schema_version':1,'scope_id':'OTHER_PROJECT','sources':{'functional':'docs/requirements/functional_requirements.md','non_functional':'docs/requirements/non_functional_requirements.md'},'verification_overrides':{}})
        (self.root/scope.SCOPE_FILE).unlink()
        self.assertTrue(scope.enabled(self.root))
        with self.assertRaises(OSError):scope.context(self.root)
        scope.save(self.root/scope.SCOPE_FILE,scope.build(self.root))
        self.assertEqual('OTHER_PROJECT',scope.context(self.root)['scope_id'])

    def test_project_specific_ids_do_not_change_generic_classification(self):
        self.assertEqual(['LOAD'],scope.categories('NFR-OTHER-777','負荷テスト',{}))
        self.assertEqual(['STATIC_QUALITY'],scope.categories('NFR-OTHER-778','文書レビュー',{'測定条件':'本番運用'}))
        self.assertEqual(['FUNCTIONAL'],scope.categories('FR-999','性能テスト',{}))

    def test_override_cannot_be_reused_with_another_verification_clause(self):
        policy=scope.project_policy(self.root)
        policy['verification_overrides']['NFR-TEST-902']['verification_basis']='other source'
        scope.save(self.root/scope.POLICY_FILE,policy)
        with self.assertRaisesRegex(ValueError,'differs from the source'):scope.build(self.root)

    def test_unknown_requirement_and_unsafe_source_policy_are_rejected(self):
        policy=scope.project_policy(self.root)
        policy['verification_overrides']['NFR-MISSING-999']=policy['verification_overrides']['NFR-TEST-902']
        scope.save(self.root/scope.POLICY_FILE,policy)
        with self.assertRaisesRegex(ValueError,'nonexistent'):scope.build(self.root)
        policy['verification_overrides'].pop('NFR-MISSING-999');policy['sources']['functional']='../outside.md';scope.save(self.root/scope.POLICY_FILE,policy)
        with self.assertRaisesRegex(ValueError,'inside'):scope.build(self.root)

    def test_static_deferral_does_not_hide_functional_security(self):
        override={'verification_basis':'セキュリティテスト','reason':'Cannot defer a functional check','defer_static_to_future':True}
        with self.assertRaisesRegex(ValueError,'no static'):scope.categories('NFR-SC-990','セキュリティテスト',{'測定条件':'本番'},override)
        override={'verification_basis':'文書レビュー','reason':'No future environment dependency','defer_static_to_future':True}
        with self.assertRaisesRegex(ValueError,'lacks source basis'):scope.categories('NFR-TEST-990','文書レビュー',{'測定条件':'current code'},override)

    def test_real_runner_does_not_execute_excluded_tests_and_static_failure_is_fail(self):
        app=self.root/'app';(app/'tests').mkdir(parents=True)
        (app/'tests/test_work.py').write_text('def test_target():\n    assert 2 + 2 == 4\n\ndef test_perf():\n    raise RuntimeError("EXCLUDED TEST RAN")\n',encoding='utf-8')
        static=next(c for c in self.cases if c['execution_scope']['category']=='STATIC_QUALITY')
        spec={'execution_round':1,'case_nodes':{c['case_id']:['tests/test_work.py::test_target'] for c in self.cases if not scope.excluded(c) and c!=static},'case_checks':{static['case_id']:[[sys.executable,'-c','raise SystemExit(9)']]}}
        spec_path=self.reports/'scoped-command-spec.json';scope.save(spec_path,spec)
        command=[sys.executable,'-X','utf8',str(self.root/'.github/run_scoped_tests.py'),'--repo-root',str(self.root),'--kind','integration','--spec',str(spec_path)]
        result=subprocess.run(command,capture_output=True,env={**os.environ,'PYTEST_DISABLE_PLUGIN_AUTOLOAD':'1'})
        self.assertEqual(1,result.returncode,result.stdout+result.stderr)
        evidence=scope.read(self.reports/'scoped-execution.json')
        self.assertEqual('FAIL',next(r for r in evidence['case_results'] if r['case_id']==static['case_id'])['result'])
        self.assertNotIn('test_perf',(self.reports/'junit.xml').read_text(encoding='utf-8'))
        self.assertEqual([],scope.bundle_errors(self.root,'integration',final=False))
        spec['execution_round']=2;spec['case_checks'][static['case_id']]=[[sys.executable,'-c','raise SystemExit(0)']];scope.save(spec_path,spec)
        result=subprocess.run(command,capture_output=True,env={**os.environ,'PYTEST_DISABLE_PLUGIN_AUTOLOAD':'1'})
        self.assertEqual(0,result.returncode,result.stdout+result.stderr)
        self.assertEqual([],scope.bundle_errors(self.root,'integration'))


if __name__=='__main__':unittest.main()
