"""Deterministic summaries and full-source assurance manifests; no cases or quality judgments."""
from __future__ import annotations

import argparse
from collections import Counter
from pathlib import Path
import json
import re
import xml.etree.ElementTree as ET

import test_foundation as foundation

SCOPES = ('REQUIREMENTS', 'ARCHITECTURE', 'ADDR', 'IMPLEMENTATION', 'UNIT_TEST', 'INTEGRATION_TEST', 'FULL')
PRODUCERS = {'REQUIREMENTS': 'requirements', 'ARCHITECTURE': 'architecture', 'ADDR': 'addr',
             'IMPLEMENTATION': 'implementation', 'UNIT_TEST': 'unit-test', 'INTEGRATION_TEST': 'integration-test'}


def findings(root, kind, update=False):
    path = root / f'reports/{kind}-test/error-report.json'
    if not path.is_file():
        return None
    value = foundation.read(path)
    rows = value.get('errors')
    if not isinstance(rows, list):
        raise ValueError('Classified errors array required; classification remains Agent-owned')
    if any(not isinstance(r, dict) or not r.get('classification') or type(r.get('resolved')) is not bool for r in rows):
        raise ValueError('Agent must classify and explicitly resolve each finding before mechanical aggregation')
    counts = {'total_errors': len(rows),
              'errors_by_origin': dict(Counter(r.get('origin', 'UNKNOWN') for r in rows)),
              'errors_by_cause': dict(Counter(r['classification'] for r in rows)),
              'unresolved': sum(r['resolved'] is not True for r in rows)}
    defect_ids = [r.get('unique_defect', r.get('defect_id')) for r in rows]
    if all(defect_ids):
        counts['unique_defects'] = len(set(defect_ids))
    if update:
        value['summary'] = {**value.get('summary', {}), **counts}
        foundation.write_json(path, value)
    return {'source': {'path': path.relative_to(root).as_posix(), 'sha256': foundation.digest(path)}, 'counts': counts}


def mechanical(root, kind):
    import execution_scope as scope
    folder = root / f'reports/{kind}-test'
    plan_path, execution_path = folder / f'{kind}-test-plan.json', folder / 'scoped-execution.json'
    plan, execution = foundation.read(plan_path), foundation.read(execution_path)
    cases = plan['cases']
    results = execution['case_results']
    if execution.get('run_id') != plan['run_id'] or {r['case_id'] for r in results} != {c['case_id'] for c in cases}:
        raise ValueError('Mechanical summary requires exactly the actual plan/run/case results')
    if len({r['case_id'] for r in results}) != len(results):
        raise ValueError('Duplicate execution case IDs')
    counts = scope.counts(cases, results)
    if counts != execution['execution_summary'] or foundation.digest(plan_path) != execution['plan_sha256']:
        raise ValueError('Do not summarize stale/modified execution results')
    junit = folder / 'junit.xml'
    if foundation.digest(junit) != execution['junit_sha256']:
        raise ValueError('Current JUnit does not match execution evidence')
    rows = {r['case_id']: r for r in results}
    groups = {}
    for origin, stage in sorted({(c.get('origin'), c.get('generation_stage')) for c in cases}, key=lambda pair: (str(pair[0]), str(pair[1]))):
        selected = [c for c in cases if c.get('origin') == origin and c.get('generation_stage') == stage]
        groups[str(origin) + ':' + str(stage)] = scope.counts(selected, [rows[c['case_id']] for c in selected])
    mapped = [{'case_id': c['case_id'], 'origin': c.get('origin'), 'generation_stage': c.get('generation_stage'),
               'requirement_id': c.get('requirement_id'), 'related_adr': c.get('related_adr'),
               'integration_point': c.get('integration_point'), 'result': rows[c['case_id']]['result']} for c in cases]
    report = {'schema_version': 1, 'run_id': plan['run_id'], 'execution_round': execution['execution_round'],
              'quality_gate': 'NOT_EVALUATED', 'execution_scope': execution.get('execution_scope'),
              'sources': {'plan': {'path': plan_path.relative_to(root).as_posix(), 'sha256': foundation.digest(plan_path)},
                          'runner': {'path': execution_path.relative_to(root).as_posix(), 'sha256': foundation.digest(execution_path)},
                          'junit': {'path': junit.relative_to(root).as_posix(), 'sha256': foundation.digest(junit)}},
              'execution_summary': counts, 'by_origin_stage': groups, 'case_references': mapped,
              'case_results': results, 'test_foundation': execution.get('test_foundation'),
              'dynamic_security': execution.get('dynamic_security'),
              'junit_counts': dict(Counter('ERROR' if n.find('error') is not None else 'FAIL' if n.find('failure') is not None
                                          else 'SKIPPED' if n.find('skipped') is not None else 'PASS'
                                          for n in ET.parse(junit).getroot().iter('testcase')))}
    path = folder / 'mechanical-evidence.json'
    foundation.write_json(path, report)
    return path, report


