import tempfile,unittest
from pathlib import Path
from agentatlas import ranking as r
from agentatlas.prospect import rank_table,save
from agentatlas.store import Store
from agentatlas.service import Service
from collections import defaultdict,Counter


def fixture():
    cards={}
    rows=[]
    for i,topic in enumerate([2,2,3,4,5,6,7,8,9,10]):
        k=f'A-R{topic:02}-{i}'
        cards[k]=dict(title='sample',verification='',status='test')
        rows.append(dict(id='G-'+str(i),study=k,kind='choice',quote='Example '+chr(65+i)*8,
                         question='能否得到准确值？',status='candidate',source='summary',origin='sample'))
    ctx=dict(theorems={},neighbors=defaultdict(set),cases=Counter(),cards=cards,
             hist=defaultdict(lambda:dict(predecessors=[],revisions=[])))
    return rows,ctx


class TestRank(unittest.TestCase):
    def test_stable(self):
        rows,ctx=fixture()
        result=r.rank(rows,ctx)
        self.assertEqual(result,r.rank(list(reversed(rows)),ctx))
        self.assertEqual(result['selected'],['G-0','G-2','G-3','G-4','G-5'])
        for rec in result['ranking']:
            self.assertEqual(rec['score'],sum(rec['parts'].values()))
            self.assertTrue(all(0<=v<=r.MAXIMA[k] for k,v in rec['parts'].items()))
    def test_gates(self):
        rows,c=fixture()
        rows[0]['status']='local_result'
        rows[1]['status']='check_successor'
        c['hist'][rows[2]['study']]['revisions']=['v2']
        rows[3]['kind']='formal'
        rows[4]['quote']=rows[5]['quote']
        self.assertEqual(r.rank(rows[:6],c)['selected'],['G-4'])
    def test_safe(self):
        rows,c=fixture()
        rows[0]['question']='=1+2'
        self.assertIn("'=1+2",rank_table(r.rank(rows,c)['ranking']))
        with tempfile.TemporaryDirectory() as d:
            out=Path(d)/'f'
            save(out,'immutable')
            with self.assertRaises(FileExistsError):save(out,'abc')
            api=Service(Store(d,create=True))
            self.assertFalse(api.call('rank')['selected'])
            with self.assertRaises(ValueError):api.call('rank',offset=-1)
    def test_copies(self):
        rows,ctx=fixture()
        rows[2]['copies']=[rows[0]['study']]
        self.assertEqual(len(r.rank(rows[:3],ctx)['selected']),1)
