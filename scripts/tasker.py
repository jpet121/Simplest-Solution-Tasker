"""Manage local work, preserve original evidence and recover interrupted operations."""
import sys
sys.dont_write_bytecode = True
if __name__ == '__main__':
    sys.modules['tasker'] = sys.modules[__name__]
import argparse
from contextlib import contextmanager
from datetime import datetime, timezone, timedelta
from hashlib import sha256
import json
import os
from pathlib import Path, PureWindowsPath
import re
import shutil
import socket
import stat
import tempfile
import uuid
import zipfile

ROOT = Path(__file__).resolve().parents[1]
KIND = 'simplest-solution-tasker'
OUTPUT = 'SOLUTION.md'
ID = re.compile(r'run-[0-9]{8}-[0-9a-f]{12}')
FLAGS = ('review_complete','user_validated','owner_approved')
ACTIONS = ['archive','delete','keep','cancel']
remove_run = shutil.rmtree


class SafetyError(ValueError):
    pass


def require(value, reason):
    if not value:
        raise SafetyError(reason)


def now():
    return datetime.now(timezone.utc).isoformat()


def canonical(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(',',':'), allow_nan=False)


def digest(raw):
    return sha256(raw).hexdigest()


def signature(value):
    return digest(canonical(value).encode())


def linked(path, info=None):
    info = info or path.lstat()
    return stat.S_ISLNK(info.st_mode) or bool(getattr(info,'st_file_attributes',0) & 1024)


def safe_component(path):
    try:
        data = path.lstat()
    except FileNotFoundError:
        return
    require(not linked(path,data),f'Unexpected link/reparse point {path}')
    require(stat.S_ISDIR(data.st_mode) or (stat.S_ISREG(data.st_mode) and data.st_nlink==1),
            f'Expected an ordinary unshared path {path}')


def safe_tree(path):
    for part in (*reversed(path.parents),path):
        safe_component(part)


def read_json(path):
    safe_component(path)
    return json.loads(path.read_bytes())


def atomic_json(path, value):
    raw = json.dumps(value,ensure_ascii=False,indent=2,allow_nan=False).encode()+b'\n'
    safe_tree(path)
    path.parent.mkdir(parents=True,exist_ok=True)
    tmp=path.with_name('.'+uuid.uuid4().hex)
    with tmp.open('xb') as file:
        file.write(raw)
        file.flush()
        os.fsync(file.fileno())
    tmp.replace(path)


def base_check(root):
    safe_tree(root)
    require(read_json(root/'.tasker.json')['kind']==KIND,'Wrong project type')
    for name in ('runs','archives','.control'):
        safe_component(root/name)
        require((root/name).is_dir(),f'Missing {name}. Run scaffold first.')


def stream_record(file):
    h=sha256()
    size=0
    while block:=file.read(256*1024):
        h.update(block)
        size+=len(block)
    return dict(sha256=h.hexdigest(),size=size)


def file_record(path):
    safe_component(path)
    with path.open('rb') as f:
        before=os.fstat(f.fileno())
        record=stream_record(f)
        after=os.fstat(f.fileno())
    attrs=('st_size','st_mtime_ns','st_ctime_ns','st_ino','st_dev','st_nlink')
    require(all(getattr(before,k)==getattr(after,k) for k in attrs)
            and before.st_size==record['size'] and os.path.samestat(before,path.lstat()),
            f'File metadata changed during read: {path}')
    return record


def inventory(folder):
    safe_component(folder)
    require(folder.is_dir(),'Expected directory')
    files,dirs={},[]
    stack=[folder]
    while stack:
        for path in sorted(stack.pop().iterdir()):
            safe_component(path)
            name=path.relative_to(folder).as_posix()
            if path.is_dir():
                dirs.append(name)
                stack.append(path)
            else:
                files[name]=file_record(path)
    return dict(files=files,dirs=sorted(dirs))


