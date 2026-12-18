"""Isolated behavioral fixtures; fictional sessions are not live independence evidence."""
import json
import subprocess
import sys
from pathlib import Path
import tempfile
import unittest
sys.dont_write_bytecode=True
import tasker
import quality
from scaffold import install

SOURCE=Path(__file__).resolve().parents[1]


def seed_reviews(test,run_id,prefix=''):
    """Synthetic fixture closure to test controls, never a real-agent claim."""
    folder=test.root/'runs'/run_id
    for name in ('DRAFT.md',*quality.FINAL):
        path=folder/name
        if 'Not yet completed.' in path.read_text(encoding='utf-8'):
            path.write_text('Synthetic fixture '+name+'\nR-001 preserves the required input. AC-001 checks it.\n',encoding='utf-8')
    (folder/'review/execution.md').write_text('Synthetic test-only identities; no actual independent agent was executed.\n',encoding='utf-8')
    for kind in ('practitioner','outside'):
        name=prefix+kind
        data={'id':name,'session':'fixture-'+name,'author_session':'fixture-author','kind':kind,
              'perspective':'AI-modeled synthetic '+kind,'rationale':'Test content/order control only',
              'fresh_context_verified':True,'isolation_evidence':'review/execution.md','context':['REQUEST.md','DECISIONS.md']}
        tasker.atomic_json(folder/('review/'+name+'-registration.json'),data)
        test.cli('review','--id',run_id,'--action','prepare','--record','review/'+name+'-registration.json')
        observation='review/observations/'+name+'.md'
        (folder/observation).write_text('Synthetic independent reading fixture: preserve input and exceptions.',encoding='utf-8')
        test.cli('review','--id',run_id,'--action','observe','--reviewer',name,'--file',observation)
        test.cli('review','--id',run_id,'--action','release','--reviewer',name)
    for kind in ('practitioner','outside'):
        name=prefix+kind; report='review/'+name+'-closure.md'
        (folder/report).write_text('Synthetic closure fixture: final artifacts inspected; no actual user validation.',encoding='utf-8')
        tasker.atomic_json(folder/('review/'+name+'-close.json'),
            {'session':'fixture-'+name,'report':report,'disposition':'ready','open_ids':[]})
        test.cli('review','--id',run_id,'--action','close','--reviewer',name,'--record','review/'+name+'-close.json')


def setup_workspace(test):
    # Keep the operator-selected scratch directory for control tests.
    workspace = getattr(test, 'workspace', None)
    if workspace is not None:
        workspace.mkdir(parents=True, exist_ok=True)
    temp = tempfile.TemporaryDirectory(prefix='tasker-test-', dir=workspace)
    test.addCleanup(temp.cleanup)
    test.temp = temp
    test.base = Path(temp.name)
    test.root = test.base / ('fixture' if workspace is not None else 'tasker')
    install(SOURCE, test.root)
    if workspace is not None:
        return
    client = test if isinstance(test, Quality) else Quality('runTest')
    client.root = test.root
    client.id = client.cli('start', '--request', 'Select the simplest way to create a short reusable checklist')['new_run_started']
    client.folder = client.root / 'runs' / client.id
    if client is not test:
        test.q = client
        test.folder = client.folder
        test.run = client.id


