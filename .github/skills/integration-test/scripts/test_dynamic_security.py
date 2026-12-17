"""Security gate, unchanged-input reuse, and traceable execution regression tests."""
from pathlib import Path
import copy
import json
import shutil
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT / '.github'))
import dynamic_security as ds
import run_scoped_tests as runner


class DynamicTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        for relative in ['.github/dynamic_security.py', '.github/zap_unified_worker.py', '.github/dynamic-security-policy.json']:
            p = self.root / relative
            p.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(ROOT / relative, p)
        policy=ds.read(self.root/ds.POLICY);policy['project_targets']='docs/requirements/dynamic-security-targets.json';ds.save(self.root/ds.POLICY,policy)
        for name, content in [('docs/requirements/source.md', 'FR-901'), ('app/main.py', 'production'),
                              ('app/tests/adapter.py', 'adapter'), ('app/seed.json', 'fixture')]:
            p = self.root / name
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(content, encoding='utf-8')
        self.catalog = {'schema_version': 1, 'source_hashes': {'docs/requirements/source.md': ds.digest(self.root / 'docs/requirements/source.md')},
                        'targets': [{'target_id': 'API-FR-901', 'kind': 'API', 'role': 'ANONYMOUS', 'requirement_ids': ['FR-901'], 'required_surface_ids': []}]}
        ds.save(self.root / 'docs/requirements/dynamic-security-targets.json', self.catalog)
        request = {'request': 'GET / HTTP/1.1\r\nHost: app:8000\r\n\r\n', 'expected_status': [200], 'response_regex': 'ready'}
        self.runtime = {'schema_version': 1, 'catalog_sha256': ds.digest(self.root / 'docs/requirements/dynamic-security-targets.json'),
                        'private_directory': '.dast-private', 'adapter_sources': ['app/tests/adapter.py'], 'fixture_sources': ['app/seed.json'],
                        'prepare_command': [sys.executable, 'app/tests/adapter.py'],
                        'containers': ['isolated-app'], 'docker_network': 'isolated',
                        'jobs': [{'name': 'ANONYMOUS-API', 'role': 'ANONYMOUS', 'base_url': 'http://app:8000', 'auth_probe': request,
                                  'targets': [dict(request, target_id='API-FR-901', method='GET', path='/', seeds=[])]}]}
        self.runtime_path = self.root / '.dast-private/runtime.json'
        ds.save(self.runtime_path, self.runtime)
        self.plan = {'run_id': 'RUN-DYNAMIC-001', 'cases': [{'case_id': 'IT-901', 'requirement_id': 'NFR-SC-901', 'generation_stage': 'INITIAL',
                      'execution_scope': {'category': 'DYNAMIC_SECURITY'}, 'dynamic_security': {'target_ids': ['API-FR-901']}}]}
        self.raw = {'schema_version': 1, 'status': 'PASS', 'diagnosis_executed': True,
                    'jobs': [{'name': 'anon', 'role': 'ANONYMOUS', 'preflight': 'PASS', 'targets': [{'target_id': 'API-FR-901'}],
                              'scan_complete': True, 'active_message_count': 10, 'alerts': [],
                              'auth_probe_before_status': 200, 'auth_probe_after_status': 200,
                              'rule_inventory': [{'enabled': 'true'}]}]}
        self.deploy = patch.object(ds, 'inspect_deployment', return_value=[{'image': 'sha256:fixture'}]).start()
        self.prepare = patch.object(ds, 'prepare_environment', return_value=None).start()
        self.worker = patch.object(ds, 'run_worker', return_value=copy.deepcopy(self.raw)).start()
        self.addCleanup(patch.stopall)

    def verify(self, number=1, **kwargs):
        return ds.verify(self.root, self.plan, self.runtime_path, execution_round=number, **kwargs)

    def test_initial_scan_and_same_run_reuse_need_fresh_preflight(self):
        first = self.verify()
        self.assertEqual('PASS', first['status'])
        second = self.verify(2)
        self.assertEqual('REUSED_VERIFIED', second['result_source'])
        self.assertFalse(second['diagnosis_executed'])
        self.assertTrue(self.worker.call_args.kwargs['preflight_only'])
        self.assertEqual([], ds.bundle_errors(self.root, self.plan))
        self.assertEqual(1, ds.summary(self.root, self.plan['run_id'])['diagnosis_executed_rounds'])
        self.assertEqual(1, ds.summary(self.root, self.plan['run_id'])['reused_pass_rounds'])
        self.assertEqual(2, self.prepare.call_count)

    def test_production_modification_forces_full_scan(self):
        self.verify()
        (self.root / 'app/main.py').write_text('changed', encoding='utf-8')
        self.assertTrue(ds.bundle_errors(self.root, self.plan))
        self.assertEqual('EXECUTED', self.verify(2)['result_source'])

    def test_new_and_deleted_production_files_invalidate(self):
        self.verify()
        path = self.root / 'app/new.py'
        path.write_text('new', encoding='utf-8')
        self.assertTrue(ds.bundle_errors(self.root, self.plan))
        self.verify(2)
        path.unlink()
        self.assertTrue(ds.bundle_errors(self.root, self.plan))

    def test_unrelated_test_change_reuses_but_adapter_change_does_not(self):
        self.verify()
        (self.root / 'app/tests/test_other.py').write_text('annotation only', encoding='utf-8')
        self.assertEqual('REUSED_VERIFIED', self.verify(2)['result_source'])
        (self.root / 'app/tests/adapter.py').write_text('auth fix', encoding='utf-8')
        self.assertEqual('EXECUTED', self.verify(3)['result_source'])

    def test_container_change_forces_scan(self):
        self.verify()
        self.deploy.return_value = [{'image': 'sha256:new'}]
        self.assertEqual('EXECUTED', self.verify(2)['result_source'])

    def test_changed_private_seed_request_invalidates_reuse(self):
        self.verify()
        self.runtime['jobs'][0]['targets'][0]['response_regex'] = 'new positive marker'
        ds.save(self.runtime_path, self.runtime)
        self.assertEqual('EXECUTED', self.verify(2)['result_source'])

    def test_failed_fresh_preflight_cannot_reuse_pass(self):
        self.verify()
        self.worker.return_value = {'status': 'ERROR', 'jobs': []}
        result = self.verify(2)
        self.assertEqual('ERROR', result['status'])
        self.assertTrue(ds.bundle_errors(self.root, self.plan))

    def test_prerequisite_failure_does_not_scan_or_pass(self):
        result = self.verify(prerequisite_ok=False)
        self.assertEqual('BLOCKED', result['status'])
        self.assertFalse(result['diagnosis_executed'])
        self.worker.assert_not_called()

    def test_no_target_omission_or_unproven_form_surface(self):
        self.runtime['jobs'][0]['targets'] = []
        with self.assertRaisesRegex(ValueError, 'omit|Empty'):
            ds.validate_runtime(self.root, self.runtime)
        self.catalog['targets'][0]['required_surface_ids'] = ['SCR-901-OP01']
        ds.save(self.root / 'docs/requirements/dynamic-security-targets.json', self.catalog)
        self.runtime['catalog_sha256'] = ds.digest(self.root / 'docs/requirements/dynamic-security-targets.json')
        self.runtime['jobs'][0]['targets'] = [dict(self.runtime['jobs'][0]['auth_probe'], target_id='API-FR-901', surface_ids=['SCR-901-OP01'])]
        with self.assertRaisesRegex(ValueError, 'explicit seed'):
            ds.validate_runtime(self.root, self.runtime)

    def test_high_risk_is_not_pass_or_automatically_ignored(self):
        self.worker.return_value['jobs'][0]['alerts'] = [{'finding_id': 'HIGH-1', 'risk': 3}]
        self.assertEqual('FAIL', self.verify()['status'])
        self.assertTrue(ds.bundle_errors(self.root, self.plan))

    def test_incomplete_scan_is_error_and_attempt_is_preserved(self):
        self.worker.return_value['jobs'][0]['scan_complete'] = False
        self.assertEqual('ERROR', self.verify()['status'])
        self.assertTrue(list((self.root / 'reports/integration-test/dynamic-security/runs').rglob('attempt-*.json')))

    def test_focused_security_triage_breaks_no_gate_and_binds_specific_proof(self):
        self.worker.return_value['jobs'][0]['alerts'] = [{'finding_id': 'HIGH-1', 'risk': 3}]
        result = self.verify()
        proof = self.root / 'reports/security-review/reproduction.json'
        ds.save(proof, {'finding_id': 'HIGH-1', 'original_payload_checked': True,
                        'positive_control_passed': True, 'conclusion': 'FALSE_POSITIVE'})
        report = self.root / 'reports/security-review/dast-triage-report.json'
        ds.save(report, {'reviewer': 'SecurityReview', 'audit_scope': 'INTEGRATION_TEST', 'run_id': self.plan['run_id'],
                         'raw_sha256': result['scan']['sha256'], 'false_positives': [
                             {'finding_id': 'HIGH-1', 'decision': 'FALSE_POSITIVE', 'reason': 'Controlled reproduction disproves finding',
                              'reproduction_evidence': {'path': proof.relative_to(self.root).as_posix(), 'sha256': ds.digest(proof)}}]})
        ds.validate_triage(self.root, report)
        self.assertEqual('PASS', self.verify(2)['status'])
        proof.write_text('{}', encoding='utf-8')
        self.assertTrue(ds.bundle_errors(self.root, self.plan))

    def test_raw_tampering_is_rejected(self):
        result = self.verify()
        path = self.root / result['scan']['path']
        path.write_text(path.read_text() + '\n', encoding='utf-8')
        self.assertTrue(ds.bundle_errors(self.root, self.plan))

    def test_policy_or_case_target_mutation_requires_new_run(self):
        self.verify()
        p = self.root / ds.POLICY
        value = ds.read(p); value['watchdog_seconds_per_job'] += 1; ds.save(p, value)
        self.assertEqual('ERROR', self.verify(2)['status'])

    def test_expired_evidence_is_rescanned_without_overwrite(self):
        old = self.verify()
        index = next((self.root / 'reports/integration-test/dynamic-security/runs').rglob('index.json'))
        meta = ds.read(index); meta['completed_at'] = '2020-01-01T00:00:00+00:00'; ds.save(index, meta)
        new = self.verify(2)
        self.assertEqual('EXECUTED', new['result_source'])
        self.assertNotEqual(old['scan']['path'], new['scan']['path'])
        self.assertTrue((self.root / old['scan']['path']).exists())

    def test_formal_verification_history_cannot_be_overwritten(self):
        self.verify()
        with self.assertRaisesRegex(ValueError, 'already exists'):
            self.verify()

    def test_wrong_host_and_401_are_not_valid_preflight(self):
        job = self.runtime['jobs'][0]
        request = dict(job['auth_probe'], expected_status=[401])
        with self.assertRaises(ValueError): ds.validate_request(job, request)
        request = dict(job['auth_probe'], request='GET / HTTP/1.1\r\nHost: other\r\n\r\n')
        with self.assertRaises(ValueError): ds.validate_request(job, request)

    def test_dynamic_case_cannot_use_arbitrary_success_command(self):
        spec = {'working_directory': 'app', 'case_nodes': {}, 'case_checks': {'IT-901': [['python', '-c', 'pass']]}, 'dast_cases': ['IT-901'], 'dynamic_security': {}}
        with patch.object(runner, 'plan_errors', return_value=[]):
            with self.assertRaisesRegex(ValueError, 'custom'):
                runner.validate_spec(self.root, self.plan, spec, 'integration')

    def test_job_partition_cannot_change_between_environments(self):
        self.runtime['jobs'][0]['name'] = 'custom-shortcut'
        with self.assertRaisesRegex(ValueError, 'partition'):
            ds.validate_runtime(self.root, self.runtime)


if __name__ == '__main__':
    unittest.main()
