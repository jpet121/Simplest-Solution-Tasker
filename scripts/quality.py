"""Evidence is valid only for the sources and artifacts the reviewer actually saw."""
from pathlib import Path
from unicodedata import normalize
import re
import shutil
import zipfile
import tasker as t
from tasker import require, read_json, atomic_json, signature

LEDGER='review/access.json'
FINAL=(t.OUTPUT,'TRACEABILITY.md','FAILURE_REGISTER.md','BUILD_HANDOFF.md','review/FINDINGS.md','review/COVERAGE.md')
ISSUES='debug.json'


def text(s):
    require(isinstance(s,str) and s.strip(),'Expected meaningful text')
    return normalize('NFC',s.strip())


def strings(items):
    require(isinstance(items,list) and items,'Expected a nonempty list')
    return list(map(text,items))


def ref(d,p,source=False):
    name=t.managed_relative(d,p,not source)
    return dict(path=name,sha256=t.file_record(d/name)['sha256'])


def refs(d,names):
    return [ref(d,x) for x in strings(names)]


def intact(d,record):
    try:
        return record['sha256']==ref(d,record['path'],True)['sha256']
    except (OSError,ValueError,KeyError):
        return False


def review_db(d):
    return read_json(d/LEDGER) if (d/LEDGER).exists() else {'reviewers':[]}


def source_files(d):
    names={'REQUEST.md','sources.json'}
    for row in read_json(d/'sources.json'):
        key=t.relative(row['managed_path'])
        require(key=='REQUEST.md' or key.startswith('inputs/'),'Unexpected source location')
        if row.get('kind')=='directory':
            names.update(key+'/'+p for p in t.inventory(d/key)['files'])
        else:
            names.add(key)
    return {name:ref(d,name,True)['sha256'] for name in sorted(names)}


def validation_files(root,d):
    from scaffold import PROGRAM
    values={'DECISIONS.md':ref(d,'DECISIONS.md',True)['sha256']}
    for file in PROGRAM:
        if file.endswith('.py') or file.endswith('.md'):
            values['@root/'+file]=ref(root,file,True)['sha256']
    return values


def artifacts(d,files):
    return {name:ref(d,name)['sha256'] for name in files}


def classify_change(root,d,row,data):
    value=data.get('change_classification')
    if value is None:
        require(row.get('initial_validation')==validation_files(root,d),'Record a current recheck or prepare fresh review')
        return
    require(value['kind']=='engineering_or_operating_change','Obtain a new independent source reading')
    strings(value['affected_ids'])
    text(value['reason'])
    require(value['validation_signature']==signature(validation_files(root,d)),'Validation changed')


def registered(d,row):
    context=d/'review/contexts'/t.relative(row['id'])
    return (row.get('fresh_context_verified') is True and row['session']!=row['author_session']
            and intact(d,row['isolation_evidence']) and t.inventory(context)==row['context_inventory'])


def release_current(root,d,row):
    try:
        return (row['release']['sources']==source_files(d) and registered(d,row)
                and intact(d,row['observation']) and intact(d,row['released_traceability'])
                and row['release']['artifacts']==artifacts(d,['DRAFT.md']))
    except (KeyError,ValueError,OSError):
        return False


def review_row(root,d,r,sources,validation,cycle):
    closure=r.get('closure',{})
    same=r.get('source_baseline')==sources
    current=False
    if same and closure and release_current(root,d,r) and intact(d,closure['report']):
        try:
            current=(closure.get('review_cycle',0)==cycle and closure['final']==dict(
                sources=sources,validation=validation,artifacts=artifacts(d,FINAL)))
        except (ValueError,OSError,KeyError):
            pass
    return dict(id=r['id'],session=r['session'],kind=r['kind'],governing_revision=same,
                     current=current,disposition=closure.get('disposition'),open_ids=closure.get('open_ids',[]))


def readiness(relevant):
    if not {'outside','practitioner'}<={r['kind'] for r in relevant}:
        return False,False
    for r in relevant:
        if not r['current'] or r['disposition'] not in ('ready','provisional'):
            return False,False
    return True,all(r['disposition']=='ready' and not r['open_ids'] for r in relevant)


