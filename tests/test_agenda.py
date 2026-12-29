import json,shutil,tempfile,unittest
from pathlib import Path
from agentatlas.agenda import gaps,caution,history
from agentatlas.scan import blind
from agentatlas.store import Store,HOME
from agentatlas.service import Service
from agentatlas.incremental import compare
from agentatlas.kernel import parse_output


class Rules(unittest.TestCase):
    def test_synthetic(self):
        lines=['最小值为 17 或 19。','清单仅限于 4、8 行。','对充分大 n 有 n^2/L < h(B,n) ≤ 6n^3。',
               '设系统紧且不含空集时，存在唯一延拓。']
        self.assertEqual([r['kind'] for r in blind(lines)],['choice','cases','order','scope'])
        self.assertEqual(blind(['设 n=u^a，2<p<q 为素数。','未覆盖区域有唯一标记。','当且仅当满足 C1，存在延拓。']),[])
        self.assertEqual(list(gaps(dict(summary='未覆盖区域有唯一标记。',limits='未做外部查新。'))),[])
    def test_caution(self):
        self.assertFalse(caution('这是一段普通讨论。'))
        for s in ['各自存在，故能同时成立','子图的上界回传','数值代入后推广到所有参数','充分检验失败']:
            self.assertEqual(len(caution(s)),1)
    def test_revisions(self):
        a=dict(title='x',status='v',summary='y',verification='z')
        edges=[dict(src=u,dst=v,revision=True) for u,v in [('a','b'),('b','c'),('c','a')]]
        self.assertEqual([r['id'] for r in history(edges,dict.fromkeys('abc',a),'a')['revisions']],['b','c'])
    def test_plan(self):
        current=dict(a='x',b='z',c=None,d='w',e='v')
        old={k:dict(key='x',status='verified') for k in 'abc'}
        old['d']=dict(key='w',status='composition')
        self.assertEqual([r['action'] for r in compare(current,old)],
                         ['historical','changed','unavailable','retry','new'])
    def test_errors(self):
        log='AA {"jobs":1}\nAA {"id":"one","status":"verified"}\nAA {"finished":1}'
        jobs=[dict(key='one')]
        self.assertTrue(parse_output(log,'',0,jobs))
        for out,err,code in [(log,'exception',0),(log+'\ninternal panic','',0),(log,'',1),(log.replace('one','two'),'',0)]:
            with self.assertRaises(ValueError):parse_output(out,err,code,jobs)
    def test_empty(self):
        with tempfile.TemporaryDirectory() as d:
            a=Service(Store(d,create=True))
            self.assertEqual(a.call('agenda')['total'],0)
            self.assertEqual(a.call('lessons')['total'],0)