def assemble(root, kind, analysis_path):
    path, facts = mechanical(root, kind)
    analysis = foundation.read(analysis_path)
    binding = analysis.pop('mechanical_basis', None)
    expected = {'run_id': facts['run_id'], 'execution_round': facts['execution_round'],
                'runner_sha256': facts['sources']['runner']['sha256']}
    if binding != expected:
        raise ValueError('Agent analysis must identify the exact current run/round/runner hash')
    # Semantic criteria, root causes, coverage adequacy, environment correctness stay Agent-owned.
    injected = {'run_id': facts['run_id'], 'execution_round': facts['execution_round'],
                'execution_scope': facts['execution_scope'], 'case_results': facts['case_results'],
                'execution_summary': facts['execution_summary']}
    if any(key in analysis and analysis[key] != value for key, value in injected.items()):
        raise ValueError('Agent analysis cannot override observed execution facts')
    if kind == 'integration':
        if 'traceability' in analysis and analysis['traceability'] != facts['case_references']:
            raise ValueError('Requirement/case references must preserve the Agent plan and actual results')
        injected['traceability'] = facts['case_references']
    analysis.update(injected)
    classified = findings(root, kind)
    if classified:
        analysis['classified_error_counts'] = classified
    analysis['mechanical_source'] = {'path': path.relative_to(root).as_posix(), 'sha256': foundation.digest(path)}
    analysis['analysis_source'] = {'path': analysis_path.relative_to(root).as_posix(), 'sha256': foundation.digest(analysis_path)}
    output = root / f'reports/{kind}-test/{kind}-test-evidence.json'
    foundation.write_json(output, analysis)
    return output


def report_errors(root, kind, report):
    errors = []
    path = root / f'reports/{kind}-test/mechanical-evidence.json'
    if not path.is_file() or report.get('mechanical_source') != {'path': path.relative_to(root).as_posix(), 'sha256': foundation.digest(path)}:
        return ['Report must bind current mechanically generated execution facts']
    facts = foundation.read(path)
    if report.get('classified_error_counts') is not None and report['classified_error_counts'] != findings(root, kind):
        errors.append('Classified error counts/source changed after assembly')
    runner = root / facts['sources']['runner']['path']
    if foundation.digest(runner) != facts['sources']['runner']['sha256']:
        errors.append('Mechanical facts refer to a stale runner')
    try:
        ref = report['analysis_source']
        source = foundation.local(root, ref['path'])
        if foundation.digest(source) != ref['sha256']:
            errors.append('Agent semantic analysis changed/missing')
        basis = foundation.read(source).get('mechanical_basis')
        if basis != {'run_id': facts['run_id'], 'execution_round': facts['execution_round'], 'runner_sha256': foundation.digest(runner)}:
            errors.append('Agent semantic analysis is stale')
    except (OSError, ValueError, KeyError, TypeError) as error:
        errors.append('Invalid semantic analysis source: ' + str(error))
    return errors