def review_status(root,d):
    state=read_json(d/'state.json')
    blockers=debug_status(d)['blockers']
    ledger=review_db(d)
    validation=validation_files(root,d)
    sources=source_files(d)
    cycle=state.get('review_cycle',0)
    rows=[]
    for r in ledger['reviewers']:
        rows.append(review_row(root,d,r,sources,validation,cycle))
    complete=ready=False
    if not blockers:
        complete,ready=readiness([r for r in rows if r['governing_revision']])
    return dict(protocol=2,reviewers=rows,review_complete=complete,
                debug_blockers=blockers,validation_signature=signature(validation),
                binding=signature([cycle,ledger,validation,sources]),ready_for_implementation=ready,
                product_implemented=False)


def status_summary(status):
    result=status.copy()
    rows=result.pop('reviewers')
    return dict(result,reviewer_count=len(rows),needs_attention=[r['id'] for r in rows if not r['current']])


def prepare(root,d,db,data):
    name=text(data['id'])
    require(re.fullmatch('[a-z][a-z0-9-]{0,59}',name),'Invalid reviewer ID')
    for k in ('author_session','session','perspective','rationale'):
        data[k]=text(data[k])
    require(data['kind'] in ('practitioner','outside','specialist'),'Unknown remit')
    require(type(data['fresh_context_verified']) is bool,'Declare isolation')
    require(data['session']!=data['author_session'],'Reviewer cannot be author')
    for other in db['reviewers']:
        require(name!=other['id'] and data['session'] not in (other['session'],other['author_session']),
                'Use a distinct reviewer ID and session')
    source=source_files(d)
    paths=set(strings(data['context']))
    require('REQUEST.md' in paths and paths<=set(source)|{'DECISIONS.md'},'Select inventoried sources only')
    evidence=ref(d,data['isolation_evidence'])
    folder=d/'review/contexts'/name
    folder.mkdir(parents=True)
    initial=[]
    for p in sorted(paths|{'sources.json'}):
        original=ref(d,p,True)
        target=folder/p
        target.parent.mkdir(parents=True,exist_ok=True)
        shutil.copyfile(d/p,target)
        require(intact(folder,original),'Changed during context copy')
        initial.append(original)
    row={k:data[k] for k in ('id','kind','session','author_session','perspective','rationale','fresh_context_verified')}
    row.update(registered_at=t.now(),initial_sources=initial,source_baseline=source,
               initial_validation=validation_files(root,d),context_inventory=t.inventory(folder),isolation_evidence=evidence)
    db['reviewers'].append(row)
    return row


def lookup(items,name):
    matches=[item for item in items if item['id']==name]
    require(len(matches)==1,'Unknown or ambiguous identity')
    return matches[0]


def release_review(root,d,row):
    require('release' not in row and intact(d,row['observation']),'Save initial observations before release')
    require(row['initial_validation']==validation_files(root,d) and registered(d,row),'Registration changed')
    proof=artifacts(d,['DRAFT.md','TRACEABILITY.md'])
    name='review/releases/'+row['id']+'-TRACEABILITY.md'
    (d/name).parent.mkdir(exist_ok=True)
    with (d/name).open('xb') as stream:
        stream.write((d/'TRACEABILITY.md').read_bytes())
    require(ref(d,name)['sha256']==proof.pop('TRACEABILITY.md'),'Trace changed')
    row.update(released_traceability=ref(d,name),released_at=t.now(),
               release=dict(sources=row['source_baseline'],artifacts=proof,validation=row['initial_validation']))


def close_review(root,d,row,data):
    require(release_current(root,d,row) and data['session']==row['session'],'Release or reviewer mismatch')
    classify_change(root,d,row,data)
    require(data['disposition'] in ('ready','provisional','blocked') and isinstance(data['open_ids'],list),
            'Invalid disposition')
    if data['open_ids']:
        strings(data['open_ids'])
        require(data['disposition']!='ready','Resolve open findings')
    final=dict(artifacts=artifacts(d,FINAL),validation=validation_files(root,d),sources=source_files(d))
    if 'closure' in row:
        row.setdefault('closure_history',[]).append(row['closure'])
    row['closure']=dict(data,report=ref(d,data['report']),at=t.now(),final=final,
                        review_cycle=read_json(d/'state.json').get('review_cycle',0))


