"""No external data or Lean runtime needed for these cases."""
import json
from contextlib import closing
from pathlib import Path
import sqlite3
import tempfile
import unittest
import zlib
from agentatlas import adapter,signatures
from agentatlas.discovery import Discovery
from agentatlas.extract import extract,parse
from agentatlas.service import Service
from agentatlas.store import Store,digest,dump
from agentatlas.sync import preview,sync


class ClauseTests(unittest.TestCase):
    def test_labelled_statement(self):
        t='**定理。** 设 $X$ 是有穷集。允许空集。在 $X$ 上，有映射满足\n\n1. 左可逆。\n2. 右可逆。\n\n证明另见附录。'
        a=list(extract(t))[0]
        self.assertEqual(a['relation'],'statement')
        self.assertEqual(a['premises'],['设 $X$ 是有穷集。','允许空集。'])
        self.assertEqual(a['guard'],'在 $X$ 上')
        self.assertEqual((a['line'],a['end_line']),(1,4))
        self.assertTrue(a['conclusion'].endswith('2. 右可逆。'))
        self.assertNotIn('另见',a['quote'])
    def test_restricted_optimum(self):
        t='还有一条最优性结论。设 A 为常量。即使只要求 $X$ 有限，在指定子集中也至少有 3 项。仅在该子集计数。'
        a=list(extract(t))[0]
        self.assertEqual(a['guard'],'即使只要求 $X$ 有限')
        self.assertIn('仅在该子集计数',a['conclusion'])
    def test_no_speculative_block(self):
        self.assertFalse(list(extract('**定理。** 猜想所有 $n$ 满足条件。')))
    def test_equivalence_and_tag(self):
        self.assertEqual(parse('目标成立，恰好等价于条件完备。')['conclusion'],'目标成立')
        result=list(extract('若 P 成立，则\n$$\n a=5. \\tag{2}\n$$\n确实，后句解释。'))
        self.assertEqual(result[0]['end_line'],4)
        self.assertNotIn('确实',result[0]['conclusion'])
    def test_condition(self):
        a=parse('对每个正整数 n，若 $m > 2$ 且 n 不为零，则 $F(m,n)=0$。')
        self.assertEqual((a['guard'],a['premises'],a['conclusion']),
                         ('对每个正整数 n',['$m > 2$','n 不为零'],'$F(m,n)=0$'))
        self.assertEqual(a['quantifier_cues'],['每个'])
    def test_direction(self):
        for t in ('存在解，当且仅当条件成立。','存在解的充要条件为条件成立。'):
            a=parse(t)
            self.assertEqual((a['relation'],a['conclusion'],a['premises']),('iff','存在解',['条件成立']))
        self.assertEqual(parse('A if and only if B and C.')['premises'],['B','C'])
        self.assertEqual(parse('If P(x) and Q(x), then R(x).')['premises'],['P(x)','Q(x)'])
        self.assertEqual(parse('P(x) ⇒ R(x).')['conclusion'],'R(x)')
    def test_no_converse_or_suggestion(self):
        for t in ('只有甲才有乙。','A only if B.','猜想若甲，则乙。','若甲，则乙吗？',
                  '不能推出 X。','A does not imply B.','若甲则乙，否则丙。','若甲则若乙则丙。',
                  '这等价于 p。','若干个物件，则有结论。','只要求子图，成立。','若 $k>0$，则至少'):
            self.assertFalse(list(extract(t)),t)
    def test_no_and_split(self):
        for phrase in ('甲或乙且丙','存在 x 且 Q(x)','(P 且 Q) 或 R','每个 x 有解且唯一'):
            a=parse('若'+phrase+'，则结论成立。')
            self.assertEqual(a['premises'],[phrase])
    def test_multiline(self):
        t='# 推论\n\n设图简单。\n\n引言。若有甲，则有\n$$\n x=4.\n$$\n特别地，甲是乙。'
        a=list(extract(t))[0]
        self.assertEqual((a['line'],a['end_line'],a['column']),(5,8,4))
        self.assertEqual(a['conclusion'],'有\n$$\n x=4.\n$$')
        self.assertEqual(a['previous'],'引言。')
        self.assertEqual(a['context'][0]['line'],3)
        self.assertNotIn('特别地',a['quote'])
    def test_blocked_context(self):
        t='~~~\n若 A，则 B。\n~~~\n## 未解决\n若甲则乙。\n## 结果\n若甲且乙，则丙。'
        self.assertEqual([x['premises'] for x in extract(t)],[['甲','乙']])
    def test_unclosed_formula(self):
        self.assertIn('公式未闭合',list(extract('若 x 为正数，则有 $z>2。'))[0]['flags'])
    def test_subscript(self):
        self.assertNotEqual(parse('若 n₁ 大于零，则 P。')['premises'],
                            parse('若 n1 大于零，则 P。')['premises'])
    def test_negative_scope(self):
        a=parse('若不满足 P 且 Q，则不满足 R。')
        self.assertEqual(a['conclusion'],'不满足 R')
        self.assertEqual(a['premises'][0],'不满足 P')


