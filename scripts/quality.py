"""Content-bound review, bounded debugging and scoped, advisory lessons.

These controls check recorded evidence and ordering, not the truth of an AI claim.
Semantic review and execution provenance must come from the actual operator.
"""
from pathlib import PurePosixPath
from functools import partial
from operator import itemgetter
import json
import re
import unicodedata
import tasker as t

FINAL = ('SOLUTION.md', 'TRACEABILITY.md', 'FAILURE_REGISTER.md', 'BUILD_HANDOFF.md', 'review/FINDINGS.md', 'review/COVERAGE.md')
SLUG = re.compile(r'[a-z][a-z0-9-]{0,59}\Z')
IDENTITY_VERSION = 2
METHOD_FILES = ('AGENTS.md', 'DECISIONS.md', 'START_HERE.md', 'TASKER.md', 'stages/01-draft.md', 'stages/02-review-repair.md', 'docs/DEBUG-LEARNING.md', 'docs/RECORDS.md', 'docs/EXPERTS-TOOLS.md', 'docs/SOFTWARE-ROUTE.md', 'scripts/tasker.py', 'scripts/quality.py', 'docs/DECISIONS.md', 'docs/FILES.md', 'docs/REVIEW_RECORDS.md', 'docs/DEBUG_RECORDS.md', 'docs/LESSON_RECORDS.md')


require = t.require


def text(value):
    require(isinstance(value, str) and bool(value.strip()), 'A nonempty text value is required')
    return value.strip()


def identity(value):
    """Exact identity: preserve operators, punctuation, case and internal spacing."""
    return unicodedata.normalize('NFC',text(value))


def ref(folder, name, source=False):
    require(isinstance(name,str) and name.strip(), 'A run-relative evidence/file path is required')
    name = t.managed_relative(folder, name, text_required=not source)
    raw = (folder/name).read_bytes()
    require((folder/name).stat().st_nlink == 1, 'Hard-linked evidence refused')
    return {'path': name, 'sha256': t.digest(raw)}


def refs(folder, names, source=False):
    return [ref(folder, n, source=source) for n in names]


def check_ref(folder, record):
    return ref(folder, record['path'],source=True) == record


def read_record(folder, name):
    ref(folder, name)
    value = t.read_json(folder/name)
    require(isinstance(value, dict), 'Record must be a JSON object')
    return value


def source_files(folder):
    names = ['REQUEST.md', 'sources.json']
    for source in t.read_json(folder/'sources.json'):
        path = source['managed_path']
        require(PurePosixPath(path).parts[0] in ('REQUEST.md', 'inputs'), 'Unexpected managed input')
        target = folder/path
        if target.is_dir():
            names.extend(path+'/'+n for n in t.inventory(target)['files'])
        else:
            names.append(path)
    result = {r['path']:r['sha256'] for r in refs(folder, sorted(set(names)),source=True)}
    return result


def validation_files(root,folder):
    result={'DECISIONS.md':ref(folder,'DECISIONS.md',source=True)['sha256']}
    for name in METHOD_FILES:
        t.safe_component((root/name).parent); t.safe_component(root/name)
        result['@root/'+name] = t.digest((root/name).read_bytes())
    return result


def frozen(root, folder, names):
    return {'sources':source_files(folder),
            'artifacts':{r['path']:r['sha256'] for r in refs(folder, names)},
            'validation':validation_files(root,folder)}


def release_current(root,folder,entry):
    release=entry['release']
    current = frozen(root, folder, ('DRAFT.md',))
    return (release['sources'] == current['sources']
            and release['artifacts'] == current['artifacts']
            and check_ref(folder,entry['released_traceability']))


def registered_integrity(root,folder,entry):
    return (entry['source_baseline']==source_files(folder)
            and check_ref(folder,entry['isolation_evidence'])
            and entry['context_inventory']==t.inventory(folder/'review/contexts'/entry['id'])
            and check_ref(folder,entry['observation']) and release_current(root,folder,entry))


