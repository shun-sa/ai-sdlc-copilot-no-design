"""Common ZAP execution, source-bound receipts and same-run verified reuse (stdlib only)."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
from fnmatch import fnmatch
import hashlib
import json
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import uuid
from urllib.parse import urlsplit

POLICY = '.github/dynamic-security-policy.json'
RECEIPT = 'reports/integration-test/dynamic-security/verification.json'
TRIAGE = 'reports/integration-test/dynamic-security/triage.json'


def generate_targets(root):
    from dynamic_security_targets import OUTPUT, derive
    policy = read(root / POLICY)
    if policy['project_targets'] != OUTPUT:
        raise ValueError('Automatic target generation must write the generated report path')
    value = derive(root, policy.get('target_sources'))
    path = local(root, OUTPUT)
    locked = root / 'reports/integration-test/dynamic-security/contract-lock.json'
    if locked.exists() and (not path.is_file() or read(path) != value):
        raise ValueError('Frozen diagnostic sources/targets changed: start a new run')
    if not path.is_file() or read(path) != value:
        save(path, value)
    return path


def read(path):
    return json.loads(path.read_text(encoding='utf-8-sig'))


def save(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')


def save_receipt(root, value):
    archive = root / 'reports/integration-test/dynamic-security/verifications' / value['run_id'] / ('round-' + str(value['execution_round']) + '.json')
    if archive.exists():
        raise ValueError('Verification round already exists; increment execution_round without overwriting history')
    save(archive, value)
    save(root / RECEIPT, value)


def summary(root, run_id):
    folder = root / 'reports/integration-test/dynamic-security/verifications' / run_id
    rows = [read(p) for p in folder.glob('round-*.json')]
    return {'verification_rounds': len(rows),
            'diagnosis_executed_rounds': sum(r.get('diagnosis_executed') is True for r in rows),
            'reused_pass_rounds': sum(r.get('result_source') == 'REUSED_VERIFIED' and r.get('status') == 'PASS' for r in rows),
            'not_run_rounds': sum(r.get('result_source') == 'NOT_RUN' for r in rows),
            'failed_or_error_rounds': sum(r.get('status') in ('FAIL', 'ERROR') for r in rows),
            'basis': 'IMMUTABLE_FORMAL_VERIFICATION_ROUNDS; not exploratory scans'}


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def objhash(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(',', ':')).encode()).hexdigest()


def local(root, value):
    if not isinstance(value, str) or not value or Path(value).is_absolute() or ':' in value or '\\' in value or '..' in Path(value).parts:
        raise ValueError('Use a repository-relative path')
    path = (root / value).resolve()
    if not path.is_relative_to(root.resolve()):
        raise ValueError('Path escapes repository')
    return path


def dynamic_cases(plan):
    return [c for c in plan.get('cases', []) if c.get('execution_scope', {}).get('category') == 'DYNAMIC_SECURITY']


def load_contract(root):
    policy = read(root / POLICY)
    if policy.get('project_targets') == 'reports/requirements/dynamic-security-targets.json':
        generate_targets(root)
    if (policy.get('schema_version') != 1 or not re.fullmatch(r'zaproxy/zap-stable@sha256:[0-9a-f]{64}', policy.get('image', ''))
            or policy.get('attack_strength') != 'MEDIUM' or policy.get('alert_threshold') != 'MEDIUM'
            or policy.get('high_risk_threshold') != 3 or policy.get('enable_all_installed_active_rules') is not True
            or policy.get('spider') is not False or policy.get('seed_every_declared_operation') is not True
            or policy.get('job_partition') != 'ROLE_AND_INTERFACE_KIND'
            or policy.get('require_authenticated_context') is not True
            or policy.get('reuse_scope') != 'SAME_RUN_SAME_INPUTS_WITH_FRESH_PREFLIGHT'
            or policy.get('reuse_max_age_hours') != 24):
        raise ValueError('Unsupported/weakened unified diagnostic policy')
    catalog = read(local(root, policy['project_targets']))
    if catalog.get('schema_version') != 1 or not catalog.get('targets') or not catalog.get('source_hashes'):
        raise ValueError('Source-bound project target catalog required')
    source_text = ''
    for name, expected in catalog['source_hashes'].items():
        path = local(root, name)
        if digest(path) != expected:
            raise ValueError('Diagnostic target source changed: rebuild catalog before a NEW run')
        source_text += path.read_text(encoding='utf-8-sig') + '\n'
    seen = set()
    for target in catalog['targets']:
        tid = target['target_id']
        if tid in seen or not re.fullmatch(r'[A-Za-z0-9_.-]+', tid):
            raise ValueError('Unique diagnostic target IDs required')
        seen.add(tid)
        if not re.fullmatch(r'[A-Z][A-Z0-9_]*', target['role']) or target['kind'] not in ('SCREEN', 'API'):
            raise ValueError('Explicit target kind/role required')
        if not target.get('required_roles', [target['role']]) or any(not re.fullmatch(r'[A-Z][A-Z0-9_]*', role) for role in target.get('required_roles', [target['role']])):
            raise ValueError('Invalid required target roles')
        if not target.get('requirement_ids') or any(ref not in source_text for ref in target['requirement_ids']):
            raise ValueError('Target references nonexistent source requirements')
    return policy, catalog


def plan_errors(root, plan):
    cases = dynamic_cases(plan)
    if not cases or not (root / POLICY).is_file():
        return []
    try:
        _, catalog = load_contract(root)
        ids = {t['target_id'] for t in catalog['targets']}
        covered = set()
        for case in cases:
            targets = case.get('dynamic_security', {}).get('target_ids')
            if not isinstance(targets, list) or not targets or set(targets) - ids or len(set(targets)) != len(targets):
                raise ValueError(case['case_id'] + ': explicit valid dynamic_security.target_ids required')
            covered.update(targets)
        if covered != ids:
            raise ValueError('Dynamic cases must cover the entire common target catalog')
        return []
    except (OSError, ValueError, KeyError, TypeError) as error:
        return ['Dynamic security: ' + str(error)]


def contract_lock(root, plan, write=False):
    if not dynamic_cases(plan) or not (root / POLICY).is_file():
        return
    policy, _ = load_contract(root)
    path = root / 'reports/integration-test/dynamic-security/contract-lock.json'
    current = {'run_id': plan['run_id'], 'policy_sha256': digest(root / POLICY),
               'catalog_sha256': digest(local(root, policy['project_targets'])),
               'cases': {c['case_id']: c['dynamic_security']['target_ids'] for c in dynamic_cases(plan)}}
    if any(not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.-]{0,127}', cid) for cid in current['cases']):
        raise ValueError('Safe dynamic case IDs required')
    if not path.exists():
        if not write:
            raise ValueError('Dynamic contract must be frozen before first execution')
        save(path, current)
        return
    saved = read(path)
    if any(saved[k] != current[k] for k in ('run_id', 'policy_sha256', 'catalog_sha256')):
        raise ValueError('Frozen diagnostic tool/settings/targets changed: use a new run')
    cases = {c['case_id']: c for c in dynamic_cases(plan)}
    for cid, ids in saved['cases'].items():
        if current['cases'].get(cid) != ids:
            raise ValueError('Frozen diagnostic case targets changed/deleted')
    for cid in set(current['cases']) - set(saved['cases']):
        if cases[cid].get('generation_stage') != 'GAP_FILL':
            raise ValueError('Additional dynamic cases must be GAP_FILL')
        addition = path.parent / 'case-additions' / (cid + '.json')
        item = {'run_id': plan['run_id'], 'case_id': cid, 'target_ids': current['cases'][cid]}
        if addition.exists() and read(addition) != item:
            raise ValueError('Executed GAP_FILL diagnostic mapping changed')
        if not addition.exists():
            if not write:
                raise ValueError('GAP_FILL diagnostic mapping not frozen')
            save(addition, item)
    for addition in (path.parent / 'case-additions').glob('*.json'):
        item = read(addition)
        if current['cases'].get(item['case_id']) != item['target_ids']:
            raise ValueError('Executed GAP_FILL diagnostic mapping changed/deleted')


def validate_runtime(root, runtime):
    policy, catalog = load_contract(root)
    if runtime.get('schema_version') != 1 or runtime.get('catalog_sha256') != digest(local(root, policy['project_targets'])):
        raise ValueError('Runtime adapter must bind the current project catalog')
    if not runtime.get('adapter_sources') or not runtime.get('fixture_sources') or not runtime.get('containers'):
        raise ValueError('Adapter, seed/schema sources and actual test containers are required')
    prepare = runtime.get('prepare_command')
    if (not isinstance(prepare, list) or len(prepare) < 2 or not all(isinstance(v, str) and v for v in prepare)
            or prepare[1] not in runtime['adapter_sources']):
        raise ValueError('Explicit Python adapter prepare_command bound to adapter_sources required')
    for name in runtime['adapter_sources'] + runtime['fixture_sources']:
        if not local(root, name).is_file():
            raise ValueError('Missing declared adapter/fixture input')
    if runtime.get('private_directory') != '.dast-private':
        raise ValueError('Use the private .dast-private adapter directory')
    if not re.fullmatch(r'[A-Za-z0-9_.-]+', runtime.get('docker_network', '')):
        raise ValueError('Dedicated local Docker network required')
    targets = {t['target_id']: t for t in catalog['targets']}
    seen, names = set(), set()
    for job in runtime['jobs']:
        if not re.fullmatch(r'[A-Za-z0-9_.-]+', job['name']) or job['name'] in names:
            raise ValueError('Unique safe job names required')
        names.add(job['name'])
        if not job.get('targets'):
            raise ValueError('Empty diagnostic jobs are forbidden')
        parsed = urlsplit(job['base_url'])
        if parsed.scheme not in ('http', 'https') or parsed.path not in ('', '/') or parsed.username or parsed.query or parsed.fragment:
            raise ValueError('Test origin required, without credentials/path/query')
        if parsed.hostname in ('localhost', '127.0.0.1'):
            raise ValueError('Use the test app hostname on the dedicated Docker network')
        if job['role'] != 'ANONYMOUS' and not all(job.get(k) for k in ('context_file', 'context_name', 'user')):
            raise ValueError('Authenticated jobs require native login/re-login contexts')
        for target in job['targets']:
            tid = target['target_id']
            if tid not in targets or job['role'] not in targets[tid].get('required_roles', [targets[tid]['role']]):
                raise ValueError('Runtime target/role differs from common catalog')
            if job['name'] != job['role'] + '-' + targets[tid]['kind']:
                raise ValueError('Use the fixed ROLE-KIND job partition in every environment')
            seen.add((tid, job['role']))
            if not set(targets[tid].get('required_surface_ids', [])) <= {s['surface_id'] for s in target.get('seeds', [])}:
                raise ValueError('Every declared screen operation/form must have an explicit seed')
            validate_request(job, target, allow_error=targets[tid].get('allow_error_screen', False))
            for seed in target.get('seeds', []):
                validate_request(job, seed)
        validate_request(job, job['auth_probe'])
        if job['auth_probe']['expected_status'] != [200] or job['auth_probe']['response_regex'] == '^$':
            raise ValueError('Authentication probe requires a positive 200 identity/role marker')
    expected = {(t['target_id'], role) for t in targets.values() for role in t.get('required_roles', [t['role']])}
    if seen != expected:
        raise ValueError('Runtime cannot omit any common screen/API target')
    required_jobs = {role + '-' + t['kind'] for t in targets.values() for role in t.get('required_roles', [t['role']])}
    if names != required_jobs:
        raise ValueError('Every common role/interface job is required exactly once')
    return policy, catalog


def validate_request(job, request, allow_error=False):
    if (not isinstance(request.get('response_regex'), str) or request['response_regex'] in ('', '.*', '^', '$')
            or not isinstance(request.get('expected_status'), list) or not request['expected_status']
            or any(type(s) is not int or (s not in (200, 201, 202, 204, 302, 303) and not (allow_error and s == 404)) for s in request['expected_status'])):
        raise ValueError('Positive body/authentication marker and normal expected status required')
    raw = request.get('request', '')
    if '\r\n' not in raw or not raw.endswith('\r\n\r\n') and '\r\n\r\n' not in raw:
        raise ValueError('Complete explicit HTTP seed request required')
    method, path, _ = raw.split('\r\n', 1)[0].split(' ', 2)
    if method not in ('GET', 'POST', 'PUT', 'PATCH', 'DELETE', 'HEAD', 'OPTIONS') or not path.startswith('/') or path.startswith('//'):
        raise ValueError('Origin-relative HTTP seed required')
    host = re.search(r'(?im)^Host:\s*([^\r\n]+)', raw)
    if not host or host.group(1) != urlsplit(job['base_url']).netloc:
        raise ValueError('Seed Host must equal the isolated test origin')
    if request.get('method', method) != method or request.get('path', path) != path:
        raise ValueError('Seed method/path metadata differs from actual request')


def input_state(root, runtime, deployment):
    policy, _ = validate_runtime(root, runtime)
    paths = {root / POLICY, root / '.github/dynamic_security.py', root / '.github/zap_unified_worker.py',
             local(root, policy['project_targets'])}
    if (root / '.github/dynamic_security_targets.py').is_file():
        paths.add(root / '.github/dynamic_security_targets.py')
    for pattern in policy['production_globs']:
        for path in root.glob(pattern):
            rel = path.relative_to(root).as_posix()
            if path.is_file() and not any(fnmatch(rel, p) for p in policy['production_excludes']):
                paths.add(path)
    for name in runtime['adapter_sources'] + runtime['fixture_sources']:
        paths.add(local(root, name))
    for job in runtime['jobs']:
        if job['role'] != 'ANONYMOUS':
            paths.add(local(root, runtime['private_directory'] + '/' + job['context_file']))
    private = local(root, runtime['private_directory'])
    for path in private.rglob('*'):
        if path.is_symlink():
            raise ValueError('Private diagnostic inputs cannot be symlinks')
        if path.relative_to(private).parts[0] == 'evidence':
            continue
        if path.is_file():
            paths.add(path)
    files = {p.relative_to(root).as_posix(): digest(p) for p in sorted(paths)}
    # Only hashes are public. Changed auth settings, seed bodies and private contexts invalidate reuse.
    return {'sha256': objhash({'files': files, 'runtime_sha256': objhash(runtime), 'deployment': deployment}),
            'files': files, 'deployment_sha256': objhash(deployment), 'runtime_sha256': objhash(runtime)}


def inspect_deployment(runtime):
    network = subprocess.run(['docker', 'network', 'inspect', runtime['docker_network']], capture_output=True, check=True, timeout=30)
    if not json.loads(network.stdout)[0].get('Internal'):
        raise ValueError('Diagnosis requires a dedicated --internal Docker network')
    result = subprocess.run(['docker', 'inspect', *runtime['containers']], capture_output=True, check=True, timeout=30)
    rows = json.loads(result.stdout)
    if len(rows) != len(runtime['containers']) or any(not r['State']['Running'] for r in rows):
        raise ValueError('Every declared isolated test container must be running')
    return [{'name': r['Name'], 'image': r['Image'], 'env_sha256': objhash(r['Config'].get('Env', [])),
             'mounts_sha256': objhash(r.get('Mounts', [])), 'network_sha256': objhash(sorted(r['NetworkSettings']['Networks']))} for r in rows]


def prepare_environment(root, runtime):
    result = subprocess.run(runtime['prepare_command'], cwd=root, capture_output=True, timeout=300)
    log = local(root, runtime['private_directory']) / 'evidence' / ('prepare-' + uuid.uuid4().hex + '.log')
    log.parent.mkdir(parents=True, exist_ok=True)
    log.write_bytes(result.stdout + result.stderr)
    if result.returncode:
        raise ValueError('Dedicated diagnostic data preparation failed; inspect .dast-private/evidence privately')


def run_worker(root, runtime_path, runtime, policy, preflight_only=False):
    private = runtime_path.parent.resolve()
    if private != (root / runtime['private_directory']).resolve():
        raise ValueError('Runtime/context files must stay in the dedicated private directory')
    for job in runtime['jobs']:
        if job['role'] != 'ANONYMOUS':
            context = local(private, job['context_file'])
            if 'evidence' in Path(job['context_file']).parts or '/private/evidence' in context.read_text(encoding='utf-8-sig'):
                raise ValueError('Generated private evidence cannot be executable authentication input')
    name = 'sdlc-dast-' + uuid.uuid4().hex[:12]
    with tempfile.TemporaryDirectory(prefix='sdlc-dast-') as temp:
        temp = Path(temp)
        shutil.copyfile(runtime_path, temp / 'runtime.json')
        # All auth scripts/context paths must be relative to the private adapter directory.
        shutil.copytree(private, temp / 'input', dirs_exist_ok=True)
        shutil.copyfile(runtime_path, temp / 'input/runtime.json')
        (temp / 'output').mkdir()
        argv = ['docker', 'run', '--rm', '--name', name, '--network', runtime['docker_network'],
                '--mount', f'type=bind,source={temp / "input"},target=/private,readonly',
                '--mount', f'type=bind,source={root / ".github"},target=/contract,readonly',
                '--mount', f'type=bind,source={temp / "output"},target=/output', '--entrypoint', 'python',
                policy['image'], '/contract/zap_unified_worker.py']
        if preflight_only:
            argv.append('--preflight-only')
        try:
            result = subprocess.run(argv, capture_output=True, timeout=(150 + len(runtime['jobs']) * (
                120 if preflight_only else policy['watchdog_seconds_per_job'] + policy['passive_wait_seconds'])))
            output = temp / 'output/worker.json'
            if not output.is_file():
                raise ValueError('ZAP produced no completed receipt; not PASS')
            value = read(output)
            private_refs = []
            for source in (temp / 'output').glob('private-*'):
                destination = private / 'evidence' / (uuid.uuid4().hex + '-' + source.name)
                destination.parent.mkdir(exist_ok=True)
                shutil.copyfile(source, destination)
                private_refs.append({'path': destination.relative_to(root).as_posix(), 'sha256': digest(destination)})
            value['private_details'] = private_refs
            if result.returncode and value.get('status') == 'PASS':
                value['status'] = 'ERROR'
            return value
        finally:
            subprocess.run(['docker', 'rm', '-f', name], capture_output=True, timeout=30)


def raw_errors(raw, catalog, require_scan=True):
    expected = {(t['target_id'], role) for t in catalog['targets'] for role in t.get('required_roles', [t['role']])}
    seen, errors = set(), []
    if raw.get('status') != 'PASS' or not raw.get('jobs'):
        return ['Diagnostic worker did not complete']
    for job in raw['jobs']:
        seen.update((t['target_id'], job['role']) for t in job.get('targets', []))
        if job.get('preflight') != 'PASS' or (require_scan and (job.get('scan_complete') is not True or job.get('active_message_count', 0) <= 0)):
            errors.append('Missing positive preflight or completed active scan')
        if require_scan and (job.get('auth_probe_before_status') != 200 or job.get('auth_probe_after_status') != 200
                or not job.get('rule_inventory') or any(str(s.get('enabled')).lower() != 'true' for s in job['rule_inventory'])):
            errors.append('Missing positive authentication check or full active rule inventory')
    if seen != expected:
        errors.append('Diagnostic coverage is incomplete')
    return errors


def alert_errors(root, raw, raw_sha):
    alerts = {a['finding_id']: a for j in raw.get('jobs', []) for a in j.get('alerts', [])}
    accepted = set()
    path = root / TRIAGE
    if path.is_file():
        triage = read(path)
        if triage.get('raw_sha256') != raw_sha or triage.get('run_id') != raw.get('run_id'):
            raise ValueError('False-positive triage is stale')
        for item in triage.get('false_positives', []):
            if item.get('finding_id') not in alerts or not item.get('reason') or item.get('decision') != 'FALSE_POSITIVE':
                raise ValueError('Specific finding and evidence-based false-positive decision required')
            proof = local(root, item['reproduction_evidence']['path'])
            if digest(proof) != item['reproduction_evidence']['sha256']:
                raise ValueError('False-positive reproduction evidence changed')
            review = local(root, item['security_validation']['path'])
            document = read(review)
            if (digest(review) != item['security_validation']['sha256'] or document.get('status') != 'PASS'
                    or document.get('audit_scope') != 'INTEGRATION_TEST' or 'security-review' not in review.as_posix()
                    or document.get('validation_kind') != 'DYNAMIC_SECURITY_TRIAGE'
                    or document.get('raw_sha256') != raw_sha or document.get('run_id') != raw.get('run_id')):
                raise ValueError('Independent SecurityReview PASS validation is required')
            original_report = local(root, document['report']['path'])
            if digest(original_report) != document['report']['sha256'] or item['finding_id'] not in document.get('finding_ids', []):
                raise ValueError('Focused SecurityReview report changed or finding not validated')
            accepted.add(item['finding_id'])
    return ['Unresolved HIGH finding: ' + key for key, a in alerts.items() if a['risk'] >= 3 and key not in accepted]


def validate_triage(root, report_path):
    """Focused child review; does not require or replace the later full Integration/Security gate."""
    report = read(report_path)
    receipt = read(root / RECEIPT)
    scan = local(root, receipt['scan']['path'])
    raw = read(scan)
    if (report.get('reviewer') != 'SecurityReview' or report.get('audit_scope') != 'INTEGRATION_TEST'
            or report.get('run_id') != receipt['run_id'] or report.get('raw_sha256') != digest(scan)
            or receipt['scan']['sha256'] != digest(scan)):
        raise ValueError('Focused SecurityReview must identify the exact current run/raw findings')
    alerts = {a['finding_id'] for j in raw['jobs'] for a in j['alerts']}
    accepted = []
    for item in report.get('false_positives', []):
        if item.get('finding_id') not in alerts or item.get('decision') != 'FALSE_POSITIVE' or not item.get('reason'):
            raise ValueError('Finding-specific false-positive review required')
        proof = local(root, item['reproduction_evidence']['path'])
        evidence = read(proof)
        if (digest(proof) != item['reproduction_evidence']['sha256'] or evidence.get('finding_id') != item['finding_id']
                or evidence.get('original_payload_checked') is not True or evidence.get('positive_control_passed') is not True
                or evidence.get('conclusion') != 'FALSE_POSITIVE'):
            raise ValueError('Original-payload reproduction and positive-control evidence required')
        accepted.append(item)
    validation_path = root / 'reports/security-review/dast-triage-validation-result.json'
    validation = {'status': 'PASS', 'validation_kind': 'DYNAMIC_SECURITY_TRIAGE', 'audit_scope': 'INTEGRATION_TEST',
                  'run_id': receipt['run_id'], 'raw_sha256': digest(scan),
                  'report': {'path': report_path.relative_to(root).as_posix(), 'sha256': digest(report_path)},
                  'finding_ids': [i['finding_id'] for i in accepted]}
    save(validation_path, validation)
    for item in accepted:
        item['security_validation'] = {'path': validation_path.relative_to(root).as_posix(), 'sha256': digest(validation_path)}
    save(root / TRIAGE, {'run_id': receipt['run_id'], 'raw_sha256': digest(scan), 'false_positives': accepted})
    return validation


def verify(root, plan, runtime_path, prerequisite_ok=True, execution_round=1):
    now = datetime.now(timezone.utc)
    output = root / RECEIPT
    receipt = {'schema_version': 1, 'run_id': plan['run_id'], 'execution_round': execution_round, 'verified_at': now.isoformat(),
               'status': 'BLOCKED', 'diagnosis_executed': False, 'result_source': 'NOT_RUN',
               'case_ids': [c['case_id'] for c in dynamic_cases(plan)]}
    if not prerequisite_ok:
        receipt['errors'] = ['Functional/static targets must PASS before the full dynamic diagnosis']
        save_receipt(root, receipt)
        return receipt
    try:
        if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.-]{0,127}', plan['run_id']):
            raise ValueError('Safe parent run_id required')
        contract_lock(root, plan, write=True)
        runtime = read(runtime_path)
        policy, catalog = validate_runtime(root, runtime)
        prepare_environment(root, runtime)
        runtime = read(runtime_path)
        policy, catalog = validate_runtime(root, runtime)
        state = input_state(root, runtime, inspect_deployment(runtime))
        cache = root / 'reports/integration-test/dynamic-security/runs' / plan['run_id'] / state['sha256']
        cache.mkdir(parents=True, exist_ok=True)
        meta_path = cache / 'index.json'
        raw_path = cache / ('scan-' + uuid.uuid4().hex + '.json')
        reusable = False
        if meta_path.is_file():
            meta = read(meta_path)
            raw_path = local(cache, meta['scan_file'])
            raw = read(raw_path)
            age = (now - datetime.fromisoformat(meta['completed_at'])).total_seconds()
            reusable = (meta.get('input_state') == state and meta.get('raw_sha256') == digest(raw_path)
                        and 0 <= age <= policy['reuse_max_age_hours'] * 3600 and not raw_errors(raw, catalog))
        if reusable:
            preflight = run_worker(root, runtime_path, runtime, policy, preflight_only=True)
            errors = raw_errors(preflight, catalog, require_scan=False)
            if errors:
                raise ValueError('; '.join(errors))
            receipt['preflight'] = preflight
        else:
            raw = run_worker(root, runtime_path, runtime, policy)
            raw['run_id'] = plan['run_id']
            receipt['diagnosis_executed'] = raw.get('diagnosis_executed', False)
            attempt = cache / ('attempt-' + uuid.uuid4().hex + '.json')
            save(attempt, raw)
            errors = raw_errors(raw, catalog)
            if errors:
                raise ValueError('; '.join(errors))
            # Never overwrite an earlier scan, including failed/high findings.
            raw_path = cache / ('scan-' + uuid.uuid4().hex + '.json')
            save(raw_path, raw)
            meta = {'run_id': plan['run_id'], 'input_state': state, 'completed_at': datetime.now(timezone.utc).isoformat(),
                    'raw_sha256': digest(raw_path), 'scan_file': raw_path.name}
            save(meta_path, meta)
        errors = alert_errors(root, raw, digest(raw_path))
        receipt.update(status='FAIL' if errors else 'PASS', errors=errors,
                       result_source='REUSED_VERIFIED' if reusable else 'EXECUTED',
                       profile_id=policy['profile_id'], policy_sha256=digest(root / POLICY), image=policy['image'],
                       catalog_sha256=digest(local(root, policy['project_targets'])), input_state=state,
                       runtime_path=runtime_path.relative_to(root).as_posix(),
                       scan={'path': raw_path.relative_to(root).as_posix(), 'sha256': digest(raw_path),
                             'completed_at': meta['completed_at']},
                       covered_target_ids=sorted(t['target_id'] for t in catalog['targets']))
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError) as error:
        receipt.update(status='ERROR', errors=[str(error) if isinstance(error, ValueError) else type(error).__name__])
    save_receipt(root, receipt)
    return receipt


def bundle_errors(root, plan, final=True):
    if not dynamic_cases(plan) or not (root / POLICY).is_file():
        return []
    errors = plan_errors(root, plan)
    try:
        contract_lock(root, plan)
        policy, catalog = load_contract(root)
        value = read(root / RECEIPT)
        if value.get('run_id') != plan['run_id'] or set(value.get('case_ids', [])) != {c['case_id'] for c in dynamic_cases(plan)}:
            errors.append('Dynamic result run/case identity differs')
        if value.get('status') != 'PASS':
            return errors + (['Dynamic diagnosis must PASS'] if final else [])
        if value.get('policy_sha256') != digest(root / POLICY) or value.get('catalog_sha256') != digest(local(root, policy['project_targets'])):
            errors.append('Dynamic policy/target catalog changed')
        scan = local(root, value['scan']['path'])
        if digest(scan) != value['scan']['sha256']:
            errors.append('Raw dynamic scan changed/missing')
        raw = read(scan)
        errors += raw_errors(raw, catalog) + alert_errors(root, raw, digest(scan))
        runtime = read(local(root, value['runtime_path']))
        state = input_state(root, runtime, inspect_deployment(runtime))
        if state != value['input_state']:
            errors.append('Dynamic source/adapter/configuration/deployed input changed')
        if value['result_source'] == 'REUSED_VERIFIED' and raw_errors(value.get('preflight', {}), catalog, require_scan=False):
            errors.append('Reused result requires a fresh positive preflight')
        age = (datetime.now(timezone.utc) - datetime.fromisoformat(value['scan']['completed_at'])).total_seconds()
        if not 0 <= age <= policy['reuse_max_age_hours'] * 3600:
            errors.append('Dynamic scan expired')
    except (OSError, ValueError, KeyError, TypeError) as error:
        errors.append('Dynamic security: ' + str(error))
    return errors


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('action', choices=('build-targets', 'bind-targets', 'validate-triage', 'validate', 'verify'))
    p.add_argument('--repo-root', type=Path, default=Path.cwd())
    p.add_argument('--plan', default='reports/integration-test/integration-test-plan.json')
    p.add_argument('--runtime', default='.dast-private/runtime.json')
    p.add_argument('--report', default='reports/security-review/dast-triage-report.json')
    args = p.parse_args()
    root = args.repo_root.resolve()
    if args.action in ('build-targets', 'bind-targets') and read(root / POLICY).get('project_targets') == 'reports/requirements/dynamic-security-targets.json':
        generate_targets(root)
        return 0
    if args.action == 'bind-targets':
        if (root / 'reports/integration-test/execution-scope-lock.json').exists():
            raise ValueError('Do not rebind target sources after execution starts')
        policy = read(root / POLICY)
        path = local(root, policy['project_targets'])
        value = read(path)
        value['source_hashes'] = {name: digest(local(root, name)) for name in value['source_hashes']}
        save(path, value)
        load_contract(root)
        return 0
    if args.action == 'validate-triage':
        validate_triage(root, local(root, args.report))
        return 0
    plan = read(local(root, args.plan))
    if args.action == 'verify':
        result = verify(root, plan, local(root, args.runtime))
        return 0 if result['status'] == 'PASS' else 1
    errors = bundle_errors(root, plan)
    print(json.dumps({'status': 'FAIL' if errors else 'PASS', 'errors': errors}))
    return bool(errors)


if __name__ == '__main__':
    raise SystemExit(main())