def relative(name):
    require(isinstance(name,str) and name and ':' not in name and '\\' not in name
            and not PureWindowsPath(name).drive,'Expected a relative path')
    for component in name.split('/'):
        require(component not in ('','.','..') and not component.endswith((' ','.'))
                and not re.fullmatch(r'(?:CON|PRN|AUX|NUL|COM[1-9]|LPT[1-9])(?:\..*)?',component,re.I), 'Invalid path component')
    return name


def managed_relative(folder,value,text_required=True):
    name=relative(value)
    p=folder/name
    safe_tree(p)
    require(p.is_file(),f'File missing: {name}')
    if text_required:
        value=p.read_text(encoding='utf-8-sig')
        require(value.strip() and 'Not yet completed.' not in value,f'Incomplete file: {name}')
    return name


def run_path(root,run_id):
    require(ID.fullmatch(run_id or ''),'Invalid run ID')
    d=root/'runs'/run_id
    inventory(d)
    marker=read_json(d/'.run.json')
    require(marker['id']==run_id and marker['kind']==KIND+'-run-v1','Unmanaged run')
    return d


def active(root):
    for p in sorted((root/'runs').iterdir()):
        if ID.fullmatch(p.name):
            s=read_json(run_path(root,p.name)/'state.json')
            yield dict(id=p.name,title=s['title'],status=s['stage'],next_action=s['next_action'])


@contextmanager
def writer(root):
    lock=root/'.control/write.lock'
    safe_tree(lock)
    identity=dict(host=socket.gethostname(),pid=os.getpid(),time=now(),token=uuid.uuid4().hex)
    with lock.open('x',encoding='utf8') as out:
        json.dump(identity,out)
    try:
        yield
    finally:
        if lock.exists() and read_json(lock)==identity:
            lock.unlink()


def alive(pid):
    require(type(pid) is int and 0<pid<2**32,'Invalid process identifier')
    if os.name=='nt':
        import ctypes as c
        dll=c.WinDLL('kernel32',use_last_error=True)
        dll.OpenProcess.restype=c.c_void_p
        handle=dll.OpenProcess(0x00100000,0,c.c_ulong(pid))
        if not handle:
            return c.get_last_error()!=87
        try:
            # A terminated process can remain addressable while a parent owns a handle.
            # Only WAIT_OBJECT_0 establishes termination.
            return dll.WaitForSingleObject(c.c_void_p(handle),0)!=0
        finally:
            dll.CloseHandle(c.c_void_p(handle))
    if pid>=2**31:
        return False
    try:
        os.kill(pid,0)
    except ProcessLookupError:
        return False
    except PermissionError:
        pass
    return True


def unlock(root,a):
    path=root/'.control/write.lock'
    lock=read_json(path)
    local=lock['host']==socket.gethostname()
    running=alive(lock['pid']) if local else None
    if a.confirm:
        require(local and not running and lock['token']==a.confirm and read_json(path)==lock,
                'Only a verified dead local writer may be released')
        path.unlink()
    return dict(record=lock,local_process_alive=running,released=bool(a.confirm))


def input_spec(name):
    path=Path(name).absolute()
    safe_tree(path)
    require(path.name and path.exists(),'Supply an existing input')
    directory=path.is_dir()
    return dict(kind='directory' if directory else 'file',external_location=str(path),
                inventory=inventory(path) if directory else file_record(path))


def request_spec(a):
    require((a.request is None)!=(a.request_file is None),'Choose one request source')
    if a.request_file:
        path=Path(a.request_file).absolute()
        safe_tree(path)
        request=path.read_bytes().decode('utf8')
        origin=str(path)
    else:
        request,origin=a.request,'inline'
    clean=request.lstrip('\ufeff').strip()
    require(clean,'Supply a request')
    return dict(request=request,origin=origin,title=a.title or clean.splitlines()[0][:120],
                inputs=[input_spec(p) for p in a.input or []])


