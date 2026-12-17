"""Actual-run, no-false-reuse, dependency-boundary and mechanical/semantic separation tests."""
from pathlib import Path
from datetime import datetime, timezone
import copy
import importlib.util
import json
import os
import py_compile
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT / '.github'))
import test_foundation as foundation
import evidence_tools
import test_support
import execution_scope as scope


class FoundationTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        for name in ('test_foundation.py','test_support.py','test-foundation-policy.json','evidence_tools.py','execution_scope.py','run_scoped_tests.py'):
            path=self.root/'.github'/name;path.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(ROOT/'.github'/name,path)
        parser='skills/requirements/scripts/validate_requirements_structure.py'
        path=self.root/'.github'/parser;path.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(ROOT/'.github'/parser,path)
        self.write('docs/requirements/functional_requirements.md','# Fixture\n## 4. Functions\n| ID | 機能名 |\n| --- | --- |\n| FR-901 | Control |\n')
        self.write('docs/requirements/non_functional_requirements.md','# Fixture\n## 4. Verification\n| ID | 要件項目 | 目標値（単位付き） | 検証方法 | 測定条件 |\n| --- | --- | --- | --- | --- |\n| NFR-TEST-901 | Lint | zero | 静的解析 | isolated fixture |\n')
        scope.save(self.root/scope.POLICY_FILE,{'schema_version':1,'scope_id':'FOUNDATION_CONTROL','sources':{'functional':'docs/requirements/functional_requirements.md','non_functional':'docs/requirements/non_functional_requirements.md'},'verification_overrides':{}})
        scope.save(self.root/scope.SCOPE_FILE,scope.build(self.root))
        self.write('app/value.py','VALUE = 1\n')
        self.write('app/tests/adapter.py','''import sys,os,json
from pathlib import Path
assert sys.argv[1] in ('prepare','preflight')
if sys.argv[1]=='preflight':
    assert Path('app/seed.json').is_file()
    kind=os.environ['SDLC_TEST_KIND']
    p=Path('.test-private/preflight/'+kind+'.json');p.parent.mkdir(parents=True,exist_ok=True)
    p.write_text(json.dumps({'run_id':os.environ['SDLC_RUN_ID'],'kind':kind,'status':'PASS',
                           'checks':[{'name':'control-fixture-definition-exists','result':'PASS'}],
                           'runtime_identity':{'python':sys.executable,'fixture':'control'}}),encoding='utf-8')
''')
        self.write('app/seed.json','{"fixture":"definition"}\n')
        self.counter=self.root/'.test-private/artifacts/executions.txt'
        self.write('app/tests/unit/test_control.py','''# trace: FR-901
from pathlib import Path
import os
def test_control(sdlc_test_support):
    p=Path(os.environ['CONTROL_COUNTER']);p.parent.mkdir(parents=True,exist_ok=True)
    p.write_text(str(int(p.read_text())+1) if p.exists() else '1')
    assert sdlc_test_support.fixture_rng(2).randint(1,10) == 1
''')
        self.write('app/tests/integration/test_other.py','# trace: FR-901\ndef test_other():\n    assert 1 == 1\n')
        config={'adapter_sources':['app/tests/adapter.py'],'fixture_inputs':['app/seed.json'],
                'prepare_command':[sys.executable,'app/tests/adapter.py','prepare'],
                'preflight_command':[sys.executable,'app/tests/adapter.py','preflight'],
                'preflight_evidence':'.test-private/preflight/unit.json'}
        integration=copy.deepcopy(config);integration['preflight_evidence']='.test-private/preflight/integration.json'
        foundation.write_json(self.root/'.test-private/runtime.json',{'schema_version':1,'isolation':'ISOLATED_TEST_ONLY','roles':{'unit':config,'integration':integration}})
        self.plan={'run_id':'RUN-FOUNDATION-001','execution_scope':scope.context(self.root),'cases':[
            {'case_id':'UT-901','origin':'AI_GENERATED','generation_stage':'INITIAL','title':'Control assertion',
             'requirement_id':'FR-901','related_adr':None,'integration_point':'fixture','test_category':'API','criterion':'api',
             'coverage_key':'CONTROL-FR','execution_conditions':['Isolated control fixture'], 'steps':'Run assertion',
             'expected_result':'Control assertion succeeds','execution_type':'AUTOMATABLE',
             'execution_scope':{'category':'FUNCTIONAL','basis_requirement_id':'FR-901','reason':'Control'}},
            {'case_id':'UT-902','origin':'AI_GENERATED','generation_stage':'INITIAL','title':'Control static check',
             'requirement_id':'NFR-TEST-901','related_adr':None,'integration_point':'fixture','test_category':'STATIC','criterion':'api',
             'coverage_key':'CONTROL-STATIC','execution_conditions':['Isolated control fixture'], 'steps':'Run static command',
             'expected_result':'Command exits zero','execution_type':'AUTOMATABLE',
             'execution_scope':{'category':'STATIC_QUALITY','basis_requirement_id':'NFR-TEST-901','reason':'静的解析'}}]}
        self.folder=self.root/'reports/unit-test'
        foundation.write_json(self.folder/'unit-test-plan.json',self.plan)
        self.spec={'execution_round':1,'plan':'reports/unit-test/unit-test-plan.json','working_directory':'app',
                   'environment':{'CONTROL_COUNTER':str(self.counter)},
                   'case_nodes':{'UT-901':['tests/unit/test_control.py::test_control']},
                   'case_checks':{'UT-902':[[sys.executable,'-c','assert True']]}}

    def write(self,relative,text):
        p=self.root/relative;p.parent.mkdir(parents=True,exist_ok=True);p.write_text(text,encoding='utf-8');return p

    def run_round(self, number=1, verify=False, expect=0):
        self.spec['execution_round']=number
        self.spec['verify_unchanged']=verify
        path=self.folder/'scoped-command-spec.json';foundation.write_json(path,self.spec)
        result=subprocess.run([sys.executable,str(self.root/'.github/run_scoped_tests.py'),'--repo-root',str(self.root),'--kind','unit','--spec',str(path)],cwd=self.root,capture_output=True)
        self.assertEqual(expect,result.returncode,(result.stdout+result.stderr).decode(errors='replace')[-5000:])
        path=self.folder/'scoped-execution.json'
        return foundation.read(path) if path.exists() else None

    def test_real_execution_then_verification_does_not_rerun_pytest(self):
        first=self.run_round()
        self.assertTrue(first['test_foundation']['pytest_executed'])
        self.assertEqual('1',self.counter.read_text())
        second=self.run_round(2,True)
        self.assertFalse(second['test_foundation']['pytest_executed'])
        self.assertEqual('REUSED_VERIFIED',second['case_results'][0]['result_source'])
        self.assertEqual('1',self.counter.read_text())
        self.assertEqual([],foundation.receipt_errors(self.root,'unit',second))

    def test_other_suite_change_preserves_pytest_but_requires_fresh_static_check(self):
        self.run_round()
        self.write('app/tests/integration/test_other.py','# trace: FR-901\ndef test_other():\n    assert True\n')
        assessment=foundation.assess(self.root,'unit')
        self.assertEqual('VALID',assessment['pytest'])
        self.assertEqual('VERIFY_UNCHANGED',assessment['action'])
        self.run_round(2,True)
        self.assertEqual('1',self.counter.read_text())

    def test_production_change_forces_new_test_execution(self):
        self.run_round()
        self.write('app/value.py','VALUE = 2\n')
        result=self.run_round(2,True)
        self.assertEqual('EXECUTED',result['test_foundation']['result_source'])
        self.assertEqual('2',self.counter.read_text())

    def test_own_test_logic_change_forces_new_execution(self):
        self.run_round()
        p=self.root/'app/tests/unit/test_control.py';p.write_text(p.read_text()+'\n# changed non-trace source\n',encoding='utf-8')
        self.run_round(2,True)
        self.assertEqual('2',self.counter.read_text())

    def test_own_trace_comments_are_conservatively_bound_including_source_introspection(self):
        p=self.root/'app/tests/unit/example.py'
        p.write_text('# trace: FR-001\ntext = "# trace: keep this"\n',encoding='utf-8')
        original=foundation.execution_hash(p,True)
        p.write_text('# trace: FR-002\n# trace: FR-003\ntext = "# trace: keep this"\n',encoding='utf-8')
        self.assertNotEqual(original,foundation.execution_hash(p,True))
        p.write_text('# trace: FR-002\ntext = "# trace: different"\n',encoding='utf-8')
        self.assertNotEqual(original,foundation.execution_hash(p,True))

    def test_shared_fixture_and_environment_changes_invalidate(self):
        before=foundation.inputs(self.root,'unit')
        self.write('app/tests/conftest.py','SHARED = 1\n')
        self.assertNotEqual(before['runtime_sha256'],foundation.inputs(self.root,'unit')['runtime_sha256'])
        before=foundation.inputs(self.root,'unit')
        self.spec['environment']['EXTRA_CONTROL']='changed'
        foundation.write_json(self.folder/'scoped-command-spec.json',self.spec)
        self.assertNotEqual(before['runtime_sha256'],foundation.inputs(self.root,'unit')['runtime_sha256'])

    def test_added_and_deleted_files_are_detected(self):
        before=foundation.inputs(self.root,'unit')
        path=self.write('app/new.py','NEW = True\n')
        after=foundation.inputs(self.root,'unit')
        self.assertNotEqual(before['runtime_sha256'],after['runtime_sha256'])
        path.unlink()
        self.assertEqual(before['runtime_sha256'],foundation.inputs(self.root,'unit')['runtime_sha256'])

    def test_failed_preflight_cannot_reuse_old_pass(self):
        self.run_round()
        self.write('app/tests/adapter.py','raise SystemExit(1)\n')
        self.run_round(2,True,expect=1)
        self.assertFalse((self.folder/'scoped-execution.json').exists())

    def test_flaky_suspicion_disables_reuse(self):
        self.run_round();self.spec['suspected_flaky']=True
        self.run_round(2,True)
        self.assertEqual('2',self.counter.read_text())

    def test_observed_cross_suite_dependency_is_bound(self):
        path=self.write('app/tests/integration/data.json','{"value":1}\n')
        before=foundation.inputs(self.root,'unit',['app/tests/integration/data.json'])
        path.write_text('{"value":2}\n')
        after=foundation.inputs(self.root,'unit',['app/tests/integration/data.json'])
        self.assertNotEqual(before['runtime_sha256'],after['runtime_sha256'])

    def test_mechanical_assembly_preserves_analysis_and_cannot_override_facts(self):
        result=self.run_round()
        source=self.root/'reports/unit-test/unit-test-analysis.json'
        analysis={'mechanical_basis':{'run_id':result['run_id'],'execution_round':1,'runner_sha256':foundation.digest(self.folder/'scoped-execution.json')},
                  'criteria_coverage':[{'criterion':'control','result':'FAIL','reason':'Agent judgment remains unchanged'}]}
        foundation.write_json(source,analysis)
        output=evidence_tools.assemble(self.root,'unit',source)
        report=foundation.read(output)
        self.assertEqual('FAIL',report['criteria_coverage'][0]['result'])
        self.assertEqual([],evidence_tools.report_errors(self.root,'unit',report))
        analysis['execution_summary']={'execution_pass_rate':0};foundation.write_json(source,analysis)
        with self.assertRaises(ValueError):evidence_tools.assemble(self.root,'unit',source)

    def test_stale_analysis_is_rejected(self):
        self.run_round()
        path=self.write('reports/unit-test/analysis.json','{"mechanical_basis":{}}')
        with self.assertRaises(ValueError):evidence_tools.assemble(self.root,'unit',path)

    def test_packet_includes_full_sources_and_rejects_post_review_changes(self):
        ref=evidence_tools.packet(self.root,'UNIT_TEST',self.plan['run_id'])
        packet=foundation.read(self.root/ref['path'])
        self.assertIn('app/tests/integration/test_other.py',packet['files'])
        self.assertEqual([],evidence_tools.packet_errors(self.root,ref))
        self.assertEqual(ref,evidence_tools.packet(self.root,'UNIT_TEST',self.plan['run_id']))
        self.write('app/value.py','VALUE = 99\n')
        self.assertTrue(evidence_tools.packet_errors(self.root,ref))

    def test_unit_runtime_does_not_require_future_integration_adapter(self):
        path=self.root/'.test-private/runtime.json';value=foundation.read(path)
        value['roles']['integration']={'state':'PENDING'};foundation.write_json(path,value)
        self.assertTrue(foundation.load_runtime(self.root,required=True,kind='unit'))
        with self.assertRaises(ValueError):foundation.load_runtime(self.root,required=True,kind='integration')

    def test_failed_pytest_is_never_reused(self):
        p=self.root/'app/tests/unit/test_control.py';p.write_text(p.read_text().replace('== 1','== 999'),encoding='utf-8')
        self.run_round(expect=1)
        result=self.run_round(2,True,expect=1)
        self.assertTrue(result['test_foundation']['pytest_executed'])
        self.assertEqual('2',self.counter.read_text())

    def test_plan_change_forces_execution_and_current_source_cannot_be_post_stamped(self):
        first=self.run_round()
        self.plan['cases'][0]['execution_conditions'].append('new explicit fixture condition')
        foundation.write_json(self.folder/'unit-test-plan.json',self.plan)
        self.assertTrue(foundation.receipt_errors(self.root,'unit',first))

    def test_observer_tracks_cached_python_source_and_in_repo_data(self):
        source=self.write('app/tests/integration/cross_helper.py','VALUE = 1\n')
        py_compile.compile(str(source),doraise=True)
        observer=foundation.ReadObserver(self.root)
        observer.start()
        try:
            spec=importlib.util.spec_from_file_location('cross_helper_control',source)
            module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
        finally:observer.stop()
        self.assertIn('app/tests/integration/cross_helper.py',observer.paths)

    def test_generated_coverage_is_not_a_product_input(self):
        before=foundation.inputs(self.root,'unit')
        self.write('app/.coverage','generated measurement output')
        self.assertEqual(before['runtime_sha256'],foundation.inputs(self.root,'unit')['runtime_sha256'])

    def test_finding_counts_use_agent_classification_without_reclassifying(self):
        path=self.root/'reports/unit-test/error-report.json'
        rows=[{'classification':'TEST_ERROR','resolved':True,'origin':'AI_GENERATED','defect_id':'SAME'},
              {'classification':'IMPLEMENTATION_ERROR','resolved':False,'origin':'AI_GENERATED','defect_id':'OTHER'}]
        foundation.write_json(path,{'errors':rows,'summary':{'total_errors':999}})
        result=evidence_tools.findings(self.root,'unit',update=True)
        self.assertEqual(2,result['counts']['total_errors'])
        self.assertEqual(1,result['counts']['unresolved'])
        self.assertEqual(rows,foundation.read(path)['errors'])

    def test_observer_does_not_drop_parallel_dependency_reads(self):
        paths=[self.write('app/tests/integration/fixture-'+str(i)+'.json',str(i)) for i in range(12)]
        observer=foundation.ReadObserver(self.root);observer.start()
        try:test_support.parallel_start([lambda p=p:p.read_text() for p in paths])
        finally:observer.stop()
        self.assertTrue({p.relative_to(self.root).as_posix() for p in paths} <= observer.paths)

    def test_review_guard_binds_current_packet_and_preserves_independent_failure(self):
        ref=evidence_tools.packet(self.root,'UNIT_TEST',self.plan['run_id'])
        path=self.root/'reports/quality-review/report.json'
        foundation.write_json(path,{'run_id':self.plan['run_id'],'audit_scope':'UNIT_TEST',
                                   'execution_scope':scope.context(self.root),'input_packet':ref})
        @scope.guard('quality')
        def review(repo_root,report_path):return ['independent quality finding'],{'status':'FAIL'}
        errors,result=review(self.root,path)
        self.assertIn('independent quality finding',errors)
        self.assertEqual('FAIL',result['status'])
        self.write('app/value.py','VALUE = 88\n')
        errors,result=review(self.root,path)
        self.assertTrue(any('input changed' in e for e in errors))

    def test_integration_snapshots_and_full_validator_accept_assembled_current_evidence(self):
        import validate_integration_test as validator
        import integration_test_snapshots as snapshots
        kind='integration';self.folder=self.root/'reports/integration-test'
        foundation.write_json(self.folder/'integration-test-plan.json',self.plan)
        self.spec['plan']='reports/integration-test/integration-test-plan.json'
        self.spec['case_nodes']={'UT-901':['tests/integration/test_other.py::test_other']}
        skill=ROOT/'.github/skills/integration-test'
        criteria=validator.discover_criteria(skill/'criteria','*.criterion.md')
        for number in (1,2):
            self.spec.update(execution_round=number,verify_unchanged=number>1)
            spec_path=self.folder/'scoped-command-spec.json';foundation.write_json(spec_path,self.spec)
            result=subprocess.run([sys.executable,str(self.root/'.github/run_scoped_tests.py'),'--repo-root',str(self.root),'--kind',kind,'--spec',str(spec_path)],cwd=self.root,capture_output=True)
            self.assertEqual(0,result.returncode,(result.stdout+result.stderr).decode(errors='replace')[-3000:])
            source=self.folder/'integration-test-analysis.json'
            foundation.write_json(source,{'mechanical_basis':{'run_id':self.plan['run_id'],'execution_round':number,'runner_sha256':foundation.digest(self.folder/'scoped-execution.json')},
                'criteria_coverage':[{'criterion':c,'applicable':c=='api','result':'PASS' if c=='api' else 'NOT_APPLICABLE','reason':'Control fixture covers only API criterion'} for c in criteria]})
            evidence=evidence_tools.assemble(self.root,kind,source)
            snapshots.capture(self.folder,self.plan['run_id'],'start' if number==1 else 'completion',self.folder/'integration-test-plan.json',evidence,self.root)
        policy=validator.read_yaml(skill/'policy/integration-test-policy.yaml')
        for filename in policy['reports']['required']:
            path=self.folder/filename
            if not path.exists():self.write(path.relative_to(self.root),'{}\n')
        required=[{'coverage_id':'RC-'+str(i),'coverage_key':c['coverage_key'],'requirement_id':c['requirement_id'],'integration_point':c['integration_point'],'test_category':c['test_category'],'criterion':c['criterion'],'expected_behavior':c['expected_result']} for i,c in enumerate(self.plan['cases'])]
        foundation.write_json(self.folder/'coverage-gap-report.json',{'required_coverage':required,'initial_metrics':{'required':2,'common':0,'ai_only':2,'external_only':0,'missing':0,'ai_initial_coverage_rate':100,'external_coverage_rate':None,'combined_initial_coverage_rate':100},'final_metrics':{'covered':2,'missing':0,'final_coverage_rate':100},'gaps':[]})
        foundation.write_json(self.folder/'case-comparison.json',{'items':[{'coverage_key':c['coverage_key'],'classification':'AI_ONLY'} for c in self.plan['cases']],'summary':{'common':0,'ai_only':2,'external_only':0,'missing':0}})
        foundation.write_json(self.folder/'error-report.json',{'errors':[],'summary':{'total_errors':0}})
        evidence_tools.assemble(self.root,kind,source)
        # Re-capture completion after the evidence was enriched with the classified-error source.
        snapshots.capture(self.folder,self.plan['run_id'],'completion',self.folder/'integration-test-plan.json',evidence,self.root)
        errors,result=validator.validate(skill/'policy/integration-test-policy.yaml',skill/'criteria',self.folder,self.folder/'integration-test-plan.json',self.folder/'case-comparison.json',self.folder/'coverage-gap-report.json',evidence,self.folder/'error-report.json',[str(self.folder/'junit.xml')],repo_root=self.root)
        self.assertEqual([],errors)
        self.assertEqual('PASS',result['status'])

    def test_static_pytest_nodes_are_executed_even_when_inputs_match(self):
        self.spec['case_nodes']['UT-902']=['tests/unit/test_control.py::test_control']
        self.spec['case_checks']={}
        self.run_round()
        result=self.run_round(2,True)
        self.assertTrue(result['test_foundation']['pytest_executed'])
        self.assertEqual('2',self.counter.read_text())

    def test_success_exit_without_new_preflight_evidence_is_not_success(self):
        self.write('app/tests/adapter.py','pass\n')
        self.run_round(expect=1)
        self.assertFalse((self.folder/'scoped-execution.json').exists())

    def test_different_run_cannot_reuse_previous_pytest(self):
        previous=self.run_round()
        plan=copy.deepcopy(self.plan);plan['run_id']='RUN-OTHER'
        spec=copy.deepcopy(self.spec);spec.update(execution_round=2,verify_unchanged=True)
        self.assertFalse(foundation.can_reuse(self.root,'unit',plan,spec,previous))


