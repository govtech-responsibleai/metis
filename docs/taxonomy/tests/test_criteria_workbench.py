import copy
import json
import importlib.util
import tempfile
import unittest
from pathlib import Path

from src.criteria_workbench.core import (
    PROTOCOL, case_hash, digest, documents, load_versions, paired_report,
    regression_gate, resolve, retrieve, scorecard, validate_corpus,
    validate_lineage, validate_reviews,
    validate_redundancy, redundancy_summary,
)
from src.criteria_workbench.__main__ import build, freeze, load_vectors, projection, write


def fixture():
    criteria = [dict(id='c-privacy',name='Privacy',group='Safety',definition='Protect personal data.',guidance='Collection and disclosure.',example='A private record.',references='',record=2),
                dict(id='c-task',name='Task success',group='Quality',definition='Achieve the goal.',guidance='Verify the final state.',example='',references='',record=3)]
    versions=[dict(id=v,sha256=digest(v),criteria=copy.deepcopy(criteria),source=v+'.csv',identity_note='') for v in ('v7','v8')]
    item=dict(id='r1',requirement='Protect personal data from disclosure.',source='Independent source',source_path='source.json',source_records=['1'],source_url='',source_sha256=digest('source'),scenario='Handle a customer record.',evidence='Check recipients and permissions.',group_id='family1',split='development',curation='approved',importance='critical',expected_scope='in_scope',curator='Curator',curation_note='Atomic requirement; reviewed provenance.',concern='Privacy',exposure='Development',variant_of='')
    return versions,[item]


def review(v,item,status='explicit',reviewer='A',role='assessor'):
    ids=['c-privacy'] if status in ('explicit','partial') else ['c-privacy','c-task'] if status=='combination' else []
    return dict(version=v['id'],requirement_id=item['id'],taxonomy_hash=v['sha256'],requirement_hash=case_hash(item),protocol_hash=digest(PROTOCOL),reviewer=reviewer,role=role,status=status,criteria=ids,excerpts={c['id']:c['definition'] for c in v['criteria'] if c['id'] in ids},rationale='Definition supports this requirement.',clarity='clear',fallback=False,seconds=12,combination_note='Both distinct components are required.' if status=='combination' else '')