def copy_request(d,spec):
    (d/'REQUEST.md').write_bytes(spec['request'].encode())
    sources=[dict(id='SRC-REQUEST',managed_path='REQUEST.md',origin=spec['origin'],kind='original request')]
    for i,entry in enumerate(spec['inputs'],1):
        source=Path(entry['external_location'])
        require(input_spec(source)==entry,'Input changed since selection')
        require(not d.is_relative_to(source),'The run directory cannot be an input')
        target=d/'inputs'/f'{i:03}-{source.name}'
        if entry['kind']=='file':
            shutil.copyfile(source,target,follow_symlinks=False)
        else:
            shutil.copytree(source,target,symlinks=True)
        require(input_spec(target)['inventory']==entry['inventory'],'Input changed while copying')
        sources.append(dict(entry,id=f'SRC-{i:03}',managed_path=target.relative_to(d).as_posix()))
    atomic_json(d/'sources.json',sources)


def identifier():
    return datetime.now(timezone.utc).strftime('run-%Y%m%d-')+uuid.uuid4().hex[:12]


def changes(before,after):
    for_path=sorted(set(before)|set(after))
    return [dict(path=p,change='added' if p not in before else 'removed' if p not in after else 'modified')
            for p in for_path if before.get(p)!=after.get(p)]


def snapshot(root,d):
    from scaffold import PROGRAM
    files=inventory(d)['files']
    files.pop('state.json',None)
    for name in PROGRAM:
        safe_component((root/name).parent)
        files['@root/'+name]=file_record(root/name)
    return files


def create_run(root,spec,run_id=None,operation=None):
    import quality
    name=run_id or identifier()
    require(ID.fullmatch(name),'Invalid run ID')
    target=root/'runs'/name
    if target.exists():
        require(operation and read_json(run_path(root,name)/'.run.json').get('operation')==operation,
                'Run ID already exists')
        return name
    d=Path(tempfile.mkdtemp(dir=root/'.control'))
    for sub in ('inputs','review/observations','review/contexts'):
        (d/sub).mkdir(parents=True)
    copy_request(d,spec)
    atomic_json(d/'.run.json',dict(kind=KIND+'-run-v1',id=name,operation=operation))
    atomic_json(d/quality.LEDGER,dict(reviewers=[]))
    atomic_json(d/'reviewers.json',dict(pass1=[],pass2=[],fresh_context_verified=None))
    (d/'DECISIONS.md').write_bytes(b'# Run decisions\n')
    for file in ('DRAFT.md',*quality.FINAL):
        (d/file).write_bytes(b'Not yet completed.\n')
    state=dict(format=1,id=name,title=spec['title'],stage='draft',created_at=now(),completed_work=[],
               pending_issues=[],authoritative_output=None,next_action='Read REQUEST.md and prepare DRAFT.md',
               quality_protocol=2,claim_evidence=[],unexplained_changes=[],change_history=[],
               snapshot=snapshot(root,d),**dict.fromkeys(FLAGS,False))
    atomic_json(d/'state.json',state)
    d.rename(target)
    return name


def plan_path(root,token):
    require(re.fullmatch('[0-9a-f]{32}',token),'Malformed confirmation token')
    return root/'.control'/('plan-'+token+'.json')


def verify_member(z,name,files):
    relative(name.rstrip('/'))
    info=z.getinfo(name)
    require(not stat.S_ISLNK(info.external_attr>>16),'Archive contains links')
    if name in files:
        require(info.file_size==files[name]['size'],'Archive member resized')
        with z.open(info) as src:
            require(stream_record(src)==files[name],'Archive member changed')


def verify_zip(path,expected):
    safe_component(path)
    files=expected['files']
    members=set(files)|{p+'/' for p in expected['dirs']}
    with zipfile.ZipFile(path) as z:
        require(len(members)==len(z.infolist()) and members==set(z.namelist()),'Archive inventory mismatch')
        for name in members:
            verify_member(z,name,files)
    return file_record(path)['sha256']