def review(root,d,a,data):
    db=review_db(d)
    if a.action=='status':
        result=review_status(root,d)
        return status_summary(result) if a.summary else result
    if a.action=='prepare':
        row=prepare(root,d,db,data)
    else:
        row=lookup(db['reviewers'],a.reviewer)
        require(row['source_baseline']==source_files(d),'Sources changed. Prepare a fresh reading.')
        if a.action=='observe':
            require('observation' not in row and a.file and a.file.startswith('review/observations/'),
                    'Supply a new reviewer observation')
            require(t.inventory(d/'review/contexts'/row['id'])==row['context_inventory'],'Reviewer context changed')
            row.update(observation=ref(d,a.file),observed_at=t.now())
        elif a.action=='release':
            release_review(root,d,row)
        else:
            close_review(root,d,row,data)
    atomic_json(d/LEDGER,db)
    return dict(reviewer=row['id'],action=a.action,context='review/contexts/'+row['id'])


def debug_continuation(d,data,history,evidence):
    if not history:
        return []
    info=data['continuation']
    text(info['detail'])
    require(info['kind'] in ('new_evidence','failed_check','material_assumption'),'Unsupported continuation')
    known={f['sha256'] for old in history for key in ('evidence','continuation_evidence') for f in old.get(key,[])}
    extra=refs(d,info['distinction']) if info.get('distinction') else []
    require(any(f['sha256'] not in known for f in evidence+(extra if info['kind']!='new_evidence' else [])),
            'New evidence or distinguishing observation required')
    return extra


def debug_status(d):
    issues=read_json(d/ISSUES)['issues'] if (d/ISSUES).exists() else []
    latest={row['id']:row for row in issues}
    blockers=[]
    for key,row in latest.items():
        if row['severity']=='blocker' and (row['status']!='resolved' or
             not all(intact(d,v) for v in row['evidence']+row.get('continuation_evidence',[]))):
            blockers.append(key)
    return dict(issues=issues,blockers=blockers)


def validate_issue(data):
    for key in ('id','expected','observed','cause','next_action'):
        text(data[key])
    strings(data['affected_ids'])
    require(data['status'] in ('investigating','resolved','backlog','blocked','open'),'Invalid issue state')
    require(data['severity'] in ('advisory','blocker'),'Invalid severity')
    require(re.fullmatch('DBG-[0-9]{3,}',data['id']),'Use a stable DBG-001 style ID')


def check_transition(d,a,data,history,rounds,extensions):
    if data['status']=='resolved':
        require(data['cause_confirmed'] is True,'Confirm the cause')
        for key in ('correction','verification','valid_case','failure_case'):
            text(data[key])
    if data['status']=='backlog':
        require(data['severity']=='advisory','Blockers cannot enter backlog')
    if history:
        require(data['severity']=='blocker' or history[-1]['severity']!='blocker','Keep blocker status')
    if rounds>3+len(extensions):
        key=text(a.extend_decision)
        require(key in (d/'DECISIONS.md').read_text(encoding='utf8') and
                key not in extensions,'Supply a new owner extension')
        extensions.append(key)


def issue_history(status,data):
    previous=next((v for v in status['issues'] if v['id']==data['id']),{})
    history=previous.get('history',[])+([{k:v for k,v in previous.items() if k!='history'}] if previous else [])
    rounds=previous.get('rounds',0)+int(data['status']=='investigating')
    extensions=list(previous.get('extension_decisions',[]))
    return history,rounds,extensions


def debug(d,a,data):
    status=debug_status(d)
    if a.action=='status':
        return status
    validate_issue(data)
    history,rounds,extensions=issue_history(status,data)
    check_transition(d,a,data,history,rounds,extensions)
    evidence=refs(d,data['evidence'])
    extra=debug_continuation(d,data,history,evidence) if data['status']=='investigating' else []
    row=dict(data,evidence=evidence,continuation_evidence=extra,extension_decisions=extensions,
             rounds=rounds,round_budget=3+len(extensions),history=history,at=t.now())
    others=[v for v in status['issues'] if v['id']!=data['id']]
    atomic_json(d/ISSUES,dict(format=1,issues=others+[row]))
    return dict(issue=data['id'],status=data['status'],rounds=rounds,
                remaining_rounds=row['round_budget']-rounds,lesson_promotion_required=False)