def classify_change(root,folder,entry,data):
    current=validation_files(root,folder)
    prior=entry.get('closure',{}).get('final',{}).get('validation',entry.get('initial_validation'))
    change=data.get('change_classification')
    if change is not None:
        require(isinstance(change,dict),'Change classification must be an object')
        require(change.get('kind')!='material_owner_change',
                'Material owner scope/requirement change: amend the governing REQUEST/input source and obtain a new independent source interpretation')
        require(change.get('kind')=='engineering_or_operating_change','Unknown change classification')
        text(change.get('reason'))
        require(isinstance(change.get('affected_ids'),list) and change['affected_ids'],'Name affected IDs for the recheck')
        for identifier in change['affected_ids']:
            text(identifier)
        require(change.get('validation_signature')==t.digest(t.canonical(current).encode('utf-8')),
                'Recheck classification must bind the current validation signature from review status')
    require(current==prior or change is not None,
            'Decisions/method changed: original reviewers may recheck with explicit change_classification; material owner changes need new source interpretation')
    return change


def review_db(folder):
    value = t.read_json(folder/'review/access.json')
    require(isinstance(value.get('reviewers'), list), 'Invalid reviewer ledger')
    return value


def indexed(rows, key='id'):
    result = {row[key]: row for row in rows}
    require(len(rows) == len(result), 'Duplicate ' + key + ' in registry')
    return result


def review_registration(root, folder, db, data):
    name = text(data['id'])
    require(SLUG.fullmatch(name), 'Reviewer ID must be a safe slug')
    session = text(data['session'])
    require(all(r['id'] != name and r['session'] != session for r in db['reviewers']),
            'Reviewer ID/session already used; each reviewer needs its own context')
    require(session != text(data['author_session']), 'Draft author cannot be the fresh reviewer')
    require(data['kind'] in ('practitioner', 'outside', 'specialist'), 'Unknown review kind')
    require(isinstance(data['fresh_context_verified'], bool), 'Freshness must be explicit true or false')
    context = data['context']
    require(isinstance(context, list) and context and len(context) == len(set(context)),
            'Distinct initial source paths required')
    require('REQUEST.md' in context, 'Initial review needs the original request')
    for name_in_context in context:
        allowed = name_in_context in ('REQUEST.md', 'DECISIONS.md', 'sources.json')
        require(allowed or name_in_context.startswith('inputs/'),
                'Initial context may contain only original request, source copies and owner decisions')
    initial = refs(folder, context, source=True)
    canonical = {r['path'] for r in initial}
    require(len(canonical) == len(context), 'Duplicate canonical source paths')
    isolation = ref(folder, data['isolation_evidence'])
    return {'id': name, 'session': session, 'author_session': text(data['author_session']),
            'kind': data['kind'], 'perspective': text(data['perspective']), 'rationale': text(data['rationale']),
            'modeled': True, 'fresh_context_verified': data['fresh_context_verified'],
            'isolation_evidence': isolation, 'initial_sources': initial, 'source_baseline': source_files(folder),
            'initial_validation': validation_files(root, folder), 'registered_at': t.now()}


def prepare_context(folder, entry):
    context_root = folder / 'review/contexts' / entry['id']
    require(not context_root.exists(), 'Initial context already exists; preserved')
    t.safe_component(context_root.parent)
    sources = {}
    for record in entry['initial_sources']:
        name = record['path']
        require(name not in sources, 'Duplicate context source')
        source = folder / name
        t.safe_component(source)
        content = source.read_bytes()
        require(t.digest(content) == record['sha256'], 'Source changed before registration')
        sources[name] = content
    context_root.mkdir()
    for name, content in sources.items():
        destination = context_root / name
        destination.parent.mkdir(parents=True, exist_ok=True)
        with destination.open('xb') as out:
            out.write(content)
        require(t.digest(destination.read_bytes()) == t.digest(content), 'Context copy mismatch')
    t.atomic_json(context_root / 'MANIFEST.json', {'files': entry['initial_sources'], 'instruction':
        'Read only this context. Save independent observations before receiving draft, lessons, or other findings.'})
    inventory = t.inventory(context_root)
    require(set(inventory['files']) == set(sources) | {'MANIFEST.json'}, 'Unexpected context contents')
    entry['context_inventory'] = inventory