def receipt_for(path):
    receipt=path.with_suffix('.json')
    if receipt.exists():
        return read_json(receipt)
    old=read_json(Path(str(path)+'.json'))
    require(old['location']=='archives/'+path.name,'Receipt path mismatch')
    record=file_record(path)
    require(old['sha256']==record['sha256'],'Archive contents changed')
    return dict(id=old['source_id'],inventory=old['inventory'],archive=record)


def archive_run(root,d,expected,token):
    destination=root/'archives'/f'{d.name}-{token}.zip'
    receipt=destination.with_suffix('.json')
    if not destination.exists():
        require(not receipt.exists(),'Published archive missing')
        temp=root/'.control'/(uuid.uuid4().hex+'.zip')
        with zipfile.ZipFile(temp,'x',zipfile.ZIP_DEFLATED) as z:
            for path in (*expected['dirs'],*expected['files']):
                safe_tree(d/path)
                z.write(d/path,path)
        verify_zip(temp,expected)
        temp.rename(destination)
    verify_zip(destination,expected)
    proof=dict(id=d.name,inventory=expected,archive=file_record(destination))
    if receipt.exists():
        require(read_json(receipt)==proof,'Archive no longer matches receipt')
    else:
        atomic_json(receipt,proof)
    return destination.relative_to(root).as_posix()


def recover(root,a):
    name=relative(a.archive)
    require('/' not in name and name.endswith('.zip'),'Supply one archive filename')
    path=root/'archives'/name
    proof=receipt_for(path)
    expected=proof['inventory']
    require(proof['archive']==file_record(path),'File no longer matches receipt')
    verify_zip(path,expected)
    d=Path(tempfile.mkdtemp(dir=root/'.control'))
    with zipfile.ZipFile(path) as z:
        for key in expected['dirs']:
            (d/relative(key)).mkdir(parents=True,exist_ok=True)
        for key in expected['files']:
            with z.open(key) as src,(d/relative(key)).open('xb') as dst:
                shutil.copyfileobj(src,dst)
    require(inventory(d)==expected,'Extraction failed verification')
    name=identifier()
    marker=read_json(d/'.run.json')
    require(marker['kind']==KIND+'-run-v1' and proof['id']==marker['id'],'Unexpected archive type')
    atomic_json(d/'.run.json',dict(marker,id=name,operation=None))
    atomic_json(d/'state.json',dict(read_json(d/'state.json'),id=name))
    atomic_json(root/'.control'/f'recovered-{name}.json',
                dict(before_reidentification=expected,archive=a.archive,source=proof['id']))
    d.rename(root/'runs'/name)
    return dict(recovered_run=name)


def process_one(root,plan,path,run):
    require(ID.fullmatch(run),'Invalid run')
    d=root/'runs'/run
    expected=plan['inventory'][run]
    safe_component(d)
    left=expected
    if run in plan['removing']:
        if plan['action']=='archive':
            archive=root/'archives'/f"{run}-{plan['token']}.zip"
            require(archive.exists(),'Published archive missing')
            verify_zip(archive,expected)
        if not d.exists():
            return
        left=inventory(d)
        require(left['files'].items()<=expected['files'].items() and
                set(left['dirs'])<=set(expected['dirs']),'Contents changed during recovery')
    else:
        require(inventory(run_path(root,run))==expected,'Run changed since preview')
    if plan['action']=='archive':
        plan['archives'][run]=archive_run(root,d,expected,plan['token'])
    if run not in plan['removing']:
        plan['removing'].append(run)
        atomic_json(path,plan)
    require(inventory(d)==left,'Run changed before removal')
    remove_run(d)