def archive_inventory(root,run):
    require(t.ID.fullmatch(run),'Invalid evidence owner')
    path,=(root/'archives').glob(run+'-*.zip')
    receipt=t.receipt_for(path)
    require(receipt['id']==run and t.file_record(path)==receipt['archive'],'Archive evidence changed')
    t.verify_zip(path,receipt['inventory'])
    return receipt['inventory']


def context_current(root,record):
    try:
        run=record['run']
        require(t.ID.fullmatch(run),'Invalid evidence owner')
        p=t.relative(record['path'])
        d=root/'runs'/run
        if d.exists():
            t.safe_tree(d/p)
            current=t.inventory(d/p)
        else:
            index=archive_inventory(root,run)
            prefix=p+'/'
            current=dict(files={i[len(prefix):]:v for i,v in index['files'].items() if i.startswith(prefix)},
                         dirs=[i[len(prefix):] for i in index['dirs'] if i.startswith(prefix)])
        return record['inventory']==current
    except (OSError,ValueError,KeyError,zipfile.BadZipFile):
        return False


def fact_map(data):
    require(isinstance(data,dict) and data,'Expected nonempty project facts')
    result={text(k):text(v) for k,v in data.items()}
    require(len(result)==len(data),'Ambiguous fact names')
    return result


def similar(db,item):
    return [v['id'] for v in db['lessons'] if v['id']!=item['id'] and
            (v['family'].casefold()==item['family'].casefold() or v['trigger'].casefold()==item['trigger'].casefold())]


def proof_intact(root,row):
    run=row['run']
    require(t.ID.fullmatch(run),'Invalid evidence owner')
    d=root/'runs'/run
    key=t.relative(row['path'])
    if d.exists():
        return intact(d,row)
    return archive_inventory(root,run)['files'][key]['sha256']==row['sha256']


def usable(root,item):
    if (item.get('status'),item.get('identity_version'))!=('accepted',2):
        return False
    try:
        if signature({k:v for k,v in item.items() if k!='seal'})!=item['seal']:
            return False
        proof=item['acceptance']
        if not context_current(root,proof['context']):
            return False
        return all(proof_intact(root,row) for row in proof['checks']+item['evidence'])
    except (KeyError,ValueError,OSError,zipfile.BadZipFile):
        return False


def lesson_identity(data):
    meaning={k:text(data[k]) for k in ('family','trigger','action','limits')}
    require(isinstance(data['exclude'],list),'Expected exclusions')
    meaning.update(scope=fact_map(data['scope']),exclude=sorted(map(fact_map,data['exclude']),key=t.canonical))
    key=signature(meaning)
    return meaning,key


def merge_evidence(d,db,item,data,meaning,key,duplicate):
    incoming=[dict(v,run=d.name,author=text(data['author_session'])) for v in refs(d,data['evidence'])]
    added=[v for v in incoming if v not in item['evidence']]
    if added:
        if duplicate:
            db['history'].append(dict(previous=item.copy(),time=t.now()))
        evidence=item['evidence']+added
        stable_id=item['id']
        item.clear()
        item.update(meaning,id=stable_id,
                    evidence=evidence,identity_version=2,key=key,status='candidate',signature=signature([meaning,evidence]))


def lesson_candidate(d,db,data):
    meaning,key=lesson_identity(data)
    item=next((v for v in db['lessons'] if v.get('key')==key and v.get('identity_version')==2),None)
    duplicate=item is not None
    if item is None:
        item=dict(meaning,id=f"LSN-{len(db['lessons'])+1:03}",key=key,evidence=[],identity_version=2)
        db['lessons'].append(item)
    merge_evidence(d,db,item,data,meaning,key,duplicate)
    return dict(item,exact_duplicate_merged=duplicate,possible_related=similar(db,item))


