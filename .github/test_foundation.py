"""Execution dependency boundaries, guarded pytest reuse and source-bound test receipts."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
from fnmatch import fnmatch
import hashlib
import importlib.metadata
import importlib.util
import json
import os
from pathlib import Path
import platform
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import uuid
import xml.etree.ElementTree as ET

POLICY = '.github/test-foundation-policy.json'
KINDS = ('unit', 'integration')


def read(path):
    return json.loads(Path(path).read_text(encoding='utf-8-sig'))


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def objhash(value):
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':'), allow_nan=False).encode()).hexdigest()


def write_json(path, value, immutable=False):
    """One UTF-8 writer; atomic replacement for indexes, exclusive creation for immutable evidence."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + '\n'
    if immutable:
        with path.open('x', encoding='utf-8', newline='\n') as handle:
            handle.write(text)
        return
    fd, name = tempfile.mkstemp(prefix='.sdlc-', suffix='.tmp', dir=path.parent)
    try:
        with os.fdopen(fd, 'w', encoding='utf-8', newline='\n') as handle:
            handle.write(text)
        Path(name).replace(path)
    finally:
        Path(name).unlink(missing_ok=True)


def local(root, value):
    if not isinstance(value, str) or not value or Path(value).is_absolute() or ':' in value or '\\' in value or '..' in Path(value).parts:
        raise ValueError('Repository-relative input path required')
    path = (root / value).resolve()
    if not path.is_relative_to(root.resolve()):
        raise ValueError('Input path escapes repository')
    return path


def enabled(root):
    return (root / POLICY).is_file()


def load_policy(root):
    p = read(root / POLICY)
    if (p.get('schema_version') != 1 or p.get('reuse') != 'SAME_RUN_SAME_PYTEST_INPUTS_FRESH_PREPARATION_AND_PREFLIGHT'
            or p.get('test_source_hash') != 'RAW_BYTES_INCLUDING_TRACE_COMMENTS'
            or p.get('generated_tests_and_assertions') != 'AGENT_OWNED' or p.get('final_full_target_pass_required') is not True
            or p.get('independent_assurance_required') is not True or p.get('static_checks') != 'ALWAYS_EXECUTE_ON_FORMAL_VERIFICATION'):
        raise ValueError('Unsupported/weakened common test foundation policy')
    return p


def role_of(relative):
    m = re.search(r'(?:^|/)(?:tests?|test_cases)/(unit|integration)(?:/|$)', relative)
    return m.group(1) if m else None


def ignored(relative, policy):
    return (any(part in policy['ignored_parts'] for part in Path(relative).parts)
            or any(fnmatch(Path(relative).name, pattern) for pattern in policy.get('generated_output_names', []))
            or Path(relative).suffix in policy['mutable_suffixes'])


def execution_hash(path, test_only=False):
    # Keep complete bytes: tests may inspect comments/line positions as data. Narrow by dependency,
    # not by guessing source equivalence. An unrelated OTHER suite is excluded by inputs().
    return digest(path)


def scan_sources(root, policy):
    paths = set()
    for name in policy['source_roots'] + policy['document_roots']:
        folder = local(root, name)
        if not folder.exists():
            continue
        for current, directories, names in os.walk(folder, followlinks=False):
            directories[:] = [d for d in directories if d not in policy['ignored_parts']]
            for name in names:
                path = Path(current) / name
                rel = path.relative_to(root).as_posix()
                if path.is_symlink():
                    raise ValueError('Source symlinks need an explicit checked input: ' + rel)
                if not ignored(rel, policy):
                    paths.add(path)
    for pattern in policy['common_globs']:
        for path in root.glob(pattern):
            if path.is_file() and not ignored(path.relative_to(root).as_posix(), policy):
                paths.add(path)
    for name in (POLICY, '.github/test_foundation.py', '.github/test_support.py', '.github/run_scoped_tests.py',
                 '.github/execution_scope.py', '.github/execution_scope.py', '.github/workflow-profile.json'):
        if (root / name).is_file():
            paths.add(root / name)
    return paths