def preview_cleanup(root,a,binding):
    token=uuid.uuid4().hex
    ids=[item['id'] for item in active(root)] if a.all else a.ids
    require(ids and len(set(ids))==len(ids),'Select a nonempty unique set')
    selected={key:inventory(run_path(root,key)) for key in ids}
    expiry=(datetime.now(timezone.utc)+timedelta(days=1)).isoformat()
    plan=dict(binding,token=token,inventory=selected,expires_at=expiry,archives={},
              results={},removing=[],next_id=identifier(),new_run_started=None)
    atomic_json(plan_path(root,token),plan)
    return dict(confirmation_token=token,expires_at=expiry,action=a.action,
                inventory=selected,new_run_started=None),0


def finish_cleanup(root,a,spec,path,plan):
    clean=True
    for run in plan['inventory']:
        try:
            process_one(root,plan,path,run)
            result='archived and removed' if a.action=='archive' else 'deleted'
        except (OSError,ValueError,zipfile.BadZipFile,EOFError,RuntimeError) as e:
            result=f'PRESERVED or interrupted: {e}'
            clean=False
        plan['results'][run]=result
        atomic_json(path,plan)
    if clean:
        plan['new_run_started']=create_run(root,spec,plan['next_id'],a.confirm)
        atomic_json(path,plan)


def cleanup(root,a,spec):
    require(bool(a.ids)!=bool(a.all),'Select either --all or specific --ids')
    binding=dict(action=a.action,ids=a.ids,all=a.all,request=signature(spec))
    if not a.confirm:
        return preview_cleanup(root,a,binding)
    path=plan_path(root,a.confirm)
    plan=read_json(path)
    require(plan['token']==a.confirm and all(plan[k]==v for k,v in binding.items()),'Request or scope changed')
    require(datetime.fromisoformat(plan['expires_at'])>datetime.now(timezone.utc),'Stale confirmation')
    require(set(plan['inventory'])==set(a.ids or plan['inventory']),'Selection changed')
    if not plan['new_run_started']:
        finish_cleanup(root,a,spec,path,plan)
    return {k:plan[k] for k in ('archives','results','new_run_started')},0 if plan['new_run_started'] else 2


def start(root,a):
    if a.action=='cancel':
        return dict(new_run_started=None,cancelled=True),0
    spec=request_spec(a)
    if a.action in ('archive','delete'):
        return cleanup(root,a,spec)
    require(not (a.confirm or a.all or a.ids),'Cleanup flags need an action')
    existing=list(active(root))
    if existing and not a.action:
        return dict(active_runs=existing,choices=ACTIONS,new_run_started=None),0
    return dict(new_run_started=create_run(root,spec)),0


def current_claims(d,state,status):
    from quality import intact
    entries=reversed(state.get('claim_evidence',[]))
    entry=next((r for r in entries if 'binding' in r),None)
    claims=dict.fromkeys(FLAGS,False)
    if not entry or not status['review_complete']:
        return claims
    if entry['binding']!=status.get('binding') or not intact(d,entry['artifact']):
        return claims
    return {k:bool(state.get(k) and entry.get(k)) for k in FLAGS}


def record_changes(root,d,a,state):
    before=state.get('snapshot',{})
    files=snapshot(root,d)
    delta=changes(before,files)
    if a.decision_ref:
        require(a.decision_ref.strip() and any(a.decision_ref in (x/'DECISIONS.md').read_text(encoding='utf8')
                                               for x in (root,d)),'Decision not found')
    elif delta:
        state.setdefault('unexplained_changes',[]).append(dict(changes=delta,reason='reason not supplied'))
    state.setdefault('change_history',[]).append(dict(time=now(),changes=delta,decision=a.decision_ref))
    return files


def completion(root,d,a,state,output,flags):
    import quality as q
    if a.stage=='complete':
        require(output==OUTPUT,'Use the canonical handoff file')
        managed_relative(d,output)
        status=q.review_status(root,d)
        require(current_claims(d,state,status)['review_complete'],'Confirm current review')
    elif not any(flags.values()):
        state.update(dict.fromkeys(FLAGS,False))