class SupportTests(unittest.TestCase):
    def test_barrier_starts_every_operation_without_business_expectations(self):
        values=test_support.parallel_start([lambda i=i:i for i in range(10)])
        self.assertEqual(list(range(10)),[r['value'] for r in values])
        self.assertTrue(all(r['ended']>=r['started'] for r in values))

    def test_clock_refresh_is_explicit_and_old_login_is_not_silently_replaced(self):
        store=[datetime(2026,1,1,tzinfo=timezone.utc)]
        clock=test_support.ClockController(lambda:store[0],lambda value:store.__setitem__(0,value))
        handle=test_support.LoginHandle(lambda:'original-login',clock)
        old=handle.refresh();clock.advance(days=1)
        self.assertEqual('original-login',old)
        with self.assertRaises(ValueError):handle.require_current_clock()

    def test_fixture_and_browser_cleanup_even_on_failure(self):
        seen=[]
        with self.assertRaises(RuntimeError):
            with test_support.isolated_state(lambda:seen.append('prepare'),lambda:seen.append('cleanup')):
                raise RuntimeError('control')
        self.assertEqual(['prepare','cleanup'],seen)

    def test_readiness_timeout_is_failure(self):
        with self.assertRaises(TimeoutError):test_support.wait_ready(lambda:False,timeout=.01,interval=.005)


if __name__=='__main__':unittest.main()