def close_review(root, folder, entry, args):
    require('release' in entry and check_ref(folder, entry['observation']),
            'Draft release/unchanged observation required')
    require(registered_integrity(root, folder, entry),
            'Released draft or saved original mapping changed; preserve original and review the actual revision')
    data = read_record(folder, args.record)
    require(data['session'] == entry['session'], 'Closure must identify the registered reviewer session')
    require(data['disposition'] in ('ready', 'blocked', 'provisional'), 'Unknown design disposition')
    require(isinstance(data['open_ids'], list), 'Open IDs must be explicit')
    if data['disposition'] == 'ready':
        require(not data['open_ids'], 'Ready cannot carry unresolved mandatory IDs')
        require(entry['fresh_context_verified'], 'Unverified freshness cannot claim ready')
    require(all(isinstance(key, str) for key in data['open_ids']), 'Invalid open ID')
    require(len(set(data['open_ids'])) == len(data['open_ids']), 'Duplicate open ID')
    report = ref(folder, data['report'])
    require(report['path'] != entry['observation']['path'], 'Keep closure separate from initial observation')
    classification = classify_change(root, folder, entry, data)
    history = entry.setdefault('closure_history', [])
    require(isinstance(history, list), 'Invalid closure history')
    closure = {'report': report, 'disposition': data['disposition'],
               'open_ids': data['open_ids'], 'final': frozen(root, folder, FINAL), 'at': t.now(),
               'change_classification': classification}
    require(check_ref(folder, report), 'Report changed during closure')
    history.append(closure)
    entry['closure'] = closure


def review(root, folder, args):
    if args.action == 'status':
        return review_status(root, folder)
    db = review_db(folder)
    if args.action == 'prepare':
        entry = review_registration(root, folder, db, read_record(folder, args.record))
        prepare_context(folder, entry)
        db['reviewers'].append(entry)
    else:
        reviewers = indexed(db['reviewers'])
        require(args.reviewer in reviewers, 'Unknown or duplicated reviewer ID')
        entry = reviewers[args.reviewer]
        require(entry['source_baseline'] == source_files(folder),
                'Sources changed; register a new review context for affected revision')
        require(entry['context_inventory'] == t.inventory(folder / 'review/contexts' / entry['id']),
                'Initial review context changed')
        if args.action == 'observe':
            require('observation' not in entry and 'release' not in entry,
                    'Initial observation already recorded; preserved')
            entry['observation'] = ref(folder, args.file)
            entry['observed_at'] = t.now()
        elif args.action == 'release':
            require('observation' in entry and check_ref(folder, entry['observation']),
                    'Save unchanged initial observations before draft release')
            require('release' not in entry, 'Draft already released; preserve the release record')
            trace = ref(folder, 'TRACEABILITY.md')
            released = folder / 'review/releases'
            released.mkdir(exist_ok=True)
            trace_path = released / (entry['id'] + '-TRACEABILITY.md')
            with trace_path.open('xb') as out:
                out.write((folder / trace['path']).read_bytes())
            entry['released_traceability'] = ref(folder, trace_path.relative_to(folder).as_posix())
            entry['release'] = frozen(root, folder, ('DRAFT.md',))
            entry['released_at'] = t.now()
        elif args.action == 'close':
            close_review(root, folder, entry, args)
    t.atomic_json(folder / 'review/access.json', db)
    return {'reviewer': entry['id'], 'action': args.action, 'record_saved': True}


def review_status(root, folder):
    sources = source_files(folder)
    rows, governing, kinds = [], [], set()
    for entry in review_db(folder)['reviewers']:
        closure = entry.get('closure', {})
        try:
            valid = bool(closure) and registered_integrity(root, folder, entry)
            valid = valid and check_ref(folder, closure['report'])
            valid = valid and closure['final'] == frozen(root, folder, FINAL)
        except (KeyError, OSError, ValueError, t.SafetyError):
            valid = False
        reason = 'Content-bound closure current' if valid else 'Missing or changed source/review evidence'
        current = entry['source_baseline'] == sources
        rows.append({'id': entry['id'], 'session': entry['session'], 'kind': entry['kind'],
                     'governing_revision': current, 'current': valid, 'reason': reason,
                     'fresh_context_verified': entry['fresh_context_verified'],
                     'disposition': closure.get('disposition')})
        if current:
            kinds.add(entry['kind'])
            governing.append((valid, entry['fresh_context_verified'], closure.get('disposition')))
    blockers = debug_status(folder)['blockers']
    required = {'practitioner', 'outside'} <= kinds
    complete = all((required, all(map(itemgetter(0), governing))))
    ready = all((complete, not blockers, set(governing) == {(True, True, 'ready')}))
    return {'reviewers': rows, 'review_complete': complete, 'ready_for_implementation': ready,
            'validation_signature': t.digest(t.canonical(validation_files(root, folder)).encode('utf-8')),
            'debug_blockers': blockers, 'product_implemented': False,
            'limit': 'Content/order checks verify recorded artifacts, not truthful execution or OS-level isolation.'}