def record_claims(root,d,a,state,flags):
    import quality as q
    if any(flags.values()):
        require(a.evidence,'Prepare a current review and provide evidence')
        status=q.review_status(root,d)
        require(status['review_complete'],'Review is missing or stale')
        state.setdefault('claim_evidence',[]).append(dict(flags,artifact=q.ref(d,a.evidence),
                                                       time=now(),binding=status['binding']))
        state.update(flags)


def checkpoint(root,d,a):
    state=read_json(d/'state.json')
    files=record_changes(root,d,a,state)
    output=a.output or state.get('authoritative_output')
    if a.output:
        managed_relative(d,a.output)
    flags={key:getattr(a,key) for key in FLAGS}
    if state['stage']=='complete' and a.stage!='complete':
        state['review_cycle']=state.get('review_cycle',0)+1
        state.update(dict.fromkeys(FLAGS,False))
    record_claims(root,d,a,state,flags)
    completion(root,d,a,state,output,flags)
    state.update(stage=a.stage,next_action=a.next,checkpoint_at=now(),snapshot=files,authoritative_output=output)
    if a.completed is not None:
        state['completed_work']=a.completed
    if a.pending is not None:
        state['pending_issues']=a.pending
    atomic_json(d/'state.json',state)
    return dict(id=d.name,stage=a.stage,next_action=a.next)


def decision_entries(root,d,answer,a,match,index):
    for label,path,known in [('root',root/'DECISIONS.md',a.known_root_sha256),('run',d/'DECISIONS.md',a.known_run_sha256)]:
        raw=path.read_bytes()
        entry=dict(path=path.relative_to(root).as_posix(),sha256=digest(raw))
        if label=='root' and a.indexed:
            entry['index_current']=match
            if match:
                entry['read']=index
            else:
                entry['text']=raw.decode('utf8')
        elif known!=entry['sha256']:
            entry['text']=raw.decode('utf8')
        answer[label+'_decisions']=entry


def summarize_changes(root,d,run,state,answer,delta,a):
    for key in ('snapshot','claim_evidence','change_history'):
        state[key+'_count']=len(state.get(key,[]))
    for k in ('snapshot','claim_evidence','change_history',*FLAGS):
        state.pop(k,None)
    index='docs/DECISIONS.md'
    match=signature([(root/p).read_text(encoding='utf8') for p in ('DECISIONS.md',index)])==INDEX
    answer.update(decisions=dict(index_current=match,root='DECISIONS.md',
                      read_before_work=[index if match else 'DECISIONS.md',run+'/DECISIONS.md']),
                  change_count=len(delta),changes_truncated=False,state_details=run+'/state.json')
    decision_entries(root,d,answer,a,match,index)
    change_view(answer,delta,a)


def change_view(answer,delta,a):
    if a.group_changes:
        groups={}
        for row in answer.pop('changed_since_checkpoint'):
            parent,_,name=row['path'].rpartition('/')
            groups.setdefault(row['change'],{}).setdefault(parent,[]).append(name)
        answer['changes_by_type_and_directory']=groups
    elif not a.all_changes and len(delta)>12 and a.indexed:
        answer.update(changes_truncated=True,changed_since_checkpoint=delta[:12])


def resume(root,d,a):
    import quality
    require(a.summary or not (a.indexed or a.known_root_sha256 or a.known_run_sha256),'Use --summary with ledger options')
    require(not (a.all_changes or a.group_changes) or a.summary,'Use --summary to select a change view')
    require(not (a.all_changes and a.group_changes),'Select one change view')
    state=read_json(d/'state.json')
    delta=changes(state.get('snapshot',{}),snapshot(root,d))
    status=quality.review_status(root,d)
    run='runs/'+d.name
    steps={'draft':'stages/01-draft.md','review':'stages/02-review-repair.md','complete':run+'/'+OUTPUT}
    answer=dict(run=run,state=state,changed_since_checkpoint=delta,current_review=status,
                current_claims=current_claims(d,state,status),
                read_next=[run+'/REQUEST.md',run+'/sources.json',steps[state['stage']]],
                change_instruction='Inspect every change before acting. Preserve edits and reopen affected work.')
    if not a.summary:
        answer.update(root_decisions=(root/'DECISIONS.md').read_text(encoding='utf8'),
                      run_decisions=(d/'DECISIONS.md').read_text(encoding='utf8'))
        return answer
    summarize_changes(root,d,run,state,answer,delta,a)
    return answer


