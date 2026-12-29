import unittest,tempfile
from pathlib import Path
from types import SimpleNamespace
from agentatlas.research_flow import gate,coverage,add_context
from agentatlas.service import Service
from agentatlas.store import Store

class Flow(unittest.TestCase):
    def setUp(self):
        self.b=SimpleNamespace(studies={x:dict(title=x,summary='有界子类下可证',limits='特殊域',status='通过',doc=x,_rev=i) for i,x in enumerate('ABC')})
        self.b.history={x:dict(relations=[]) for x in self.b.studies}
        self.r=dict(study='A',id='X',kind='open',quote='限森林，判定是否小阶，勿称精确阶',question='可否补全',status='candidate')
    def test_gate(self):
        self.assertEqual(gate(self.b,self.r)['state'],'review')
        self.r.update(quote='一般图判据仍开放')
        self.assertEqual(gate(self.b,self.r)['state'],'candidate')
        self.r.update(kind='scope',question='放宽「 n≥4 」后成立吗')
        self.assertTrue(gate(self.b,self.r)['reasons'])
    def test_lineage(self):
        for a,b in ['AB','BC','CA','AX']:
            self.b.history[a]['relations'].append(dict(src=a,dst=b,kind='定理演化',revision=False,reason='前项'))
        g=gate(self.b,self.r)
        self.assertEqual(set(g['all_follow_ids']),{'B','C'})
        self.assertFalse(g['verified'])
    def test_supplement(self):
        rows=[dict(id='A',predecessors=['C','X'],relations=[],title='修订',status='发布')]
        out=add_context(self.b,dict(studies=rows,topic='A'))
        self.assertEqual([t['id'] for t in out['parent_context']],['C'])
        self.assertEqual(len(out['studies']),1)
    def test_absent(self):
        with tempfile.TemporaryDirectory() as p:
            svc=Service(Store(p,create=True))
            for op in ['reviewpack','dossier']:
                with self.assertRaises(ValueError):svc.call(op,id='missing')
            self.assertEqual(svc.call('screen')['total'],0)