def claim_status(root, folder, state, status=None):
    result = {'review_complete': (review_status(root, folder) if status is None else status)['review_complete'],
              'user_validated': False, 'owner_approved': False}
    keys = set(result)
    keys.remove('review_complete')
    pending = set(filter(state.get, keys))
    latest = {}
    # Resolve the most recent assertion before checking the binding.
    # A stale assertion must never expose an older successful one.
    for entry in reversed(state.get('claim_evidence', [])):
        asserted = set(filter(entry.get, pending))
        latest.update(dict.fromkeys(asserted, entry))
        pending.difference_update(asserted)
        if not pending:
            break
    try:
        binding = frozen(root, folder, FINAL)
    except (OSError, KeyError, ValueError, t.SafetyError):
        return result
    for key, entry in latest.items():
        try:
            require(entry.get('binding') == binding, 'Stale evidence')
            result[key] = check_ref(folder, entry['artifact'])
        except (OSError, KeyError, ValueError, t.SafetyError):
            result[key] = False
    return result


def debug_status(folder):
    rows = []
    blockers = []
    path = folder / 'debug.json'
    db = t.read_json(path) if path.exists() else {'format': 1, 'issues': []}
    for issue in db['issues']:
        try:
            current = all(check_ref(folder, r) for r in issue['evidence'] + issue.get('continuation_evidence', []))
        except (OSError, ValueError, t.SafetyError):
            current = False
        row = {'id': issue['id'], 'status': issue['status'], 'evidence_current': current,
               'affected_ids': issue['affected_ids'], 'rounds': issue['rounds']}
        rows.append(row)
        if issue['severity'] == 'blocker' and (row['status'] != 'resolved' or not current):
            blockers.append(row)
    return {'issues': rows, 'blockers': blockers,
            'instruction': 'Only affected IDs are blocked; continue independent authorized work.'}


def debug_continuation(folder, data, history, evidence):
    continuation = data.get('continuation', {})
    require(continuation.get('kind') in ('new_evidence', 'failed_check', 'material_assumption'),
            'A concrete continuation trigger is required')
    text(continuation.get('detail'))
    seen = set()
    for old in history:
        seen.update(r['sha256'] for r in old['evidence'] + old.get('continuation_evidence', []))
    novel = {r['sha256'] for r in evidence} - seen
    if continuation['kind'] == 'new_evidence':
        require(novel, 'No new evidence content: copying, renaming, reordering or replaying proof does not justify another round')
        return []
    distinction = refs(folder, continuation.get('distinction', []))
    require(novel or {r['sha256'] for r in distinction} - seen,
            'Changed check/material assumption needs a concrete new distinguishing record; unchanged supporting evidence may remain')
    return distinction


def debug_progress(folder, data, evidence, args, previous):
    history = []
    require(isinstance(data['id'], str), 'Invalid debug ID')
    rounds = 0
    budget = 3
    extensions = []
    if previous:
        history = previous.get('history', []) + [{k: v for k, v in previous.items() if k != 'history'}]
        rounds = previous['rounds']
        budget = previous.get('round_budget', 3)
        extensions = list(previous.get('extension_decisions', []))
    distinction = []
    if data['status'] == 'investigating':
        rounds += 1
        if previous:
            distinction = debug_continuation(folder, data, history, evidence)
    require(all((type(budget) is int, budget >= 3)), 'Invalid investigation budget')
    if rounds > budget:
        decision = args.extend_decision
        require(decision and decision in (folder / 'DECISIONS.md').read_text(encoding='utf-8'),
                'Investigation budget reached; record an explicit owner extension decision or leave affected scope pending')
        require(decision not in extensions, 'This extension decision was already consumed; a new actual owner extension is required')
        extensions.append(decision)
        budget += 1
    return {**data, 'evidence': evidence, 'rounds': rounds, 'round_budget': budget,
            'continuation_evidence': distinction, 'extension_decisions': extensions, 'at': t.now(), 'history': history}