def checkpoint_options(p):
    p.add_argument('--stage',choices=['draft','review','complete'],required=True)
    p.add_argument('--next',required=True)
    for arg in ('pending','completed'):
        p.add_argument('--'+arg,nargs='*')
    for arg in ('output','decision-ref','evidence'):
        p.add_argument('--'+arg)
    for flag in FLAGS:
        p.add_argument('--'+flag.replace('_','-'),action='store_true')


def command_options(p,action):
    if action=='checkpoint':
        checkpoint_options(p)
    elif action=='resume':
        p.add_argument('--known-root-sha256')
        p.add_argument('--known-run-sha256')
        for arg in ('summary','group-changes','all-changes','indexed'):
            p.add_argument('--'+arg,action='store_true')
    else:
        options={'review':'status prepare observe release close','debug':'status record',
                 'lessons':'list match use candidate accept retire supersede'}
        p.add_argument('--action',choices=options[action].split(),required=True)
        for arg in ('reviewer','record','file','facts','lesson','extend-decision'):
            p.add_argument('--'+arg)
        p.add_argument('--summary',action='store_true')


def arguments():
    parser=argparse.ArgumentParser(description=__doc__)
    cmds=parser.add_subparsers(dest='command',required=True)
    cmds.add_parser('list',help='List active runs without modifying them')
    create=cmds.add_parser('start',help='Create a run or preview an explicitly selected cleanup')
    for arg in ('request','request-file','title','confirm'):
        create.add_argument('--'+arg)
    create.add_argument('--input',action='append')
    create.add_argument('--ids',nargs='+')
    create.add_argument('--action',choices=ACTIONS)
    create.add_argument('--all',action='store_true')
    cmds.add_parser('recover').add_argument('--archive',required=True)
    cmds.add_parser('unlock').add_argument('--confirm')
    for action in ('resume','checkpoint','review','debug','lessons'):
        p=cmds.add_parser(action)
        p.add_argument('--id',required=action!='lessons')
        command_options(p,action)
    return parser


def write_command(root,a,quality):
    if a.command=='start':
        return start(root,a)
    if a.command=='recover':
        return recover(root,a),0
    if a.command=='checkpoint':
        return checkpoint(root,run_path(root,a.id),a),0
    return quality.dispatch(root,a),0


def route(root,a):
    base_check(root)
    if a.command=='list':
        return dict(active_runs=list(active(root))),0
    if a.command=='unlock':
        return unlock(root,a),0
    if a.command=='resume':
        return resume(root,run_path(root,a.id),a),0
    import quality
    if a.command in ('review','lessons','debug') and a.action in ('status','list','match'):
        return quality.dispatch(root,a),0
    with writer(root):
        return write_command(root,a,quality)


def main(argv=None,root=None):
    if hasattr(sys.stdout,'reconfigure'):
        sys.stdout.reconfigure(encoding='utf8')
    args=arguments().parse_args(argv)
    try:
        response,status=route(Path(root or ROOT),args)
    except (OSError,ValueError,KeyError,IndexError,TypeError,RuntimeError,EOFError,zipfile.BadZipFile) as error:
        response,status=dict(error=str(error),new_run_started=None),2
    print(canonical(response))
    return status


INDEX='e47932926ffae00a3554bb90dde424100a4d947e5dea2e0f4c3bac7870523f82'
if __name__=='__main__':
    sys.exit(main())