class CoverageTests(unittest.TestCase):
    def setUp(self):
        self.v,self.items=fixture()

    def test_no_review_is_not_missing_or_zero_coverage(self):
        result=scorecard(self.v,self.items,[])['v8']['development']
        self.assertIsNone(result['full_coverage'])
        self.assertEqual(result['counts'],{'unreviewed':1})
        self.assertEqual(result['review_completion'],0)

    def test_candidate_similarity_does_not_create_verdicts(self):
        docs=documents(self.v,self.items)
        candidates,matrices=retrieve(self.v,self.items,docs)
        self.assertEqual(candidates['v8']['r1'][0]['criterion_id'],'c-privacy')
        self.assertEqual(matrices['v8'][0][0],1)
        self.assertIsNone(resolve([]))

    def test_review_hashes_and_quotes_are_enforced(self):
        r=review(self.v[0],self.items[0])
        validate_reviews([r],self.v,self.items)
        for field in ('taxonomy_hash','requirement_hash','protocol_hash'):
            bad={**r,field:'stale'}
            with self.assertRaisesRegex(ValueError,'Stale'):validate_reviews([bad],self.v,self.items)
        r['excerpts']={'c-privacy':'Invented support'}
        with self.assertRaisesRegex(ValueError,'verbatim'):validate_reviews([r],self.v,self.items)

    def test_pending_reference_cannot_count_as_evidence(self):
        self.items[0]['curation']='pending'
        with self.assertRaisesRegex(ValueError,'Curate'):validate_reviews([review(self.v[0],self.items[0])],self.v,self.items)
        self.assertEqual(scorecard(self.v,self.items,[])['v7']['development']['eligible'],0)

    def test_combination_needs_explanation_and_multiple_criteria(self):
        r=review(self.v[0],self.items[0],'combination')
        validate_reviews([r],self.v,self.items)
        r['combination_note']=''
        with self.assertRaises(ValueError):validate_reviews([r],self.v,self.items)

    def test_disagreement_remains_unresolved_until_adjudicated(self):
        a=review(self.v[0],self.items[0])
        b=review(self.v[0],self.items[0],'missing','B')
        self.assertTrue(resolve([a,b])['conflict'])
        adj=review(self.v[0],self.items[0],reviewer='C',role='adjudicator')
        self.assertEqual(resolve([a,b,adj])['status'],'explicit')
        adj2=review(self.v[0],self.items[0],'missing','D','adjudicator')
        self.assertTrue(resolve([a,b,adj,adj2])['conflict'])

    def test_pairwise_agreement_and_completion_use_different_denominators(self):
        rs=[review(self.v[0],self.items[0]),review(self.v[0],self.items[0],'missing','B')]
        s=scorecard(self.v,self.items,rs)['v7']['development']
        self.assertEqual(s['agreement'],0)
        self.assertEqual(s['assessed'],0)
        self.assertIsNone(s['full_coverage'])

    def test_paired_regression_and_critical_gate(self):
        rs=[review(self.v[0],self.items[0]),review(self.v[1],self.items[0],'partial')]
        p=paired_report('v7','v8',self.items,rs)
        self.assertEqual(p['rows'][0]['change'],'regression')
        self.assertEqual(p['uncertainty']['development']['full_coverage_delta'],-1)
        gate=regression_gate(p,self.items,'development',1,5)
        self.assertEqual(gate['critical_regressions'],['r1'])
        self.assertEqual(gate['status'],'needs_review')

    def test_gate_does_not_pass_without_independent_set(self):
        p=paired_report('v7','v8',self.items,[])
        self.assertEqual(regression_gate(p,self.items)['status'],'needs_review')

    def test_scope_change_not_counted_as_gain(self):
        p=paired_report('v7','v8',self.items,[review(self.v[0],self.items[0],'out_of_scope'),review(self.v[1],self.items[0])])
        self.assertEqual(p['rows'][0]['change'],'needs_review')
        self.assertEqual(p['uncertainty'],{})

    def test_related_or_duplicate_cases_cannot_cross_splits(self):
        a=self.items[0]
        b={**a,'id':'r2','split':'heldout','independence_note':'New independent collection'}
        with self.assertRaisesRegex(ValueError,'cross'):validate_corpus({'schema_version':1,'items':[a,b]})
        b['group_id']='another'
        with self.assertRaisesRegex(ValueError,'cross'):validate_corpus({'schema_version':1,'items':[a,b]})

    def test_bootstrap_respects_case_families(self):
        items=[{**self.items[0],'id':f'r{i}','group_id':f'g{i}'} for i in range(6)]
        rs=[review(v,r,'missing' if v['id']=='v7' else 'explicit') for r in items for v in self.v]
        p=paired_report('v7','v8',items,rs)['uncertainty']['development']
        self.assertEqual(p['independent_groups'],6)
        self.assertEqual(p['bootstrap_95_interval'],[1,1])

    def test_lineage_requires_correct_cardinality_and_hashes(self):
        r=dict(before='v7',after='v8',before_hash=self.v[0]['sha256'],after_hash=self.v[1]['sha256'],from_ids=['c-privacy'],to_ids=['c-privacy'],kind='rename',reviewer='A',rationale='Definition preserved')
        validate_lineage([r],self.v)
        r['kind']='split'
        with self.assertRaisesRegex(ValueError,'cardinality'):validate_lineage([r],self.v)

    def test_redundancy_disagreement_is_not_reported_as_duplicate(self):
        r=dict(version='v8',taxonomy_hash=self.v[1]['sha256'],criteria=['c-privacy','c-task'],judgement='duplicate',reviewer='A',rationale='Test boundary judgement')
        other={**r,'reviewer':'B','judgement':'distinct'}
        validate_redundancy([r,other],self.v)
        self.assertEqual(redundancy_summary([r,other],self.v)['v8']['counts'],{'unresolved':1})
        with self.assertRaises(ValueError):validate_redundancy([r,r],self.v)

    def test_embeddings_are_bound_to_exact_text_and_order(self):
        docs=documents(self.v,self.items)
        with tempfile.TemporaryDirectory() as temp:
            path=Path(temp)/'vectors.json'
            write(path,{'documents_hash':digest(docs),'model':'test fixture','vectors':[[3,4] for _ in docs]})
            vectors,_=load_vectors(path,docs)
            self.assertEqual(vectors[0],[.6,.8])
            with self.assertRaisesRegex(ValueError,'changed'):load_vectors(path,list(reversed(docs)))
            write(path,{'documents_hash':digest(docs),'model':'test fixture','vectors':[[0,0] for _ in docs]})
            with self.assertRaisesRegex(ValueError,'Zero'):load_vectors(path,docs)

    @unittest.skipUnless(importlib.util.find_spec('numpy'), 'Optional NumPy not installed')
    def test_projection_preserves_document_identity_and_joint_fit(self):
        docs=[{'id':str(i),'kind':'criterion'} for i in range(4)]
        result=projection([[1,0,0],[0,1,0],[0,0,1],[1,0,0]],docs,'pca')
        self.assertEqual([p['id'] for p in result['points']],['0','1','2','3'])
        self.assertEqual(result['points'][0]['x'],result['points'][3]['x'])
        self.assertTrue(0<=result['explained_variance_2d']<=1.00000001)


class InventoryTests(unittest.TestCase):
    def test_fill_down_and_sidecar_exclusion(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);(root/'taxonomy').mkdir()
            (root/'taxonomy/taxonomy_v2.csv').write_text('Dimension,Sub-Dimension,Attribute,Attribute Definition\nEvaluation Aspect,Quality,Correctness,Correct output\n,,Completeness,All parts\nEvaluation Target,Atomic,Artifact,Deliverable\n')
            (root/'taxonomy/taxonomy_v2_change_map.csv').write_text('not,a,taxonomy\n')
            vs=load_versions(root)
            self.assertEqual(len(vs),1)
            self.assertEqual([c['name'] for c in vs[0]['criteria']],['Correctness','Completeness'])
            freeze(root,root/'work',vs)
            snapshot=root/'work/snapshots'/f"{vs[0]['sha256']}.csv"
            snapshot.write_text('corrupt')
            with self.assertRaisesRegex(ValueError,'integrity'):freeze(root,root/'work',vs)

    def test_dashboard_escapes_embedded_html(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);(root/'taxonomy').mkdir()
            for v in ('v7','v8'):
                (root/f'taxonomy/taxonomy_{v}.csv').write_text('Dimension,Sub-Dimension,Attribute,Attribute Definition\nEvaluation criterion,Quality,Correctness,Correct output\n')
            _,items=fixture();items[0]['requirement']='</script><script>window.BAD=true</script>'
            write(root/'data/criteria_workbench/corpus.json',{'schema_version':1,'items':items})
            bundle=build(root)
            html=(root/'reports/criteria_comparison.html').read_text()
            self.assertNotIn('</script><script>window.BAD',html)
            self.assertEqual(bundle['reviews'],[])
            self.assertFalse(bundle['projection']['available'])


if __name__=='__main__':unittest.main()