def debug(folder, args):
    if args.action == 'status':
        return debug_status(folder)
    data = read_record(folder, args.record)
    require(re.fullmatch(r'DBG-\d{3,}', text(data['id'])), 'Use stable DBG-001 style IDs')
    require(data['status'] in ('investigating', 'resolved', 'backlog'), 'Unknown debug status')
    require(data['severity'] in ('blocker', 'advisory'), 'Unknown debug severity')
    require(all((isinstance(data['affected_ids'], list), data['affected_ids'])), 'Affected IDs required')
    require((data['severity'], data['status']) != ('blocker', 'backlog'), 'Mandatory blockers cannot be hidden in backlog')
    for key in ('expected', 'observed', 'cause', 'next_action'):
        text(data[key])
    evidence = refs(folder, data['evidence'])
    require(evidence, 'Observed issue needs evidence')
    if data['status'] == 'resolved':
        for key in ('correction', 'verification', 'valid_case', 'failure_case'):
            text(data[key])
        require(data.get('cause_confirmed') is True, 'Resolution needs confirmed cause; otherwise retain hypothesis')
    path = folder / 'debug.json'
    db = t.read_json(path) if path.exists() else {'format': 1, 'issues': []}
    issues = indexed(db['issues'])
    previous = issues.pop(data['id'], None)
    item = debug_progress(folder, data, evidence, args, previous)
    db['issues'] = [*issues.values(), item]
    t.atomic_json(folder / 'debug.json', db)
    return {'issue': data['id'], 'status': data['status'], 'rounds': item['rounds'],
            'remaining_rounds': item['round_budget'] - item['rounds'], 'lesson_promotion_required': False}


def scope(value):
    require(isinstance(value,dict) and value, 'Explicit nonempty applicability facts required; no universal default')
    result={identity(k):identity(v) for k,v in value.items()}
    require(len(result)==len(value),'Applicability keys collide after normalization')
    return result


def lesson_signature(item):
    value={k:item[k] for k in ('family','trigger','action','scope','exclude','limits','evidence')}
    value.update(identity_version=item.get('identity_version',0),author_sessions=item.get('author_sessions',[]))
    return t.digest(t.canonical(value).encode('utf-8'))


def context_current(root, record):
    try:
        require(t.ID.fullmatch(record['run']), 'Invalid context run identity')
        path = record['path']
        pure = PurePosixPath(path)
        require(len(pure.parts) == 3 and pure.parts[:2] == ('review', 'contexts') and SLUG.fullmatch(pure.parts[2]),
                'Invalid registered context path')
        folder = root / 'runs' / record['run']
        if folder.exists():
            t.run_path(root, record['run'])
            return t.inventory(folder / path) == record['inventory']
        return archived_match(root, record, True)
    except (OSError, KeyError, ValueError, t.SafetyError):
        return False


def archived_match(root, record, context):
    run_id = record['run']
    path = record['path']
    prefix = path + '/'
    for receipt in (root / 'archives').glob('*.zip.json'):
        t.safe_component(receipt)
        value = t.read_json(receipt)
        location = 'archives/' + receipt.name[:-5]
        require(value.get('location') == location, 'Archive receipt path mismatch')
        if value.get('source_id') != run_id:
            continue
        whole = value['inventory']
        if context:
            files = {n[len(prefix):]: v for n, v in whole['files'].items() if n.startswith(prefix)}
            directory = re.compile(re.escape(prefix)).match
            dirs = [n[len(prefix):] for n in filter(directory, whole['dirs'])]
            matches = dict(files=files, dirs=dirs) == record['inventory']
        else:
            expected = whole['files'].get(path, {})
            matches = expected.get('sha256') == record['sha256']
        if matches:
            archive = root / location
            t.safe_component(archive)
            actual = t.verify_zip(archive, whole)
            return actual == value['sha256']
    return False


def evidence_current(root, item):
    try:
        for record in item['evidence']:
            require(t.ID.fullmatch(record['run']), 'Invalid evidence run identity')
            folder = root / 'runs' / record['run']
            if folder.exists():
                t.run_path(root, record['run'])
                require(check_ref(folder, {k: record[k] for k in ('path', 'sha256')}), 'Evidence changed')
            else:
                require(archived_match(root, record, False), 'Original evidence unavailable after deletion')
        return True
    except (OSError, KeyError, ValueError, t.SafetyError):
        return False


