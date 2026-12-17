"""Derive a diagnostic inventory from existing requirements; never add a requirement input."""
from pathlib import Path
import hashlib
import re

OUTPUT = 'reports/requirements/dynamic-security-targets.json'
DEFAULT_SOURCES = {
    'functional': 'docs/requirements/functional_requirements.md',
    'non_functional': 'docs/requirements/non_functional_requirements.md',
    'ui': 'docs/requirements/ui_report_requirements.md',
}


def tables(text):
    lines = text.splitlines()
    for i in range(len(lines) - 1):
        if not lines[i].strip().startswith('|') or not re.fullmatch(r'[\s|:-]+', lines[i+1]):
            continue
        header = [c.strip() for c in re.split(r'(?<!\\)\|', lines[i].strip().strip('|'))]
        for line in lines[i+2:]:
            if not line.strip().startswith('|'):
                break
            cells = [c.strip().replace('\\|', '|') for c in re.split(r'(?<!\\)\|', line.strip().strip('|'))]
            if len(cells) != len(header):
                raise ValueError('Malformed source requirement table')
            yield dict(zip(header, cells))


def derive(root, sources=None):
    sources = sources or DEFAULT_SOURCES
    texts = {}
    for name, relative in sources.items():
        path = (root / relative).resolve()
        if not path.is_relative_to(root.resolve()):
            raise ValueError('Requirement source escapes repository')
        texts[name] = path.read_text(encoding='utf-8-sig')
    functional_rows = list(tables(texts['functional']))
    actors = {}
    for row in functional_rows:
        if {'ID', '利用者区分', '認証要否'} <= row.keys() and re.fullmatch(r'ACT-\d+', row['ID']):
            name = row['利用者区分']
            role = 'ANONYMOUS' if row['認証要否'] == '不要' else {'購入者': 'BUYER', '管理者': 'ADMIN'}.get(name, row['ID'].replace('-', '_'))
            actors[row['ID']] = {'name': name, 'role': role}
    if not actors:
        raise ValueError('Actor/authentication definitions could not be derived from existing requirements')
    targets = []
    # This document format explicitly states that its screen-operated functions expose the same Web API.
    api_same_as_screen = bool(re.search(r'(?:同じ機能を提供する\s*Web\s*API|画面と\s*Web\s*API\s*は同一)', texts['functional']))
    for row in functional_rows:
        if not {'ID', '機能名', '起動方式', '利用者区分'} <= row.keys() or not re.fullmatch(r'FR-\d+', row['ID']):
            continue
        if row['起動方式'] != '画面操作':
            continue
        if not api_same_as_screen:
            raise ValueError('API exposure must be explicit in the existing requirements; Agent must derive the inventory from its actual format')
        # Parenthesised success-state actors do not change the initiating actor of the operation.
        initiating = row['利用者区分'].split('（', 1)[0]
        ids = re.findall(r'ACT-\d+', initiating)
        if not ids or any(a not in actors for a in ids):
            raise ValueError('API initiating actors are missing/unknown')
        roles = list(dict.fromkeys(actors[a]['role'] for a in ids))
        targets.append({'target_id': 'API-' + row['ID'], 'kind': 'API', 'role': roles[0],
                        'requirement_ids': [row['ID']], 'required_surface_ids': [], 'required_roles': roles})
    for row in tables(texts['ui']):
        if not {'ID', '画面名', '利用者区分'} <= row.keys() or not re.fullmatch(r'SCR-\d+', row['ID']):
            continue
        roles = [value['role'] for value in actors.values() if value['name'] in row['利用者区分']]
        roles = list(dict.fromkeys(roles))
        if not roles:
            raise ValueError('Screen actors could not be derived from the existing requirements')
        identifier = row['ID']
        surfaces = sorted(set(re.findall(r'(?<![A-Za-z0-9_-])' + re.escape(identifier) + r'-OP\d+(?![A-Za-z0-9_-])', texts['ui'])))
        targets.append({'target_id': 'SCREEN-' + identifier, 'kind': 'SCREEN', 'role': roles[0],
                        'requirement_ids': [identifier], 'required_surface_ids': surfaces,
                        'allow_error_screen': row['画面名'] == 'エラー', 'required_roles': roles})
    if not any(t['kind'] == 'API' for t in targets) or not any(t['kind'] == 'SCREEN' for t in targets):
        raise ValueError('A complete screen/API inventory could not be generated from existing sources')
    if len({t['target_id'] for t in targets}) != len(targets):
        raise ValueError('Duplicate diagnostic target definitions in source requirements')
    return {'schema_version': 1, 'generated_by': 'dynamic_security_targets.derive',
            'source_hashes': {p: hashlib.sha256((root/p).read_bytes()).hexdigest() for p in sources.values()},
            'targets': sorted(targets, key=lambda t: t['target_id'])}
