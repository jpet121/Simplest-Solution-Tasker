"""Regression checks from the fresh senior red-team pass; identities are synthetic."""
import sys
import unittest
sys.dont_write_bytecode=True
import test_quality as fixtures
import tasker
import quality


class RedTeam(unittest.TestCase):
    setUp = fixtures.setup_workspace

    def test_recheck_rejects_an_empty_affected_id(self):
        snapshot = quality.validation_files(self.root, self.folder)
        change = {'kind': 'engineering_or_operating_change', 'reason': 'Recheck the current method',
                  'affected_ids': ['R-01', '  '],
                  'validation_signature': tasker.digest(tasker.canonical(snapshot).encode('utf-8'))}
        with self.assertRaises(tasker.SafetyError):
            quality.classify_change(self.root, self.folder, {}, {'change_classification': change})

    def test_released_trace_snapshot_cannot_be_replaced(self):
        fixtures.seed_reviews(self.q, self.run)
        entry = quality.review_db(self.folder)['reviewers'][0]
        self.assertTrue(quality.release_current(self.root, self.folder, entry))
        trace = self.folder / entry['released_traceability']['path']
        trace.write_text('Changed after release', encoding='utf-8')
        self.assertFalse(quality.release_current(self.root, self.folder, entry))

    def test_fact_symbols_and_case_preserved(self):
        fixtures.seed_reviews(self.q,self.run)
        item=self.q.candidate(scope={'language':'C++','unit':'Pa'})
        self.q.accept(item)
        self.assertEqual(len(self.q.match(language='C++',unit='Pa')['suggestions']),1)
        for language,unit in [('C#','Pa'),('C','Pa'),('C++','pa')]:
            self.assertEqual(self.q.match(language=language,unit=unit)['suggestions'],[])

    def test_opposite_predicates_never_exact_merge(self):
        first=self.q.candidate(trigger='Temperature > 5',action='Flag row',limits='Only this comparison')
        second=self.q.candidate(trigger='Temperature < 5',action='Flag row',limits='Only this comparison')
        self.assertNotEqual(first['id'],second['id'])
        self.assertFalse(second['exact_duplicate_merged'])
        self.assertIn(first['id'],second['possible_related'])

    def test_case_only_rule_difference_requires_review_not_silent_merge(self):
        first=self.q.candidate(action='Compare A to B')
        second=self.q.candidate(action='Compare a to B')
        self.assertNotEqual(first['id'],second['id'])
        self.assertIn(first['id'],second['possible_related'])

    def test_changed_context_cannot_authorize_lesson(self):
        fixtures.seed_reviews(self.q,self.run)
        self.q.write('review/contexts/outside/REQUEST.md','Altered after independent first reading')
        item=self.q.candidate();self.q.accept(item,code=2)

    def test_accepted_context_addition_stales_reuse(self):
        fixtures.seed_reviews(self.q,self.run);item=self.q.candidate();self.q.accept(item)
        self.q.write('review/contexts/outside/unregistered.md','Extra material was not in original context')
        self.assertEqual(self.q.match()['suggestions'],[])

    def test_archived_context_tamper_still_stales_lesson(self):
        fixtures.seed_reviews(self.q,self.run);item=self.q.candidate();self.q.accept(item)
        self.q.write('review/contexts/outside/REQUEST.md','Changed context before an otherwise valid archive')
        args=['start','--request','Another fixture','--action','archive','--ids',self.run]
        token=self.q.cli(*args)['confirmation_token'];self.q.cli(*args,'--confirm',token)
        self.assertFalse(self.q.cli('lessons','--action','list')['lessons'][0]['usable'])

    def test_new_duplicate_contributor_cannot_self_approve(self):
        fixtures.seed_reviews(self.q,self.run);first=self.q.candidate();self.q.accept(first)
        self.q.write('debug/additional-proof.md','New distinct proof contributed by practitioner')
        second=self.q.candidate(evidence=['debug/proof.md','debug/additional-proof.md'],author_session='fixture-practitioner')
        self.q.write('review/self-review.md','Synthetic self-approval attempt')
        self.q.write('self-approve.json',{'reviewer':'practitioner','signature':second['signature'],
            'report':'review/self-review.md','sanitized':True,'related_dispositions':{},'conflicts':[]})
        self.q.cli('lessons','--id',self.run,'--action','accept','--lesson',second['id'],'--record','self-approve.json',code=2)
        self.q.accept(second)
        self.assertEqual(len(self.q.match()['suggestions']),1)

    def test_old_identity_acceptance_not_silently_upgraded(self):
        fixtures.seed_reviews(self.q,self.run);item=self.q.candidate();self.q.accept(item)
        db=tasker.read_json(self.root/'learning/lessons.json')
        db['lessons'][0].pop('identity_version',None)
        tasker.atomic_json(self.root/'learning/lessons.json',db)
        self.assertEqual(self.q.match()['suggestions'],[])

    def test_renamed_or_reordered_debug_bytes_not_new_evidence(self):
        data=self.q.debug_record();self.q.save_debug()
        self.q.write('debug/copied.md',(self.folder/data['evidence'][0]).read_text())
        data['evidence']=['debug/copied.md'];data['continuation']={'kind':'new_evidence','detail':'Same bytes renamed'}
        self.q.write('debug/issue.json',data);self.q.save_debug(2)

    def test_changed_check_and_assumption_keep_unchanged_supporting_evidence(self):
        data=self.q.debug_record();self.q.save_debug()
        for kind,meaning in [('failed_check','Different input/check revision was actually exercised'),
                             ('material_assumption','A distinct consequential assumption remains unresolved')]:
            distinction='debug/'+kind+'.md';self.q.write(distinction,meaning)
            data['continuation']={'kind':kind,'detail':meaning,'distinction':[distinction]}
            self.q.write('debug/issue.json',data);self.q.save_debug()

    def test_complete_requires_canonical_solution_even_from_inherited_state(self):
        fixtures.seed_reviews(self.q,self.run)
        base=['checkpoint','--id',self.run,'--stage','complete','--review-complete','--evidence','review/access.json','--next','Handoff']
        self.q.cli(*base,'--output','REQUEST.md',code=2)
        state=tasker.read_json(self.folder/'state.json');state['authoritative_output']='REQUEST.md'
        tasker.atomic_json(self.folder/'state.json',state)
        self.q.cli(*base,code=2)
        self.q.cli(*base,'--output','SOLUTION.md')

    def test_agent_decision_recheck_reuses_actual_original_reviewer_contexts(self):
        fixtures.seed_reviews(self.q,self.run)
        self.q.write('DECISIONS.md','# ENG-001\nActor: agent. Use ordinary text; owner requirements unchanged.\n')
        status=self.q.cli('review','--id',self.run,'--action','status')
        self.assertFalse(status['ready_for_implementation'])
        self.assertEqual(sum(r['governing_revision'] for r in status['reviewers']),2)
        for name in ('practitioner','outside'):
            self.q.write('review/'+name+'-recheck.md','Synthetic actual recheck of the updated agent decision log and unchanged scope')
            self.q.write('review/'+name+'-recheck.json',{'session':'fixture-'+name,'report':'review/'+name+'-recheck.md',
                'disposition':'ready','open_ids':[],'change_classification':{
                    'kind':'engineering_or_operating_change','reason':'Only implementation/continuity record; requirements unchanged',
                    'affected_ids':['R-001'],'validation_signature':status['validation_signature']}})
            self.q.cli('review','--id',self.run,'--action','close','--reviewer',name,'--record','review/'+name+'-recheck.json')
        self.assertTrue(self.q.cli('review','--id',self.run,'--action','status')['ready_for_implementation'])

    def test_material_owner_change_not_treated_as_routine_recheck(self):
        fixtures.seed_reviews(self.q,self.run)
        self.q.write('DECISIONS.md','# OWNER-002\nActor: owner. Change mandatory output and scope.\n')
        status=self.q.cli('review','--id',self.run,'--action','status')
        self.q.write('review/owner-change.json',{'session':'fixture-outside','report':'review/outside-closure.md',
            'disposition':'ready','open_ids':[],'change_classification':{'kind':'material_owner_change',
                'reason':'Scope changed','affected_ids':['R-001'],'validation_signature':status.get('validation_signature')}})
        self.q.cli('review','--id',self.run,'--action','close','--reviewer','outside','--record','review/owner-change.json',code=2)

    def test_lesson_use_record_cannot_override_selected_identity(self):
        fixtures.seed_reviews(self.q,self.run);item=self.q.candidate();self.q.accept(item);self.q.match()
        self.q.write('use.json',{'decision':'apply','affected_ids':'R-001','reason':'Synthetic valid use',
                               'id':'LSN-999','signature':'invented'})
        self.q.cli('lessons','--id',self.run,'--action','use','--lesson',item['id'],'--facts','facts.json','--record','use.json')
        saved=tasker.read_json(self.folder/'learning.json')['uses'][-1]
        self.assertEqual(saved['id'],item['id']);self.assertEqual(saved['signature'],item['signature'])


if __name__=='__main__':unittest.main(verbosity=2)