def active_lesson(root,item):
    return (item['status']=='accepted' and item.get('identity_version')==IDENTITY_VERSION
            and item.get('accepted_signature')==lesson_signature(item)
            and item.get('accepted_metadata_signature')==t.digest(t.canonical({
                'acceptance':item.get('acceptance'),'conflicts':item.get('conflicts')}).encode('utf-8'))
            and evidence_current(root,item) and evidence_current(root,{'evidence':item.get('acceptance',{}).get('evidence',[])})
            and bool(item.get('acceptance',{}).get('evidence'))
            and context_current(root,item.get('acceptance',{}).get('context',{})))


def similar(db, item):
    # Normalize once per eligible lesson. Keep exact identity separate from word overlap.
    query = text(item['trigger'] + ' ' + item['action'])
    words = set(re.findall(r'\w+', unicodedata.normalize('NFKC', query).casefold()))
    require(words, 'Normalized text must contain a word or number')
    result = []
    for other in db['lessons']:
        if other['id'] == item.get('id') or other['status'] in ('retired', 'superseded'):
            continue
        value = text(other['trigger'] + ' ' + other['action'])
        terms = set(re.findall(r'\w+', unicodedata.normalize('NFKC', value).casefold()))
        require(terms, 'Normalized text must contain a word or number')
        overlap = len(words & terms)
        if other['family'] == item['family'] or 3 * overlap >= len(words) + len(terms):
            result.append(other['id'])
    return result


def save_candidate(db, folder, args, data, fingerprints):
    item = dict(family=identity(text(data['family'])), trigger=identity(text(data['trigger'])),
                action=identity(text(data['action'])), limits=identity(text(data['limits'])))
    item['scope'] = scope(data['scope'])
    require(isinstance(data['exclude'], list), 'Exclusions must be explicit')
    item['exclude'] = list(map(scope, data['exclude']))
    item['evidence'] = [{'run': args.id, **r} for r in refs(folder, data['evidence'])]
    require(item['evidence'], 'Lesson needs actual evidence; a transcript anecdote alone is not a validated fix')
    item['author_session'] = text(data['author_session'])
    item['author_sessions'] = [item['author_session']]
    item['identity_version'] = IDENTITY_VERSION
    key = item.copy()
    for k in ('evidence', 'author_session', 'author_sessions'):
        del key[k]
    item['fingerprint'] = t.digest(t.canonical(key).encode('utf-8'))
    fingerprint = item['fingerprint']
    existing = fingerprints.get(fingerprint)
    unchanged = False
    if existing:
        combined = list({t.canonical(r): r for r in existing['evidence'] + item['evidence']}.values())
        unchanged = combined == existing['evidence']
        if not unchanged:
            target = existing.copy()
            db['lessons'][db['lessons'].index(existing)] = target
            existing = target
            existing['evidence'] = combined
            existing['status'] = 'candidate'
            existing['author_sessions'] = sorted(set(existing['author_sessions'] + [item['author_session']]))
            existing.pop('accepted_signature', None)
        target = existing
    else:
        number = max([int(i['id'][4:]) for i in db['lessons']] + [0]) + 1
        item.update(id='LSN-' + str(number).zfill(3), status='candidate', created_at=t.now())
        db['lessons'].append(item)
        target = item
    result = {'id': target['id'], 'exact_duplicate_merged': existing is not None,
              'possible_related': similar(db, target), 'status': target['status'], 'signature': lesson_signature(target)}
    return result, unchanged


def match_lessons(root, folder, db, args):
    facts = scope(read_record(folder, args.facts))
    matched = []
    skipped = []
    for item in db['lessons']:
        applicable = all(facts.get(k) == v for k, v in item['scope'].items())
        excluded = any(all(facts.get(k) == v for k, v in e.items()) for e in item['exclude'])
        if not applicable:
            continue
        if excluded or not active_lesson(root, item):
            skipped.append({'id': item['id'], 'reason': 'Excluded, unaccepted or stale evidence/review'})
        else:
            matched.append({'id': item['id'], 'trigger': item['trigger'], 'action': item['action'],
                            'limits': item['limits'], 'conflicts': item.get('conflicts', [])})
    return {'suggestions': matched, 'skipped': skipped,
            'authority': 'Advisory; current requirements and owner decisions govern.',
            'semantic_limit': 'Facts must be inventoried honestly; matching is conditional exact matching, not inferred applicability.'}


