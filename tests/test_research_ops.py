import tempfile,unittest
from pathlib import Path
from agentatlas.lean_audit import validate_stream,closure,change_plan,parse419
from agentatlas.audit_436 import parse
from agentatlas.use_stats import summary
from agentatlas.route_risk import search

class Verification(unittest.TestCase):
    def test_false_pass(self):
        validate_stream(0,'PASS','')
        for r in [(1,'PASS',''),(0,'PASS','private name conflict'),(0,'panic\nPASS',''),(0,'warning: uses sorry\nPASS','')]:
            with self.assertRaises(ValueError):validate_stream(*r)
    def test_stream(self):
        r='MODULE\tOne\t1\nDELTA\t1\nGRAPH nodes=2 axioms=#[]\nAX\tOne\tn\ttheorem\t#[]\nREPLAY\tOne\tn\nPASS modules=1 entries=1 unique=1 copies=0\n'
        self.assertEqual(parse(r,['One'],['n'])['physical'],1)
        for x in [r+'garbage',r.replace('#[]','#[sorryAx]'),r.replace('REPLAY\tOne\tn',''),r.replace('entries=1','entries=2')]:
            with self.assertRaises((RuntimeError,ValueError)):parse(x,['One'],['n'])
        with self.assertRaises(ValueError):parse(r,['One'],['other'])
    def test_419(self):
        sample='MODULE A 1\nTHEOREM test\nPHYSICAL 1 unique 1 duplicates 0\nAXIOMS 1 declarations, 1 visited, union #[]\nBATCH A 1\nAXIOMS 1 declarations, 1 visited, union #[]\nPASS kernel replay: 1 modules, 1 declarations, 1 theorems'
        self.assertEqual(parse419(sample,['A'],['test'])['physical'],1)
        with self.assertRaises(ValueError):parse419(sample.replace('BATCH A 1','BATCH A 2'),['A'],['test'])
    def test_closure(self):
        with tempfile.TemporaryDirectory() as d:
            d=Path(d)
            (d/'A.lean').write_text('import Std\n-- sorry\n',encoding='utf8')
            (d/'B.lean').write_text('import A\n',encoding='utf8')
            old=closure(d,'B')
            (d/'A.lean').write_text('import Std\n-- comment\n',encoding='utf8')
            self.assertEqual(change_plan(closure(d,'B'),old,True),['A','B'])
            for t in ['import B','theorem a : True := by sorry','axiom bad : False','import Missing']:
                (d/'A.lean').write_text(t,encoding='utf8')
                with self.assertRaises(ValueError):closure(d,'B')
            with self.assertRaises(ValueError):closure(d,'../X')
class Use(unittest.TestCase):
    def test_report_is_not_call(self):
        site=dict(source='R11',tool='x',hash='a',caller='w',caller_hash='e',target='R21',at_entry=True,body=False)
        data=dict(rows=[site],excluded=[],warnings=[],methods='v')
        record=dict(site,kind='blocked',note='blocked')
        r=summary(data,[record])
        self.assertEqual(r['counts']['proof_sites'],1)
        self.assertEqual(r['counts']['body_sites'],0)
        self.assertEqual(r['counts']['reported_blocked'],1)
        self.assertEqual(r['counts']['cross_topic'],1)
        self.assertEqual(summary(data,[],mode='body')['total'],0)
    def test_lead(self):
        rec=dict(id='X',study='A-R11-01',statement='同一见证不能从互不相干的边界得到',kind='lead',scope='x',outcome='待查')
        data=dict(failures=[rec])
        a=search(data,'R11',rec['statement'])
        self.assertEqual(a['results'][0]['kind'],'lead')
        self.assertEqual(search(data,'R11',rec['statement'],mode='across')['total'],0)
        self.assertFalse(search(data,'','unrelated text')['results'])
        with self.assertRaises(ValueError):search(data,'','')