def load_runtime(root, required=False, kind=None):
    policy = load_policy(root)
    path = local(root, policy['runtime_config'])
    if not path.is_file():
        if required:
            raise ValueError('Agent must generate the isolated common test runtime adapter before execution')
        return None
    runtime = read(path)
    if runtime.get('schema_version') != 1 or runtime.get('isolation') != 'ISOLATED_TEST_ONLY':
        raise ValueError('Isolated runtime adapter contract required')
    if set(runtime.get('roles', {})) != set(KINDS):
        raise ValueError('Separate unit/integration runtime definitions required')
    for role, config in runtime['roles'].items():
        if kind is not None and kind != role:
            continue
        sources = config.get('adapter_sources', [])
        if not sources or not config.get('fixture_inputs'):
            raise ValueError('Declare adapter and fixture/schema inputs for ' + role)
        for name in sources + config['fixture_inputs'] + config.get('additional_inputs', []):
            if not local(root, name).is_file():
                raise ValueError('Declared runtime input is missing: ' + name)
        for key in ('prepare_command', 'preflight_command'):
            argv = config.get(key)
            if not isinstance(argv, list) or len(argv) < 2 or argv[1] not in sources or not all(isinstance(s, str) and s for s in argv):
                raise ValueError('Explicit source-bound Python ' + key + ' required')
            executable = shutil.which(argv[0]) or argv[0]
            if Path(executable).resolve() != Path(sys.executable).resolve() or not argv[1].endswith('.py'):
                raise ValueError('Preparation/preflight must use the Runner Python and a declared .py adapter')
        expected = '.test-private/preflight/' + role + '.json'
        if config.get('preflight_evidence') != expected or local(root, expected) != root.resolve() / expected:
            raise ValueError('Use the reserved non-symlink private preflight path for this role')
    return runtime


def observed_paths(root, kind):
    path = root / f'reports/{kind}-test/scoped-execution.json'
    return read(path).get('test_foundation', {}).get('observed_inputs', []) if path.is_file() else []


def configuration(root, kind, value=None):
    if value is not None:
        return value
    evidence_path = root / f'reports/{kind}-test/scoped-execution.json'
    if evidence_path.is_file():
        metadata = read(evidence_path).get('test_foundation', {})
        if metadata.get('configuration_source'):
            return read(local(root, metadata['configuration_source']))
        ref = metadata.get('configuration')
        if ref:
            path = local(root, ref['path'])
            if digest(path) != ref['sha256']:
                raise ValueError('Private execution configuration changed')
            return read(path)
    path = root / f'reports/{kind}-test/scoped-command-spec.json'
    if path.is_file():
        return read(path)
    return {}


def inputs(root, kind, extra=(), spec=None):
    if kind not in KINDS:
        raise ValueError('Unknown test role')
    policy = load_policy(root)
    paths = scan_sources(root, policy)
    runtime = load_runtime(root, kind=kind)
    config = runtime['roles'][kind] if runtime else {}
    spec = configuration(root, kind, spec)
    own = config.get('adapter_sources', []) + config.get('fixture_inputs', []) + config.get('additional_inputs', [])
    selected = {p for p in paths if role_of(p.relative_to(root).as_posix()) in (None, kind)}
    for name in set(own) | set(extra):
        selected.add(local(root, name))
    plan = root / f'reports/{kind}-test/{kind}-test-plan.json'
    if plan.is_file():
        selected.add(plan)
    records = []
    for path in sorted(selected):
        if not path.is_file():
            records.append({'path': path.relative_to(root).as_posix(), 'missing': True})
            continue
        rel = path.relative_to(root).as_posix()
        records.append({'path': rel, 'sha256': execution_hash(path, role_of(rel) is not None)})
    raw = {p.relative_to(root).as_posix(): digest(p) for p in sorted(paths)}
    # Fingerprint observable process configuration; values are hashed, never put into public reports.
    overrides = {**config.get('environment', {}), **spec.get('environment', {})}
    relevant = lambda k: (k.startswith(('DJANGO_', 'TEST_', 'SDLC_')) or k in ('TZ', 'LANG', 'LC_ALL', 'PYTHONPATH', 'PYTEST_ADDOPTS', 'PYTEST_PLUGINS', 'PYTEST_DISABLE_PLUGIN_AUTOLOAD')) and k not in ('SDLC_RUN_ID', 'SDLC_TEST_KIND')
    packages = sorted((d.metadata.get('Name', ''), d.version) for d in importlib.metadata.distributions())
    env = {'declared': overrides, 'python': sys.version, 'executable': sys.executable, 'platform': platform.platform(), 'packages': packages,
           'process': {k: v for k, v in os.environ.items() if relevant(k) and k not in overrides}}
    pytest_config = {k: spec.get(k) for k in ('case_nodes', 'working_directory')}
    proof_path = local(root, config['preflight_evidence']) if config else None
    observations = read(proof_path).get('runtime_identity') if proof_path and proof_path.is_file() else None
    runtime_identity = objhash({'role': config, 'environment': env, 'observed_runtime': observations})
    return {'schema_version': 1, 'runtime_sha256': objhash({'files': records, 'runtime': runtime_identity, 'pytest_config': pytest_config}),
            'files': records, 'environment_sha256': runtime_identity,
            'trace_metadata_sha256': objhash(raw), 'static_inputs_sha256': objhash({'files': raw, 'checks': spec.get('case_checks')}),
            'configuration_sha256': objhash({k: v for k, v in spec.items() if k not in ('execution_round', 'verify_unchanged', 'suspected_flaky')})}