def accept_lesson(root, folder, db, item, data, args):
    require(item['status'] == 'candidate', 'Only a candidate can be accepted')
    require(item.get('identity_version') == IDENTITY_VERSION and item.get('author_sessions'),
            'Legacy lesson identity/contributor provenance is unverified; preserve history and create a reviewed candidate from original evidence')
    require(evidence_current(root, item), 'Candidate evidence missing/changed')
    reviewers = indexed(review_db(folder)['reviewers'])
    require(data['reviewer'] in reviewers, 'Unknown or duplicated reviewer ID')
    entry = reviewers[data['reviewer']]
    require(all((entry['fresh_context_verified'], 'release' in entry)) and registered_integrity(root, folder, entry),
            'Fresh registered reviewer with saved observation and draft release required')
    require(entry['session'] not in item['author_sessions'], 'Any lesson/evidence contributor cannot approve that canonical lesson')
    classification = classify_change(root, folder, entry, data)
    require(data['signature'] == lesson_signature(item), 'Lesson changed since review')
    report = ref(folder, data['report'])
    require(data.get('sanitized') is True, 'Explicit sanitized-content review required; raw private evidence stays local')
    related = set(similar(db, item))
    dispositions = data['related_dispositions']
    require(isinstance(dispositions, dict) and set(dispositions) == related,
            'Disposition required for every related/possible duplicate lesson')
    for value in dispositions.values():
        text(value)
    conflicts = data['conflicts']
    require(isinstance(conflicts, list), 'Conflicts must be explicit')
    known = {i['id'] for i in db['lessons']} - {item['id']}
    for conflict in conflicts:
        require(conflict['id'] in known, 'Unknown/self conflict')
        text(conflict['reason'])
        text(conflict['applicability_difference'])
    evidence = (report, entry['isolation_evidence'], entry['observation'], ref(folder, args.record),
                ref(folder, 'DRAFT.md'), entry['released_traceability'])
    item.update(status='accepted', accepted_signature=lesson_signature(item), last_validated=t.now(),
                acceptance={'reviewer_session': entry['session'], 'report': {'run': args.id, **report},
                            'evidence': [{'run': args.id, **r} for r in evidence],
                            'context': {'run': args.id, 'path': 'review/contexts/' + entry['id'],
                                        'inventory': entry['context_inventory']},
                            'change_classification': classification, 'related_dispositions': dispositions},
                conflicts=conflicts)
    item['accepted_metadata_signature'] = t.digest(t.canonical({
        'acceptance': item['acceptance'], 'conflicts': item['conflicts']}).encode('utf-8'))


def use_lesson(root, folder, item, data, args):
    require(active_lesson(root, item), 'Lesson is unaccepted or stale')
    facts = scope(read_record(folder, args.facts))
    require(all(facts.get(k) == v for k, v in item['scope'].items()), 'Lesson does not match inventoried facts')
    text(data['reason'])
    text(data['affected_ids'])
    require(data['decision'] in ('apply', 'exception', 'reject'), 'Choose apply, exception or reject')
    excluded = any(all(facts.get(k) == v for k, v in e.items()) for e in item['exclude'])
    require(not excluded or data['decision'] != 'apply', 'Excluded context cannot apply this lesson')
    local = folder / 'learning.json'
    uses = t.read_json(local) if local.exists() else {'uses': []}
    uses['uses'].append({**data, 'id': item['id'], 'signature': lesson_signature(item), 'facts': facts, 'at': t.now()})
    t.atomic_json(local, uses)
    return {'recorded': True, 'shared_lesson_changed': False,
            'authority': 'Run-local rationale; requirements remain authoritative.'}


def modify_lesson(root, folder, db, index, data, args):
    require(args.lesson in index, 'Unknown lesson')
    item = index[args.lesson]
    require(args.action in ('accept', 'use', 'retire', 'supersede'), 'Unknown registry action')
    if args.action == 'use':
        return use_lesson(root, folder, item, data, args)
    previous = item.copy()
    if args.action == 'accept':
        accept_lesson(root, folder, db, item, data, args)
    else:
        text(data['reason'])
        if args.action == 'supersede':
            replacement = index.get(data['replacement'])
            require(replacement, 'Replacement must be a distinct current accepted lesson')
            require(replacement['id'] != item['id'], 'Replacement must be a distinct current accepted lesson')
            require(active_lesson(root, replacement), 'Replacement must be a distinct current accepted lesson')
            item['superseded_by'] = replacement['id']
        item.update(status={'retire': 'retired', 'supersede': 'superseded'}[args.action], reason=data['reason'])
    result = {'id': item['id'], 'status': item['status']}
    require(item['id'] == previous['id'], 'Lesson identity changed during update')
    path = root / 'learning/lessons.json'
    t.safe_component(path.parent)
    t.safe_component(path)
    db['history'].append({'at': t.now(), 'action': args.action, 'run': args.id,
                          **result, 'previous': previous})
    t.atomic_json(path, db)
    return result


