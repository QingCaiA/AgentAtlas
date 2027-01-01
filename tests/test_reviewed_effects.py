import unittest
from agentatlas.use_stats import summary
from agentatlas.research_flow import gate
from types import SimpleNamespace


class ReviewedEffects(unittest.TestCase):
    def test_manual_counts_do_not_change_reviewed(self):
        site=dict(source='SOURCE',tool='s',hash='a',caller='w',caller_hash='c',target='TARGET',
                  at_entry=False,body=True,effects=[dict(step='consumer',discharged=[dict(name='H')])])
        data=dict(rows=[site],excluded=[],warnings=[],methods='v')
        event=dict(site,kind='discharged',count=18,note='manual')
        counts=summary(data,[event],mode='effects')['counts']
        self.assertEqual(counts['reported_discharged'],18)
        self.assertEqual(counts['reviewed_discharged'],1)
        self.assertEqual(counts['proof_sites'],1)
        self.assertEqual(summary(dict(data,rows=[]),[event],mode='effects')['total'],0)

    def test_review_gate(self):
        b=SimpleNamespace(studies=dict(A=dict(summary='prior',limits='bound')),history={'A':dict(relations=[])})
        row=dict(kind='idea',study='A',question='q',quote='q',id='X',status='candidate')
        for status,expected in [('refuted','stale'),('solved','stale'),('narrowed','review'),('suspect','review')]:
            f=dict(state=status,label=status,stale=expected=='stale',reason='test')
            r=gate(b,dict(row,freshness=f))
            self.assertEqual(r['state'],expected)
            self.assertTrue(r['reasons'])
            self.assertFalse(r['verified'])