class ReadObserver:
    """Capture actual in-repository read dependencies, including dynamically imported helpers."""
    def __init__(self, root):
        self.root, self.active = root.resolve(), False
        self.thread_state, self.lock = threading.local(), threading.Lock()
        self.paths, self.read_hashes = set(), {}
        self.policy = load_policy(root)

    def hook(self, event, args):
        if not self.active or getattr(self.thread_state, 'busy', False) or event != 'open' or not args or not isinstance(args[0], (str, bytes, os.PathLike)):
            return
        mode = args[1] if len(args) > 1 else 'r'
        flags = args[2] if len(args) > 2 else 0
        if isinstance(mode, str) and any(s in mode for s in 'wax+') or isinstance(flags, int) and flags & (os.O_WRONLY | os.O_RDWR):
            return
        self.thread_state.busy = True
        try:
            path = Path(os.fsdecode(args[0])).resolve()
            if path.suffix == '.pyc':
                try:
                    path = Path(importlib.util.source_from_cache(str(path)))
                except ValueError:
                    return
            if not path.is_relative_to(self.root) or not path.is_file():
                return
            rel = path.relative_to(self.root).as_posix()
            if rel.startswith(('reports/', '.test-private/', '.dast-private/', 'evaluation-input/')) or ignored(rel, self.policy):
                return
            value = execution_hash(path, role_of(rel) is not None)
            with self.lock:
                self.paths.add(rel)
                self.read_hashes.setdefault(rel, value)
        finally:
            self.thread_state.busy = False

    def start(self):
        sys.addaudithook(self.hook)
        self.active = True

    def stop(self):
        self.active = False


def prepare(root, kind, run_id):
    runtime = load_runtime(root, required=True, kind=kind)
    config = runtime['roles'][kind]
    proof_path = local(root, config['preflight_evidence'])
    proof_path.unlink(missing_ok=True)
    for key in ('prepare_command', 'preflight_command'):
        result = subprocess.run(config[key], cwd=root, capture_output=True, timeout=config.get('timeout_seconds', 300))
        path = root / '.test-private/artifacts' / (kind + '-' + key + '-' + uuid.uuid4().hex + '.log')
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(result.stdout + result.stderr)
        if result.returncode:
            raise ValueError('Isolated ' + kind + ' ' + key + ' failed; inspect private adapter logs')
    proof = read(proof_path)
    if (proof.get('run_id') != run_id or proof.get('kind') != kind or proof.get('status') != 'PASS'
            or not isinstance(proof.get('runtime_identity'), dict) or not proof['runtime_identity']
            or not isinstance(proof.get('checks'), list) or not proof['checks']
            or any(not isinstance(c, dict) or not c.get('name') or c.get('result') != 'PASS' for c in proof['checks'])):
        raise ValueError('Fresh run/role-specific preflight checks and actual environment identity required')
    return load_runtime(root, required=True, kind=kind)


def receipt_errors(root, kind, evidence, current=True):
    errors = []
    if not enabled(root):
        return errors
    value = evidence.get('test_foundation')
    if not isinstance(value, dict):
        return ['Common execution-input receipt is required']
    expected = inputs(root, kind, value.get('observed_inputs', [])) if current else None
    if current and expected['runtime_sha256'] != value.get('inputs', {}).get('runtime_sha256'):
        errors.append('PYTEST_INPUTS_CHANGED: production/shared/role-specific/runtime input differs')
    if evidence.get('run_id') != value.get('run_id') or evidence.get('execution_round') != value.get('execution_round'):
        errors.append('Test foundation receipt run/round differs')
    proof_ref = value.get('preflight_evidence')
    if not proof_ref or not local(root, proof_ref['path']).is_file() or digest(local(root, proof_ref['path'])) != proof_ref.get('sha256'):
        errors.append('Fresh preflight evidence changed/missing')
    if value.get('inputs_stable_during_execution') is not True:
        errors.append('Test inputs changed during execution')
    if value.get('pytest_executed_at'):
        age = (datetime.now(timezone.utc) - datetime.fromisoformat(value['pytest_executed_at'])).total_seconds()
        if not 0 <= age <= load_policy(root)['reuse_max_age_hours'] * 3600:
            errors.append('PYTEST_EVIDENCE_EXPIRED: execute current tests')
    ref = value.get('pytest_junit')
    if ref:
        path = local(root, ref['path'])
        if not path.is_file() or digest(path) != ref.get('sha256'):
            errors.append('Immutable pytest JUnit changed/missing')
    if current and value.get('static_checks_present') and expected['static_inputs_sha256'] != value.get('inputs', {}).get('static_inputs_sha256'):
        errors.append('REFRESH_STATIC_VERIFICATION_REQUIRED: refresh static commands, preserve valid pytest evidence')
    if current and expected['configuration_sha256'] != value.get('inputs', {}).get('configuration_sha256'):
        errors.append('REFRESH_STATIC_VERIFICATION_REQUIRED: formal execution configuration changed')
    return errors