def lessons(root, folder, args):
    path=root/'learning/lessons.json'; t.safe_component(path.parent); t.safe_component(path)
    db=t.read_json(path)
    require(all((db.get('format')==1, isinstance(db.get('lessons'),list))), 'Invalid lesson registry')
    index = indexed(db['lessons'])
    fingerprints = {}
    for item in db['lessons']:
        status = item['status']
        require(status in ('candidate','accepted','superseded','retired'), 'Unknown lesson status')
        if status in ('candidate', 'accepted'):
            fingerprints.setdefault(item.get('fingerprint'), item)
    if args.action == 'list':
        return {'lessons': [{'id': i['id'], 'family': i['family'], 'status': i['status'],
                             'identity_version': i.get('identity_version', 0), 'contributors': i.get('author_sessions', []),
                             'usable': active_lesson(root, i), 'scope': i['scope'],
                             'signature': lesson_signature(i)} for i in db['lessons']]}
    if args.action == 'match':
        return match_lessons(root, folder, db, args)
    data = read_record(folder, args.record)
    if args.action == 'candidate':
        result, unchanged = save_candidate(db, folder, args, data, fingerprints)
        if unchanged:
            return {**result, 'registry_changed': False}
        previous = index.get(result['id'])
        db['history'].append({'at': t.now(), 'action': args.action, 'run': args.id,
                              **result, 'previous': previous})
        t.atomic_json(path, db)
        return result
    else:
        return modify_lesson(root, folder, db, index, data, args)


def add_parsers(commands):
    p=commands.add_parser('review',help='Record source-only contexts, observations, draft release and final closure')
    p.add_argument('--id',required=True)
    p.add_argument('--action',required=True,choices=['prepare','observe','release','close','status'])
    p.add_argument('--reviewer',
                   help='Registered reviewer ID for observe, release or close')
    p.add_argument('--record',
                   help='Run-relative JSON record for this action')
    p.add_argument('--file',
                   help='Run-relative path to the initial observation')
    p=commands.add_parser('debug',help='Record evidence and bounded investigation; no mandatory lesson promotion')
    p.add_argument('--id',required=True)
    p.add_argument('--action',required=True,choices=['record','status'])
    p.add_argument('--record',
                   help='Run-relative JSON record for this action')
    p.add_argument('--extend-decision',
                   help='Reference to an unused investigation extension decision')
    p=commands.add_parser('lessons',help='Candidate, review, retrieve and apply scoped advisory lessons')
    p.add_argument('--id')
    p.add_argument('--action',required=True,choices=['list','candidate','accept','match','use','retire','supersede'])
    p.add_argument('--record',
                   help='Run-relative JSON record for this action')
    p.add_argument('--lesson',
                   help='Lesson ID for accept, use, retire or supersede')
    p.add_argument('--facts',
                   help='Run-relative applicability facts for match or use')


def dispatch(root, args):
    operations = {'review': partial(review, root), 'debug': debug, 'lessons': partial(lessons, root)}
    require(args.command in operations, 'Unknown quality command')
    operation = operations[args.command]
    action = (args.command, args.action)
    if action == ('lessons', 'list'):
        folder = t.run_path(root, args.id) if args.id else None
        return operation(folder, args)
    require(args.id, 'This action requires --id')
    if action in (('review', 'status'), ('debug', 'status'), ('lessons', 'match')):
        folder = t.run_path(root, args.id)
        return operation(folder, args)
    writes = {
        'review': {'prepare', 'observe', 'release', 'close'},
        'debug': {'record'},
        'lessons': {'candidate', 'accept', 'use', 'retire', 'supersede'},
    }
    require(args.action in writes[args.command], 'Unsupported mutation')
    if action not in (('review', 'observe'), ('review', 'release')):
        require(args.record, 'This action needs --record run-relative.json')
    if action == ('lessons', 'use'):
        require(args.facts, 'Lesson use requires inventoried facts')
    with t.writer(root):
        folder = t.run_path(root, args.id)
        return operation(folder, args)