def scope_files(root, scope):
    if scope not in SCOPES:
        raise ValueError('Unknown assurance scope')
    profile_path = root / '.github/workflow-profile.json'
    profile = foundation.read(profile_path) if profile_path.exists() else {}
    excluded = set(profile.get('excluded_phases', []))
    # Use the existing profile helper for C0/SDD restrictions, without inventing design artifacts.
    try:
        from workflow_profile import require_phase, context
        require_phase(root, scope)
        excluded = set(context(root).get('excluded_phases', []))
    except ImportError:
        pass
    policy = foundation.load_policy(root)
    paths = foundation.scan_sources(root, policy)
    for path in list(paths):
        rel = path.relative_to(root).as_posix()
        if ('ARCHITECTURE' in excluded and rel.startswith('docs/architecture/')) or ('ADDR' in excluded and rel.startswith('docs/addr/')):
            paths.remove(path)
    for phase, directory in PRODUCERS.items():
        if phase in excluded or SCOPES.index(phase) > SCOPES.index(scope):
            continue
        folder = root / 'reports' / directory
        if not folder.exists():
            continue
        for path in folder.rglob('*'):
            if not path.is_file() or path.is_symlink():
                continue
            if path.name == 'design-gate.json':
                continue  # Gate is issued from the reviews; it cannot be an input to those same reviews.
            rel = path.relative_to(folder).as_posix()
            if any(part in ('runs', 'rounds', 'executions', 'verifications', '__pycache__') or re.fullmatch(r'round-\d+', part) for part in Path(rel).parts):
                continue
            if path.suffix in ('.json', '.md', '.xml', '.csv', '.txt', '.yaml', '.yml'):
                paths.add(path)
    return sorted(paths)


def packet(root, scope, run_id):
    if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.-]{0,127}', run_id):
        raise ValueError('Safe parent run_id required')
    files = {p.relative_to(root).as_posix(): foundation.digest(p) for p in scope_files(root, scope)}
    directory = root / 'reports/assurance-inputs' / run_id / scope
    pointer = directory / 'current.json'
    previous = foundation.read(foundation.local(root, foundation.read(pointer)['path'])) if pointer.exists() else None
    before = previous['files'] if previous else {}
    source = {'schema_version': 1, 'run_id': run_id, 'scope': scope, 'files': files,
              'purpose': 'FULL_SOURCE_INDEX_AND_CHANGE_NAVIGATION; no semantic review result',
              'added': sorted(set(files) - set(before)), 'deleted': sorted(set(before) - set(files)),
              'changed': sorted(k for k in set(files) & set(before) if files[k] != before[k]),
              'predecessor': foundation.read(pointer) if pointer.exists() else None}
    # The same frozen input returns the same packet; no endless revisions from generated-at timestamps.
    if previous and previous['files'] == files:
        ref = foundation.read(pointer)
        foundation.write_json(root / ('reports/assurance-inputs/current-' + scope + '.json'), ref)
        return ref
    signature = foundation.objhash(source)
    path = directory / 'revisions' / (signature + '.json')
    foundation.write_json(path, source, immutable=True)
    ref = {'path': path.relative_to(root).as_posix(), 'sha256': foundation.digest(path), 'run_id': run_id, 'scope': scope}
    foundation.write_json(pointer, ref)
    foundation.write_json(root / ('reports/assurance-inputs/current-' + scope + '.json'), ref)
    return ref


def packet_errors(root, ref):
    try:
        path = foundation.local(root, ref['path'])
        if foundation.digest(path) != ref['sha256']:
            return ['Assurance input packet changed/missing']
        value = foundation.read(path)
        if value['run_id'] != ref['run_id'] or value['scope'] != ref['scope']:
            return ['Assurance packet run/scope differs']
        current = root / ('reports/assurance-inputs/current-' + value['scope'] + '.json')
        if not current.is_file() or foundation.read(current) != ref:
            return ['Independent review does not identify the current assurance packet']
        actual = {p.relative_to(root).as_posix(): foundation.digest(p) for p in scope_files(root, value['scope'])}
        return [] if actual == value['files'] else ['Assurance input changed; rebuild packet and rerun the independent review']
    except (OSError, ValueError, KeyError, TypeError) as error:
        return ['Invalid assurance packet: ' + str(error)]


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('action', choices=('mechanical', 'assemble', 'packet', 'findings'))
    p.add_argument('--repo-root', type=Path, default=Path.cwd())
    p.add_argument('--kind', choices=('unit', 'integration'))
    p.add_argument('--scope', choices=SCOPES)
    p.add_argument('--run-id')
    p.add_argument('--analysis')
    args = p.parse_args()
    root = args.repo_root.resolve()
    if args.action == 'findings':
        result = findings(root, args.kind, update=True)
    elif args.action == 'packet':
        result = packet(root, args.scope, args.run_id)
    elif args.action == 'assemble':
        result = str(assemble(root, args.kind, foundation.local(root, args.analysis)))
    else:
        result = str(mechanical(root, args.kind)[0])
    print(json.dumps(result, ensure_ascii=False))


if __name__ == '__main__':
    main()