class Quality(unittest.TestCase):

    def test_input_snapshot_boundaries(self):
        from types import SimpleNamespace
        path = self.folder / 'proof'
        path.mkdir()
        request = path / 'request.txt'
        request.write_bytes(b'first')
        before = tasker.input_spec(path)['inventory']['files']
        self.assertEqual(tasker.input_spec(request)['inventory'], before['request.txt'])
        args = SimpleNamespace(request_file=request, request=None, input=[path], title=None)
        spec = tasker.request_spec(args)
        request.write_bytes(b'second')
        after = tasker.request_spec(args)
        self.assertEqual(tasker.changes(before, after['inputs'][0]['inventory']['files']),
                         [{'path': 'request.txt', 'change': 'modified'}])
        with self.assertRaises(tasker.SafetyError):
            tasker.create_run(self.root, spec)
        self.assertEqual([self.id], [r['id'] for r in tasker.active(self.root)])

    def test_debug_continuation_content_identity(self):
        history = [{'evidence': [], 'continuation_evidence': [{'sha256': 'old'}]}]
        data = {'continuation': {'kind': 'new_evidence', 'detail': 'Repeat observation'}}
        with self.assertRaises(tasker.SafetyError):
            quality.debug_continuation(self.folder, data, history, [{'sha256': 'old'}])
        self.assertEqual(quality.debug_continuation(self.folder, data, history, [{'sha256': 'new'}]), [])
        self.assertEqual(quality.debug_status(self.folder)['issues'], [])

    def test_context_inventory_and_identity(self):
        path = self.folder / 'review/contexts/fixture'
        path.mkdir()
        record = dict(run=self.id, path='review/contexts/fixture', inventory=tasker.inventory(path))
        self.assertTrue(quality.context_current(self.root, record))
        (path / 'extra').touch()
        self.assertFalse(quality.context_current(self.root, record))

    def test_advisory_match_cannot_authorize_use(self):
        from types import SimpleNamespace
        saved = self.candidate()
        db = tasker.read_json(self.root / 'learning/lessons.json')
        item = db['lessons'][0]
        args = SimpleNamespace(facts=self.write('facts.json', item['scope']))
        self.assertEqual(quality.similar(db, item), [])
        result = quality.match_lessons(self.root, self.folder, db, args)
        self.assertEqual(result['skipped'][0]['id'], saved['id'])
        with self.assertRaises(tasker.SafetyError):
            quality.use_lesson(self.root, self.folder, item, {}, args)
        self.write('facts.json', {'task': 'unrelated'})
        self.assertEqual(quality.match_lessons(self.root, self.folder, db, args)['skipped'], [])
        with self.assertRaises(tasker.SafetyError):
            quality.use_lesson(self.root, self.folder, dict(item, status='retired'), {}, args)
        self.assertFalse((self.folder / 'learning.json').exists())


    setUp = setup_workspace

    def cli(self,*args,code=0):
        result=subprocess.run([sys.executable,'-B',str(self.root/'scripts/tasker.py'),*args],
                              capture_output=True,text=True,encoding='utf-8')
        self.assertEqual(result.returncode,code,result.stdout+result.stderr)
        return json.loads(result.stdout)

    def write(self,name,data):
        path=self.folder/name; path.parent.mkdir(parents=True,exist_ok=True)
        if isinstance(data,dict):tasker.atomic_json(path,data)
        else:path.write_text(data,encoding='utf-8')
        return name

    def prepare(self,kind='practitioner',fresh=True):
        self.write('review/execution.md','Synthetic fixture execution record, not actual independence.')
        data={'id':kind,'session':'fixture-'+kind,'author_session':'fixture-author','kind':kind,
              'perspective':'Synthetic '+kind,'rationale':'Specific fixture remit','fresh_context_verified':fresh,
              'isolation_evidence':'review/execution.md','context':['REQUEST.md','DECISIONS.md']}
        self.write('registration.json',data)
        self.cli('review','--id',self.id,'--action','prepare','--record','registration.json')

    def candidate(self,**updates):
        self.write('debug/proof.md','Observed ambiguous scope and the distinguishing corrected selection check.')
        data={'family':'selection','trigger':'Boundary wording leaves membership unclear',
              'action':'Confirm membership before expanding scope','scope':{'task':'collection','selection':'ambiguous'},
              'exclude':[],'limits':'Explicit ranges remain valid','evidence':['debug/proof.md'],'author_session':'fixture-author'}
        data.update(updates); self.write('candidate.json',data)
        return self.cli('lessons','--id',self.id,'--action','candidate','--record','candidate.json')

    def accept(self,item,related=None,conflicts=None,code=0):
        report='review/lesson-'+item['id']+'.md'; record='accept-'+item['id']+'.json'
        self.write(report,'Synthetic reviewed conditional lesson and sanitization; fixture-only reviewer.')
        self.write(record,{'reviewer':'outside','signature':item['signature'],'report':report,
            'sanitized':True,'related_dispositions':related or {},'conflicts':conflicts or []})
        return self.cli('lessons','--id',self.id,'--action','accept','--lesson',item['id'],'--record',record,code=code)

    def match(self,**facts):
        self.write('facts.json',facts or {'task':'collection','selection':'ambiguous'})
        return self.cli('lessons','--id',self.id,'--action','match','--facts','facts.json')

    def debug_record(self,status='investigating',number=1,**updates):
        self.write('debug/observation'+str(number)+'.md','Specific observed result '+str(number))
        data={'id':'DBG-001','status':status,'severity':'blocker','affected_ids':['R-001'],
              'expected':'Keep exact named items','observed':'Expanded selection','cause':'Hypothesis until confirmed',
              'cause_confirmed':False,'evidence':['debug/observation'+str(number)+'.md'],'next_action':'Distinguishing check'}
        data.update(updates); self.write('debug/issue.json',data)
        return data

    def save_debug(self,code=0,*extra):
        return self.cli('debug','--id',self.id,'--action','record','--record','debug/issue.json',*extra,code=code)

    def test_observation_required_before_release(self):
        self.prepare()
        self.cli('review','--id',self.id,'--action','release','--reviewer','practitioner',code=2)

    def test_draft_and_lesson_not_allowed_in_initial_context(self):
        self.prepare()
        data=tasker.read_json(self.folder/'registration.json'); data.update(id='outside',session='other',kind='outside')
        for path in ['DRAFT.md','../../learning/lessons.json','review/FINDINGS.md']:
            data['context']=['REQUEST.md',path]; self.write('registration.json',data)
            self.cli('review','--id',self.id,'--action','prepare','--record','registration.json',code=2)

    def test_session_reuse_and_author_review_rejected(self):
        self.prepare(); data=tasker.read_json(self.folder/'registration.json')
        data['id']='outside'; data['kind']='outside'; self.write('registration.json',data)
        self.cli('review','--id',self.id,'--action','prepare','--record','registration.json',code=2)
        data['session']='fixture-author'; self.write('registration.json',data)
        self.cli('review','--id',self.id,'--action','prepare','--record','registration.json',code=2)

    def test_final_tampering_invalidates_review_and_completion(self):
        seed_reviews(self,self.id)
        self.assertTrue(self.cli('review','--id',self.id,'--action','status')['ready_for_implementation'])
        self.write('BUILD_HANDOFF.md','Changed implementation obligations after closure')
        self.assertFalse(self.cli('resume','--id',self.id)['current_review']['review_complete'])
        self.cli('checkpoint','--id',self.id,'--stage','complete','--output','SOLUTION.md',
                 '--review-complete','--evidence','review/access.json','--next','Handoff',code=2)

    def test_source_and_observation_tampering_stale(self):
        seed_reviews(self,self.id)
        self.write('review/observations/outside.md','Replaced independent interpretation')
        self.assertFalse(self.cli('review','--id',self.id,'--action','status')['review_complete'])
        self.write('REQUEST.md','Changed source requirement')
        self.cli('review','--id',self.id,'--action','close','--reviewer','outside','--record','review/outside-close.json',code=2)

    def test_traceability_repair_preserves_original_mapping(self):
        seed_reviews(self,self.id)
        original=(self.folder/'review/releases/outside-TRACEABILITY.md').read_bytes()
        self.write('TRACEABILITY.md','Repaired R-001 mechanism and its acceptance mapping')
        self.assertFalse(self.cli('review','--id',self.id,'--action','status')['review_complete'])
        for kind in ('practitioner','outside'):
            self.cli('review','--id',self.id,'--action','close','--reviewer',kind,'--record','review/'+kind+'-close.json')
        self.assertTrue(self.cli('review','--id',self.id,'--action','status')['review_complete'])
        self.assertEqual(original,(self.folder/'review/releases/outside-TRACEABILITY.md').read_bytes())

    def test_unverified_review_cannot_be_ready(self):
        seed_reviews(self,self.id)
        db=tasker.read_json(self.folder/'review/access.json'); db['reviewers'][1]['fresh_context_verified']=False
        tasker.atomic_json(self.folder/'review/access.json',db)
        self.cli('review','--id',self.id,'--action','close','--reviewer','outside','--record','review/outside-close.json',code=2)
        self.assertFalse(self.cli('review','--id',self.id,'--action','status')['ready_for_implementation'])

    def test_readonly_queries_and_invalid_paths_preserve_tree(self):
        before=tasker.inventory(self.root)
        self.cli('lessons','--action','list'); self.cli('debug','--id',self.id,'--action','status')
        self.cli('review','--id',self.id,'--action','status')
        self.assertEqual(before,tasker.inventory(self.root))
        self.cli('debug','--id',self.id,'--action','record','--record','../elsewhere.json',code=2)
        self.cli('debug','--id',self.id,'--action','record',code=2)
        self.assertEqual(before,tasker.inventory(self.root))

    def test_debug_rejects_repeated_evidence_and_bounds_rounds(self):
        self.debug_record(); self.save_debug(); self.save_debug(2)
        for number in (2,3):
            self.debug_record(number=number,continuation={'kind':'failed_check','detail':'Different distinguishing result'})
            self.save_debug()
        self.debug_record(number=4,continuation={'kind':'new_evidence','detail':'Material new input'})
        self.save_debug(2)
        self.write('DECISIONS.md','OWNER-EXT-1: synthetic test-only owner extension, not a real user decision')
        self.save_debug(0,'--extend-decision','OWNER-EXT-1')

    def test_resolved_needs_confirmed_cause_and_both_guard_cases(self):
        self.debug_record(status='resolved'); self.save_debug(2)
        self.debug_record(status='resolved',cause_confirmed=True,correction='Preserved named selection',
            verification='Observed correct output',valid_case='Explicit range still works',failure_case='Ambiguous expansion rejected')
        self.save_debug()
        self.assertEqual(self.cli('debug','--id',self.id,'--action','status')['blockers'],[])
        self.write('debug/observation1.md','Evidence changed after resolution')
        self.assertEqual(len(self.cli('debug','--id',self.id,'--action','status')['blockers']),1)

    def test_blocker_cannot_be_hidden_in_backlog(self):
        self.debug_record(status='backlog'); self.save_debug(2)
        self.debug_record(status='backlog',severity='advisory'); self.save_debug()

    def test_candidate_is_not_active_and_exact_duplicate_merges(self):
        first=self.candidate(); second=self.candidate(trigger='  Boundary wording leaves membership unclear  ')
        self.assertEqual(first['id'],second['id']); self.assertTrue(second['exact_duplicate_merged'])
        self.assertEqual(self.match()['suggestions'],[])
        self.assertEqual(len(self.cli('lessons','--action','list')['lessons']),1)

    def test_acceptance_requires_fresh_other_author_and_signature(self):
        item=self.candidate(); self.accept(item,code=2)
        seed_reviews(self,self.id)
        self.accept({**item,'signature':'wrong'},code=2)
        self.accept(item)
        self.assertEqual(len(self.match()['suggestions']),1)

    def test_new_duplicate_evidence_reopens_acceptance(self):
        seed_reviews(self,self.id); item=self.candidate(); self.accept(item)
        self.write('debug/extra.md','New evidence requires independent review of revised candidate')
        second=self.candidate(evidence=['debug/proof.md','debug/extra.md'])
        self.assertEqual(second['id'],item['id']); self.assertEqual(second['status'],'candidate')
        self.assertEqual(self.match()['suggestions'],[])

    def test_related_lesson_requires_disposition(self):
        seed_reviews(self,self.id); first=self.candidate(); self.accept(first)
        second=self.candidate(action='Use explicit range when every intervening item is requested',scope={'task':'collection','selection':'explicit'})
        self.assertIn(first['id'],second['possible_related']); self.accept(second,code=2)
        self.accept(second,related={first['id']:'Distinct explicit-range case; preserve ambiguous-boundary lesson'},
                    conflicts=[{'id':first['id'],'reason':'Different selection contracts','applicability_difference':'Explicit vs ambiguous'}])
        self.assertEqual(self.match(task='collection',selection='explicit')['suggestions'][0]['id'],second['id'])
        self.assertEqual(self.match()['suggestions'][0]['id'],first['id'])

    def test_missing_facts_and_exclusions_do_not_match(self):
        seed_reviews(self,self.id); item=self.candidate(exclude=[{'source':'restricted'}]); self.accept(item)
        self.assertEqual(self.match(task='collection')['suggestions'],[])
        self.assertEqual(self.match(task='collection',selection='ambiguous',source='restricted')['suggestions'],[])
        self.assertEqual(len(self.match(task='collection',selection='ambiguous',source='open')['suggestions']),1)

    def test_changed_evidence_and_acceptance_report_disable_reuse(self):
        seed_reviews(self,self.id); item=self.candidate(); self.accept(item)
        self.write('review/lesson-'+item['id']+'.md','Edited after acceptance')
        self.assertEqual(self.match()['suggestions'],[])

    def test_local_exception_does_not_change_shared_lesson(self):
        seed_reviews(self,self.id); item=self.candidate(); self.accept(item); self.match()
        before=(self.root/'learning/lessons.json').read_bytes()
        self.write('use.json',{'decision':'exception','affected_ids':'R-001','reason':'Actual local contract differs'})
        self.cli('lessons','--id',self.id,'--action','use','--lesson',item['id'],'--facts','facts.json','--record','use.json')
        self.assertEqual(before,(self.root/'learning/lessons.json').read_bytes())
        self.assertEqual(tasker.read_json(self.folder/'learning.json')['uses'][0]['decision'],'exception')

    def test_archive_preserves_lesson_evidence_delete_does_not(self):
        seed_reviews(self,self.id); item=self.candidate(); self.accept(item)
        args=['start','--request','Next task','--action','archive','--ids',self.id]
        preview=self.cli(*args); self.cli(*args,'--confirm',preview['confirmation_token'])
        listed=self.cli('lessons','--action','list')['lessons']; self.assertTrue(listed[0]['usable'])
        self.assertFalse(self.folder.exists())
        self.assertEqual(len(list((self.root/'archives').glob('*.zip'))),1)

    def test_permanent_delete_disables_lesson_without_erasing_it(self):
        seed_reviews(self,self.id); item=self.candidate(); self.accept(item)
        args=['start','--request','Next task','--action','delete','--ids',self.id]
        preview=self.cli(*args); self.cli(*args,'--confirm',preview['confirmation_token'])
        listed=self.cli('lessons','--action','list')['lessons']; self.assertFalse(listed[0]['usable'])
        self.assertEqual(listed[0]['status'],'accepted')

    def test_supersede_needs_distinct_accepted_replacement(self):
        seed_reviews(self,self.id); first=self.candidate(); self.accept(first)
        self.write('retire.json',{'reason':'No longer useful','replacement':first['id']})
        self.cli('lessons','--id',self.id,'--action','supersede','--lesson',first['id'],'--record','retire.json',code=2)
        self.cli('lessons','--id',self.id,'--action','retire','--lesson',first['id'],'--record','retire.json')
        self.assertEqual(self.match()['suggestions'],[])

    def test_normalized_scope_key_collision_rejected(self):
        self.write('bad-facts.json',{'tool-version':'one',' tool-version ':'two'})
        self.cli('lessons','--id',self.id,'--action','match','--facts','bad-facts.json',code=2)

    def test_shared_learning_and_code_changes_visible_on_resume(self):
        self.candidate()
        resumed=self.cli('resume','--id',self.id)
        self.assertIn({'path':'@root/learning/lessons.json','change':'modified'},resumed['changed_since_checkpoint'])

    def test_binary_and_empty_source_files_can_be_reviewed(self):
        self.write('inputs/001-binary.pdf', 'temporary')
        (self.folder/'inputs/001-binary.pdf').write_bytes(b'%PDF-\xff\x00\x80')
        (self.folder/'inputs/002-empty.txt').write_bytes(b'')
        sources=tasker.read_json(self.folder/'sources.json')
        sources += [{'managed_path':'inputs/001-binary.pdf'},{'managed_path':'inputs/002-empty.txt'}]
        tasker.atomic_json(self.folder/'sources.json',sources)
        seed_reviews(self,self.id)
        self.assertTrue(self.cli('review','--id',self.id,'--action','status')['review_complete'])

    def test_request_file_keeps_bom_crlf_exact_bytes(self):
        source=self.root.parent/'original.txt'; raw=b'\xef\xbb\xbfExact request\r\nKeep these newlines\r\n'
        source.write_bytes(raw)
        result=self.cli('start','--request-file',str(source),'--action','keep')
        self.assertEqual((self.root/'runs'/result['new_run_started']/'REQUEST.md').read_bytes(),raw)

    def test_old_revision_reviewers_do_not_block_new_revision(self):
        seed_reviews(self,self.id)
        self.write('REQUEST.md','Corrected actual governing request revision')
        seed_reviews(self,self.id,prefix='revision-two-')
        status=self.cli('review','--id',self.id,'--action','status')
        self.assertTrue(status['ready_for_implementation'])
        self.assertEqual(sum(r['governing_revision'] for r in status['reviewers']),2)
        self.assertEqual(len(status['reviewers']),4)

    def test_debug_extension_is_one_use(self):
        for n in (1,2,3):
            self.debug_record(number=n,continuation={'kind':'failed_check','detail':'New failed case'})
            self.save_debug()
        self.write('DECISIONS.md','OWNER-EXT-1 synthetic test extension')
        self.debug_record(number=4,continuation={'kind':'new_evidence','detail':'New observed output'})
        self.save_debug(0,'--extend-decision','OWNER-EXT-1')
        self.debug_record(number=5,continuation={'kind':'new_evidence','detail':'Another observed output'})
        self.save_debug(2,'--extend-decision','OWNER-EXT-1')

    def test_claim_evidence_must_exist_and_is_hashed(self):
        seed_reviews(self,self.id)
        base=['checkpoint','--id',self.id,'--stage','complete','--output','SOLUTION.md',
              '--review-complete','--owner-approved','--next','Handoff']
        self.cli(*base,'--evidence','nonexistent.md',code=2)
        self.cli(*base,'--evidence','review/execution.md')
        state=self.cli('resume','--id',self.id)['state']
        self.assertEqual(state['claim_evidence'][-1]['artifact']['sha256'],tasker.digest((self.folder/'review/execution.md').read_bytes()))

    def test_lesson_metadata_edits_disable_reuse_and_prior_acceptance_retained(self):
        seed_reviews(self,self.id); item=self.candidate(); self.accept(item)
        db=tasker.read_json(self.root/'learning/lessons.json')
        db['lessons'][0]['conflicts']=[{'id':'LSN-999','reason':'Changed accepted advice','applicability_difference':'Unknown'}]
        tasker.atomic_json(self.root/'learning/lessons.json',db)
        self.assertEqual(self.match()['suggestions'],[])
        self.write('extra.md','Additional specific observation')
        self.candidate(evidence=['debug/proof.md','extra.md'])
        history=tasker.read_json(self.root/'learning/lessons.json')['history']
        self.assertTrue(any(row.get('previous',{}).get('acceptance') for row in history if row.get('previous')))

    def test_unchanged_duplicate_submission_does_not_grow_registry(self):
        self.candidate(); before=(self.root/'learning/lessons.json').read_bytes()
        self.candidate()
        self.assertEqual(before,(self.root/'learning/lessons.json').read_bytes())

    def test_changed_claim_evidence_is_not_current_approval(self):
        seed_reviews(self,self.id)
        self.write('approval.md','Synthetic fixture approval and user validation, not a real owner claim')
        self.cli('checkpoint','--id',self.id,'--stage','complete','--output','SOLUTION.md',
                 '--review-complete','--user-validated','--owner-approved','--evidence','approval.md','--next','Handoff')
        self.assertTrue(self.cli('resume','--id',self.id)['current_claims']['owner_approved'])
        self.write('approval.md','Changed after recorded approval')
        result=self.cli('resume','--id',self.id)
        self.assertFalse(result['current_claims']['owner_approved'])
        self.assertFalse(result['current_claims']['user_validated'])
        self.assertTrue(result['state']['claim_evidence'][-1]['owner_approved'])
        self.cli('checkpoint','--id',self.id,'--stage','review','--next','Review current revision')
        self.assertFalse(self.cli('resume','--id',self.id)['state']['owner_approved'])

    def test_fresh_scaffold_does_not_copy_used_learning(self):
        self.candidate()
        destination=self.root.parent/'fresh-install'
        install(self.root,destination)
        self.assertEqual(tasker.read_json(destination/'learning/lessons.json')['lessons'],[])
        before=(self.root/'learning/lessons.json').read_bytes()
        install(SOURCE,self.root)
        self.assertEqual(before,(self.root/'learning/lessons.json').read_bytes())


if __name__=='__main__':unittest.main(verbosity=2)
