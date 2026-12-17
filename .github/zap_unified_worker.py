"""Runs inside the pinned ZAP image. Private requests/contexts never enter public evidence."""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import subprocess
import time
from pathlib import Path
from urllib.parse import urlsplit


def sha(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()


def wait_for(predicate, seconds, label):
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        try:
            value = predicate()
            if value:
                return value
        except Exception:
            pass
        time.sleep(1)
    raise ValueError(label + ': incomplete/timeout (not PASS)')


def check_response(zap, request):
    rows = zap.core.send_request(request['request'], followredirects=False)
    if not isinstance(rows, list) or len(rows) != 1:
        raise ValueError('Preflight returned no single HTTP message')
    row = rows[0]
    header = row.get('responseHeader', '')
    status = int(header.split(' ', 2)[1])
    body = row.get('responseBody', '')
    if status not in request['expected_status'] or not re.search(request['response_regex'], body):
        raise ValueError('Preflight status/body/authentication differs from the target contract')
    return status


def run_job(zap, job, policy, preflight_only, output):
    zap.core.new_session(overwrite=True)
    base = job['base_url'].rstrip('/')
    name = job['name']
    cid = None
    uid = None
    if job['role'] != 'ANONYMOUS':
        cid = zap.context.import_context('/private/' + job['context_file'])
        context = zap.context.context(job['context_name'])
        if str(context['id']) != str(cid):
            raise ValueError('Imported context identity differs')
        name = context['name']
        users = [u for u in zap.users.users_list(cid) if u['name'] == job['user'] and str(u.get('enabled')).lower() == 'true']
        if len(users) != 1:
            raise ValueError('One enabled native-authentication user required')
        uid = users[0]['id']
        # Require real authentication/re-authentication, not a static bearer/cookie header alone.
        method = zap.authentication.get_authentication_method(cid)
        if method.get('methodName') in (None, '', 'manualAuthentication'):
            raise ValueError('A native ZAP login/re-login method is required')
        if not zap.authentication.get_logged_in_indicator(cid) or not zap.authentication.get_logged_out_indicator(cid):
            raise ValueError('Both positive and negative authentication indicators required')
        zap.forcedUser.set_forced_user(cid, uid)
        zap.forcedUser.set_forced_user_mode_enabled(True)
    else:
        cid = zap.context.new_context(name)
        zap.forcedUser.set_forced_user_mode_enabled(False)
    # Scope is the local test origin. No external origin is admitted by an imported context.
    zap.context.set_context_in_scope(name, True)
    zap.context.include_in_context(name, re.escape(base) + r'(?:/.*)?')
    zap.context.exclude_from_context(name, r'^(?!' + re.escape(base) + r'(?:/|$)).*')
    zap.core.set_mode('protect')
    before = check_response(zap, job['auth_probe'])
    reached = []
    for target in job['targets']:
        status = check_response(zap, target)
        seeded = []
        for seed in target.get('seeds', []):
            seeded.append({'surface_id': seed['surface_id'], 'status': check_response(zap, seed)})
        reached.append({'target_id': target['target_id'], 'method': target['method'],
                        'path': target['path'], 'status': status, 'role': job['role'], 'seeded_surfaces': seeded})
    result = {'name': job['name'], 'role': job['role'], 'preflight': 'PASS',
              'auth_probe_before_status': before, 'targets': reached, 'scan_complete': False,
              'alerts': [], 'active_message_count': 0}
    if preflight_only:
        return result
    scan_policy = 'UnifiedExperiment_' + job['name']
    zap.ascan.add_scan_policy(scan_policy, alertthreshold=policy['alert_threshold'],
                              attackstrength=policy['attack_strength'])
    zap.ascan.enable_all_scanners(scan_policy)
    scanners = zap.ascan.scanners(scan_policy)
    if not scanners or any(str(s.get('enabled')).lower() != 'true' for s in scanners):
        raise ValueError('All installed active rules must be enabled')
    zap.ascan.set_option_max_scan_duration_in_mins(0)
    zap.ascan.set_option_max_rule_duration_in_mins(0)
    output['diagnosis_executed'] = True
    if uid is None:
        sid = zap.ascan.scan(base, recurse=True, inscopeonly=True, contextid=cid, scanpolicyname=scan_policy)
    else:
        sid = zap.ascan.scan_as_user(base, cid, uid, recurse=True, scanpolicyname=scan_policy)
    wait_for(lambda: str(zap.ascan.status(sid)) == '100', policy['watchdog_seconds_per_job'], 'Active scan')
    wait_for(lambda: str(zap.pscan.records_to_scan) == '0', policy['passive_wait_seconds'], 'Passive scan')
    message_ids = zap.ascan.messages_ids(sid)
    if not isinstance(message_ids, list) or not message_ids:
        raise ValueError('No active diagnostic HTTP requests were sent')
    # Re-check authentication after the attack traffic, including logout/destructive operations.
    after = check_response(zap, job['auth_probe'])
    result.update(scan_complete=True, auth_probe_after_status=after,
                  active_message_count=len(message_ids), rule_inventory=scanners,
                  scan_progress=zap.ascan.scan_progress(sid))
    # Public output contains no response bodies, auth headers, attack strings or user data.
    private_details = {'alerts': [], 'high_risk_messages': {}}
    for alert in zap.core.alerts(baseurl=base, start=0, count=100000):
        private_details['alerts'].append(alert)
        parsed = urlsplit(alert.get('url', ''))
        risk = str(alert.get('riskcode', alert.get('risk', '')))
        confidence = str(alert.get('confidencecode', alert.get('confidence', '')))
        item = {'job': job['name'], 'plugin_id': str(alert['pluginId']),
                'risk': int(risk) if risk.isdigit() else {'Informational': 0, 'Low': 1, 'Medium': 2, 'High': 3}[risk],
                'confidence': int(confidence) if confidence.isdigit() else {'False Positive': 0, 'Low': 1, 'Medium': 2, 'High': 3, 'Confirmed': 4}[confidence],
                'method': alert.get('method', ''), 'path': parsed.path,
                'parameter': alert.get('param', ''), 'name': alert.get('alert', '')}
        item['finding_id'] = sha(item)
        item['raw_finding_sha256'] = sha(alert)
        result['alerts'].append(item)
        if item['risk'] >= 3 and alert.get('messageId'):
            private_details['high_risk_messages'][str(alert['messageId'])] = zap.core.message(alert['messageId'])
    Path('/output/private-findings-' + job['name'] + '.json').write_text(json.dumps(private_details), encoding='utf-8')
    return result


def main():
    from zapv2 import ZAPv2
    parser = argparse.ArgumentParser()
    parser.add_argument('--preflight-only', action='store_true')
    args = parser.parse_args()
    config = json.loads(Path('/private/runtime.json').read_text(encoding='utf-8-sig'))
    policy = json.loads(Path('/contract/dynamic-security-policy.json').read_text(encoding='utf-8'))
    output = {'schema_version': 1, 'status': 'ERROR', 'jobs': [], 'diagnosis_executed': False}
    process = subprocess.Popen(['zap.sh', '-daemon', '-host', '127.0.0.1', '-port', '8090',
                                '-config', 'api.disablekey=true', '-config', 'autoupdate.checkOnStart=false',
                                '-config', 'autoupdate.downloadNewRelease=false', '-config', 'autoupdate.installAddonUpdates=false'],
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        zap = ZAPv2(proxies={'http': 'http://127.0.0.1:8090', 'https': 'http://127.0.0.1:8090'})
        output['zap_version'] = wait_for(lambda: zap.core.version, 120, 'ZAP startup')
        output['addon_inventory'] = zap.autoupdate.installed_addons
        for job in config['jobs']:
            output['jobs'].append(run_job(zap, job, policy, args.preflight_only, output))
        output['status'] = 'PASS'
    except Exception as error:
        # Avoid exception text: third-party errors can contain private requests/credentials.
        output['error_type'] = type(error).__name__
        output['error'] = 'Diagnosis/preflight incomplete. Inspect the isolated environment privately; no PASS.'
        Path('/output/private-error.txt').write_text(str(error), encoding='utf-8')
    finally:
        process.terminate()
        try:
            process.wait(timeout=15)
        except subprocess.TimeoutExpired:
            process.kill()
        Path('/output/worker.json').write_text(json.dumps(output, ensure_ascii=False, indent=2), encoding='utf-8')
    return 0 if output['status'] == 'PASS' else 1


if __name__ == '__main__':
    raise SystemExit(main())