def accept(root,d,db,item,data):
    require(item['status']=='candidate' and data['signature']==item['signature'] and data['sanitized'] is True,
            'Review the current sanitized candidate')
    reviewer=lookup(review_db(d)['reviewers'],data['reviewer'])
    require(release_current(root,d,reviewer),'Reviewer evidence is stale')
    classify_change(root,d,reviewer,data)
    require(all(v['author']!=reviewer['session'] for v in item['evidence']),'Contributor cannot accept own lesson')
    for name in similar(db,item):
        text(data['related_dispositions'][name])
    for conflict in data['conflicts']:
        lookup(db['lessons'],conflict['id'])
        text(conflict['reason'])
        text(conflict['applicability_difference'])
    checks=[ref(d,data['report']),reviewer['isolation_evidence'],reviewer['observation'],reviewer['released_traceability']]
    for key in (*reviewer['source_baseline'],'DRAFT.md','DECISIONS.md'):
        checks.append(ref(d,key,True))
    context=dict(run=d.name,path='review/contexts/'+reviewer['id'],inventory=reviewer['context_inventory'])
    item.update(status='accepted',conflicts=data['conflicts'],acceptance=dict(data,context=context,
                checks=[dict(v,run=d.name) for v in checks],session=reviewer['session'],at=t.now()))
    item['seal']=signature(item)
    require(usable(root,item),'Lesson evidence changed before acceptance')


def match_lessons(root,d,db,a):
    facts=fact_map(read_json(d/t.managed_relative(d,a.facts)))
    found=dict(suggestions=[],skipped=[])
    for item in db['lessons']:
        if not item['scope'].items()<=facts.items():
            continue
        excluded=any(rule.items()<=facts.items() or not rule.keys()<=facts.keys() for rule in item['exclude'])
        bucket='suggestions' if not excluded and usable(root,item) else 'skipped'
        found[bucket].append(item)
    return found


def use_lesson(root,d,item,data,a):
    require(usable(root,item),'No current acceptance')
    require(item in match_lessons(root,d,dict(lessons=[item]),a)['suggestions'],'Outside current facts')
    require(data['decision'] in ('apply','reject','exception'),'Invalid lesson use')
    for k in ('affected_ids','reason'):
        text(data[k])
    path=d/'learning.json'
    db=read_json(path) if path.exists() else dict(uses=[])
    record=dict(data,id=item['id'],signature=item['signature'],time=t.now(),facts=ref(d,a.facts))
    db['uses'].append(record)
    atomic_json(path,db)
    return record


def revise_lesson(root,d,db,a,data):
    item=lookup(db['lessons'],a.lesson)
    if a.action=='use':
        return use_lesson(root,d,item,data,a)
    db['history'].append(dict(previous=item.copy(),time=t.now()))
    if a.action=='accept':
        accept(root,d,db,item,data)
    else:
        text(data['reason'])
        if a.action=='supersede':
            replacement=lookup(db['lessons'],data['replacement'])
            require(replacement!=item and usable(root,replacement),'Choose another accepted lesson')
        item.update(status='retired' if a.action=='retire' else 'superseded',decision=data)
    return item


def lesson_request(root,d,a,data):
    path=root/'learning/lessons.json'
    t.safe_tree(path)
    db=read_json(path)
    if a.action=='list':
        return dict(lessons=[dict(item,usable=usable(root,item)) for item in db['lessons']])
    if a.action=='match':
        return match_lessons(root,d,db,a)
    old=signature(db)
    if a.action=='candidate':
        result=lesson_candidate(d,db,data)
    else:
        result=revise_lesson(root,d,db,a,data)
    if old!=signature(db):
        atomic_json(path,db)
    return result


def dispatch(root,a):
    require(not a.summary or (a.command,a.action)==('review','status'),'Use summary with review status')
    d=t.run_path(root,a.id) if a.id else None
    require(d or a.action=='list','Select a run')
    data=read_json(d/t.managed_relative(d,a.record)) if a.record and d else {}
    if a.command=='review':
        return review(root,d,a,data)
    if a.command=='debug':
        return debug(d,a,data)
    return lesson_request(root,d,a,data)