class FakeIndex:
    s={'study':{},'rev':0}


def graph(documents):
    rows=[x for k,t in documents.items() for x in extract(t,k,file='main.md')]
    return Discovery(None,FakeIndex(),raw=([],{},{},rows))


class ConnectionTests(unittest.TestCase):
    def test_labelled_block_is_not_a_rule(self):
        d=graph({'A':'**定理。** 设 $A$ 存在。目标成立。','B':'若目标成立，则任务完成。'})
        self.assertFalse(d.query(mode='bridge')['results'])
    def test_join_and_residual(self):
        d=graph({'A':'若方阵可逆，则满秩矩阵。','B':'若元素为整数，则离散矩阵。',
                 'C':'若满秩矩阵且离散矩阵且迹为一，则目标成立。'})
        x=d.query(mode='join')['results'][0]
        self.assertEqual(x['steps'][-1]['remaining'],['迹为一'])
        self.assertEqual(x['steps'][0]['remaining'],['方阵可逆'])
        self.assertFalse(x['proof'])
    def test_chain(self):
        d=graph({'A':'若前提甲，则前提乙。','B':'若前提乙，则前提丙。','C':'若前提丙，则命题丁。'})
        r=d.query(mode='chain')
        self.assertEqual(r['total'],1)
        self.assertEqual([v['condition'] for v in r['results'][0]['links']],['前提乙','前提丙'])
    def test_cycle(self):
        d=graph({'A':'若前提甲，则前提乙。','B':'若前提乙，则前提甲。'})
        self.assertEqual(d.query(mode='bridge')['total'],0)
    def test_alternative(self):
        d=graph({'A':'若条件甲且条件乙，则目标成立。','B':'若条件甲且条件丙，则目标成立。'})
        r=d.query(mode='alternative')['results'][0]
        self.assertEqual(r['common'],{'both':['条件甲'],'left':['条件乙'],'right':['条件丙']})
    def test_deduplication(self):
        d=graph({'A':'若前提甲，则前提乙。','B':'若前提甲，则前提乙。'})
        self.assertEqual(d.query()['total'],0)
    def test_shape(self):
        a=signatures.signature('theorem ok {x : Nat} (h : Good x) : Nice x')
        b=signatures.signature('lemma copy {y : Nat} (k : Good y) : Nice y')
        c=signatures.signature('lemma copy {y : Int} (k : Good y) : Nice y')
        self.assertEqual(signatures.shape(*a),signatures.shape(*b))
        self.assertNotEqual(signatures.shape(*a),signatures.shape(*c))
        self.assertIsNone(signatures.signature('theorem bad {x : Nat} (x : P) : (Nice x'))
        self.assertFalse(signatures.shape(*signatures.signature('lemma x (n : Nat) : ∀ n, Good n')))
    def test_conjunction(self):
        self.assertEqual(signatures.conjuncts('Nice g ∧ Safe g'),['Nice g','Safe g'])
        for t in ('∃ g, Nice g ∧ Safe g','Good g → Nice g ∧ Safe g','Nice g ∧ Safe g ∨ Special g'):
            self.assertEqual(signatures.conjuncts(t),[t])
        self.assertFalse(signatures.atom('¬ Nice g'))
    def test_wrong_definition(self):
        def entry(i,output,need):
            return dict(studies=[i],origins={i:(i+'.foo',1,'sha','file')},name=i,source='lean',
                        id=i,hash=i,shape=None,signature=i+' sig',outputs=[output],conclusion=output,
                        premises=[need],binds=[],important=0)
        a=entry('A','Nice g','Simple g')
        b=entry('B','Bound g','Nice g')
        def build(qual,h):
            defs={'A':{'Nice':{('P.Nice','one')}},'B':{'Nice':{(qual,h)}}}
            return Discovery(None,FakeIndex(),raw=([a,b],defs,{},[])).query(mode='bridge')['total']
        self.assertEqual(build('Q.Nice','one'),0)
        self.assertEqual(build('P.Nice','two'),0)
        self.assertEqual(build('P.Nice','one'),1)


class SyncTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root=Path(tmp.name)
        self.file=root/'source.db'
        self.st=Store(root/'app',create=True)
        self.api=Service(self.st)
        with closing(sqlite3.connect(self.file)) as db:
            db.executescript("""create table studies(id primary key,doc);create table blobs(digest primary key,encoded);
            create table files(study,path,category,digest,primary key(study,path));create table edges(src,dst,kind,doc);
            create table decls(id,study,path,line,kind,signature,code_hash,important,name,qualified);
            create table cases(id,study,doc);create table ideas(id,study,doc);""")
        self.add('A','若前提甲，则中间值。')
        self.import_now()
    def add(self,k,body,limits='fixture'):
        h=digest(body)
        with closing(sqlite3.connect(self.file)) as db:
            db.execute('insert or replace into studies values(?,?)',(k,dump(dict(title=k,sources=['test.md'],
                       status='fixture',summary=k,verification='not checked',limits=limits))))
            db.execute('insert or replace into files values(?,?,?,?)',(k,'test.md','report',h))
            db.execute('insert or ignore into blobs values(?,?)',(h,zlib.compress(body.encode())))
            db.commit()
    def import_now(self,**kw):
        before=adapter.hashfile(self.file)
        result=sync(self.st,self.file,apply=True,**kw)
        self.assertEqual(before,adapter.hashfile(self.file))
        return result
    def edit(self,*ops):
        self.api.call('apply',base=self.st.read()['rev'],actor='tester',reason='test',changes=list(ops))
    def test_idempotent(self):
        self.assertTrue(preview(self.st,self.file)['identical'])
        self.assertEqual(self.import_now()['changes'],0)
        with self.assertRaises(ValueError):self.import_now(expected_id='not-yet')
        self.assertEqual(self.st.verify()['rev'],1)
    def test_preview(self):
        self.add('B','若中间值，则目标成立。')
        p=preview(self.st,self.file)
        self.assertEqual(p['added'],['B'])
        self.assertEqual(self.st.verify()['snapshots'],1)
        self.assertEqual(len(list((self.st.home/'snapshots').iterdir())),1)
        self.import_now(expected_id='B',sha=p['incoming'],rev=p['rev'])
        self.assertEqual(self.api.call('discover',mode='bridge')['total'],1)
        self.assertEqual(self.api.call('discover',mode='bridge',rev=1)['total'],0)
    def test_intake(self):
        self.add('B','若中间值，则目标成立。若目标成立，则任务完成。')
        self.import_now()
        result=self.api.call('intake',id='B',limit=1)
        self.assertFalse(result['registered_parents'])
        self.assertEqual(result['connection_count'],1)
        self.assertEqual(result['omitted_extractions'],1)
        self.assertEqual(result['extractions'][0]['line'],1)
        self.assertNotIn('opinions',result)
        stamp=result.pop('receipt')
        self.assertEqual(stamp,digest(dump(result)))
        self.edit(dict(kind='mask',key='MA:B',value={'disabled':True}))
        with self.assertRaises(ValueError):self.api.call('intake',id='B')
    def test_trial(self):
        r=self.api.call('discover',trial='若中间值，则目标成立。')
        self.assertEqual(r['trial_count'],1)
        self.assertEqual(r['results'][0]['kind'],'bridge')
        self.assertEqual(self.st.read()['rev'],1)
        self.assertNotIn('draft',self.api.call('extract',q='若外部条件，则测试成立。')['results'][0])
    def test_provenance(self):
        o=self.api.call('extract',id='A')['results'][0]
        self.edit(*o['draft'])
        r=self.api.call('claim',id=o['id'])
        self.assertEqual(r['claim']['check']['status'],'pending')
        self.assertEqual(self.st.read()['evidence']['E-'+o['id']]['excerpt'],o['quote'])
        self.assertTrue(self.api.call('extract',id='A')['results'][0]['registered'])
    def test_metadata_change(self):
        o=self.api.call('extract',id='A')['results'][0]
        self.edit(*o['draft'])
        self.edit(dict(kind='review',key=o['id'],value=dict(decision='approve',basis='read source')))
        self.add('A','若前提甲，则中间值。',limits='now restricted')
        self.assertTrue(preview(self.st,self.file)['review_required'])
        with self.assertRaises(ValueError):self.import_now()
        self.import_now(accept=True)
        self.assertEqual(self.api.call('claim',id=o['id'])['claim']['check']['status'],'blocked')
        self.assertEqual(self.api.call('claim',id=o['id'],rev=3)['claim']['check']['status'],'active')
    def test_edited_file(self):
        self.add('A','若前提乙，则中间值。')
        p=preview(self.st,self.file)
        self.assertTrue(p['review_required'])
        self.assertEqual(p['lost'],{'files':1})
        with self.assertRaises(ValueError):self.import_now()
        self.assertEqual(self.st.read()['rev'],1)
    def test_mask_and_history(self):
        self.add('B','若中间值，则目标成立。')
        self.import_now()
        self.edit(dict(kind='mask',key='MA:A',value={'disabled':True}))
        with self.assertRaises(ValueError):self.api.call('extract',id='A')
        self.assertEqual(self.api.call('discover',mode='bridge')['total'],0)
        self.assertEqual(self.api.call('discover',mode='bridge',rev=2)['total'],1)
    def test_stale_preview(self):
        p=preview(self.st,self.file)
        self.add('B','若中间值，则目标成立。')
        with self.assertRaises(ValueError):self.import_now(sha=p['incoming'])
        with self.assertRaises(ValueError):self.import_now(rev=0)
        self.assertEqual(self.st.verify()['rev'],1)
    def test_no_journal(self):
        Path(str(self.file)+'-wal').touch()
        with self.assertRaises(ValueError):self.import_now()
    def test_paging(self):
        self.add('B','若中间值，则目标成立。若另一个条件，则另一个结果。')
        self.import_now()
        rows=self.api.call('extract',id='B',limit=1,offset=1)
        self.assertEqual(rows['total'],2)
        self.assertEqual(rows['results'][0]['conclusion'],'另一个结果')