def can_reuse(root, kind, plan, spec, previous):
    if spec.get('verify_unchanged') is not True or spec.get('suspected_flaky') or spec.get('execution_round', 0) <= 1:
        return False
    if previous.get('run_id') != plan['run_id']:
        return False
    mapped = set(spec.get('case_nodes', {}))
    if any(c['case_id'] in mapped and c.get('execution_scope', {}).get('category') != 'FUNCTIONAL' for c in plan['cases']):
        return False  # Static/trace pytest nodes can inspect all source; execute them conservatively.
    value = previous.get('test_foundation', {})
    if not value.get('pytest_junit') or not value.get('inputs_stable_during_execution'):
        return False
    expected = inputs(root, kind, value.get('observed_inputs', []), spec)
    if expected['runtime_sha256'] != value.get('inputs', {}).get('runtime_sha256'):
        return False
    timestamp = datetime.fromisoformat(value['pytest_executed_at'])
    age = (datetime.now(timezone.utc) - timestamp).total_seconds()
    if not 0 <= age <= load_policy(root)['reuse_max_age_hours'] * 3600:
        return False
    path = local(root, value['pytest_junit']['path'])
    if not path.is_file() or digest(path) != value['pytest_junit']['sha256']:
        return False
    nodes = list(ET.parse(path).getroot().iter('testcase'))
    return bool(nodes) and not any(n.find(s) is not None for n in nodes for s in ('failure', 'error', 'skipped'))


def archive_execution(root, kind, evidence, pytest_path):
    value = evidence['test_foundation']
    folder = root / f'reports/{kind}-test/executions' / evidence['run_id'] / ('round-' + str(evidence['execution_round']))
    folder.mkdir(parents=True, exist_ok=True)
    if (folder / 'execution.json').exists():
        raise ValueError('Formal execution round already exists; increment without overwriting history')
    plan = root / f'reports/{kind}-test/{kind}-test-plan.json'
    with (folder / 'plan.json').open('xb') as handle:
        handle.write(plan.read_bytes())
    if pytest_path.is_file() and value['result_source'] == 'EXECUTED':
        dest = folder / 'pytest-junit.xml'
        with dest.open('xb') as handle:
            handle.write(pytest_path.read_bytes())
        value['pytest_junit'] = {'path': dest.relative_to(root).as_posix(), 'sha256': digest(dest)}
    write_json(folder / 'execution.json', evidence, immutable=True)


def summary(root, run_id):
    result = {}
    for kind in KINDS:
        folder = root / f'reports/{kind}-test/executions' / run_id
        rows = [read(p)['test_foundation'] for p in folder.glob('round-*/execution.json')]
        result[kind] = {'formal_verification_rounds': len(rows),
                        'pytest_executed_rounds': sum(r['pytest_executed'] is True for r in rows),
                        'pytest_reused_rounds': sum(r['result_source'] == 'REUSED_VERIFIED' for r in rows)}
    return {'roles': result, 'basis': 'IMMUTABLE_FORMAL_ROUNDS; observed execution and verification are distinct'}


def assess(root, kind):
    path = root / f'reports/{kind}-test/scoped-execution.json'
    if not path.exists():
        return {'kind': kind, 'pytest': 'NOT_RUN', 'action': 'EXECUTE'}
    evidence = read(path)
    errors = receipt_errors(root, kind, evidence)
    runtime_errors = [e for e in errors if not e.startswith('REFRESH_STATIC_')]
    return {'kind': kind, 'pytest': 'STALE' if runtime_errors else 'VALID',
            'action': 'EXECUTE' if runtime_errors else 'VERIFY_UNCHANGED' if errors else 'KEEP_EXECUTION_REFRESH_TRACE_AND_ASSURANCE',
            'errors': errors, 'trace_rebuild_required': True,
            'semantic_review_reuse_allowed': False}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('action', choices=('assess',))
    p.add_argument('--repo-root', type=Path, default=Path.cwd())
    p.add_argument('--kind', choices=KINDS, required=True)
    args = p.parse_args()
    print(json.dumps(assess(args.repo_root.resolve(), args.kind), ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
