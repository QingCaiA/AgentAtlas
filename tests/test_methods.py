"""Private archive regressions and independent synthetic, one-way sync tests."""
from contextlib import closing,redirect_stderr
import io
import json
from pathlib import Path
import sqlite3
import tempfile
import unittest
import zlib

from agentatlas import adapter,method_view as mv
from agentatlas.methods import before_campaign
from agentatlas.service import Service
from agentatlas.store import Store,HOME,digest,dump
from agentatlas.sync import sync


class Simulation(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        self.db = root/'research.db'
        self.store = Store(root/'local',create=True)
        self.api = Service(self.store)
        with closing(sqlite3.connect(self.db)) as db:
            db.executescript("""
              create table studies(id primary key,doc); create table blobs(digest primary key,encoded);
              create table files(study,path,category,digest,primary key(study,path));
              create table decls(id,study,path,line,kind,name,signature,code_hash,qualified,important);
              create table cases(id,study,doc); create table ideas(id,study,doc);
              create table edges(src,dst,kind,doc);
            """)
        self.body = '仅供模拟。'
        self.key = 'M-A-SOURCE-TEST'
        self.core = dict(source='A-SOURCE',id=self.key,title='模拟接口',version='v1',theorem='mock',
                         inputs='输入',quantifiers='每次',requires=['必要条件'],output='输出',limits='未核',
                         evidence=[dict(sha=digest(self.body),line=1)])
        self.target = '模拟证明在这里。'
        self.use = dict(target='A-TARGET',kind='proof',why='未经核验的自述',missing=[],
                        evidence=[dict(sha=digest(self.target),line=1,match='证明')])
        self.write('A-SOURCE',self.body,methods=[self.core])
        self.receive()

    def write(self,sid,body,**more):
        record = dict(id=sid,sources=['example.md'],status='模拟候选',verification='未核验',limits='模拟',
                      summary='模拟',title='模拟')
        record.update(more)
        with closing(sqlite3.connect(self.db)) as db:
            db.execute('insert or replace into studies values (?,?)',(sid,dump(record)))
            db.execute('insert or replace into files values (?,?,?,?)',(sid,'example.md','document',digest(body)))
            db.execute('insert or ignore into blobs values (?,?)',(digest(body),zlib.compress(body.encode())))
            db.commit()
        return record

    def receive(self,accept=False):
        before = adapter.hashfile(self.db)
        plan = sync(self.store,self.db)
        if plan['review_required']:
            self.assertTrue(accept)
        result = sync(self.store,self.db,apply=True,rev=plan['rev'],sha=plan['incoming'],accept=accept)
        self.assertEqual(before,adapter.hashfile(self.db))
        return result['rev']

    def test_candidates_do_not_become_proofs(self):
        self.write('A-TARGET',self.target,method_uses=[dict(self.use,method=self.key,version='v1')])
        self.assertEqual(self.receive(),2)
        before = adapter.hashfile(self.store.path)
        out = self.api.call('methods',id='A-TARGET')
        self.assertEqual(out['counts'],{'reported':1})
        self.assertEqual(out['results'][0]['checked_targets'],[])
        self.assertEqual(out['results'][0]['origin'],'reported')
        self.assertEqual(out['results'][0]['reported_status'],'模拟候选')
        self.assertNotIn('A-TARGET',dump(self.api.call('methods',rev=1)))
        self.assertEqual(before,adapter.hashfile(self.store.path))
        self.assertEqual(self.receive(),2)
        self.assertEqual(self.store.verify()['integrity'],'ok')

    def test_steps_require_review_and_both_endpoints(self):
        from agentatlas.proof_text import scan
        raw = {'A-SOURCE':'theorem relay : True := trivial',
               'A-TARGET':'theorem useIt : True := by\n  exact relay'}
        ref = dict(sha=digest(raw['A-SOURCE']),line=1,lean='relay')
        step = dict(tool='relay',caller='useIt',at=0,inputs='代入',result='输出',role='下一步')
        target = dict(sha=digest(raw['A-TARGET']),line=2,match='exact relay')
        use = dict(self.use,evidence=[target],steps=[step])
        core = dict(self.core,evidence=[ref])
        docs = {}
        for sid,body in raw.items():
            more = (dict(methods=[core]) if sid=='A-SOURCE'
                    else dict(method_uses=[dict(use,method=self.key,version='v1')]))
            docs[sid]=self.write(sid,body,**more)
            with closing(sqlite3.connect(self.db)) as db:
                db.execute('insert into files values (?,?,?,?)',(sid,'Main.lean','lean',digest(body)))
                for line,k,n,q,sig,h,_,_ in scan(body):
                    db.execute('insert into decls values (NULL,?,?,?,?,?,?,?,?,?)',
                               (sid,'Main.lean',line,k,n,sig,h,q,0))
                db.commit()
        self.receive(True)
        self.assertEqual(self.api.call('methods',mode='reported')['total'],1)
        self.assertEqual(self.api.call('methods',mode='steps')['total'],0)
        pins = {sid:mv.digest(doc) for sid,doc in docs.items()}
        path = self.store.home/mv.CATALOG
        def get(use,pins=pins):
            payload = dict(pins=pins,methods=[],reviewed_uses=[dict(method=self.key,version='v1',use=use)])
            path.write_text(dump(dict(format=1,digest=mv.digest(payload),payload=payload)),encoding='utf8')
            return Service(self.store)
        for broken in [dict(use,steps=[dict(step,caller='wrong')]),dict(use,steps=[dict(step,tool='wrong')]),
                       dict(use,kind='internal'),dict(use,evidence=[dict(target,line=1)])]:
            result=get(broken).call('methods',mode='steps')
            self.assertTrue(result['warnings'])
            self.assertFalse(result['results'])
        self.assertFalse(get(use,{**pins,'A-SOURCE':'f'*64}).call('methods',mode='steps')['total'])
        api=get(use)
        result=api.call('methods',mode='steps',id=self.key,target='A-TARGET',q='下一步')
        self.assertFalse(result['warnings'])
        self.assertEqual(result['counts'],{'proof':1})
        self.assertEqual(result['results'][0]['site']['caller_line'],1)
        self.assertEqual(api.call('methods')['counts'],{'proof':1})
        self.assertEqual(api.call('methods',mode='steps',target='A-SOURCE')['total'],0)
        self.assertFalse(api.call('methods',mode='steps',offset=1)['results'])
        self.assertEqual(api.call('tools',mode='steps')['total'],2)
        self.assertEqual(api.call('tools',mode='lean',q='useIt')['results'][0]['steps'][0]['relation'],'caller')
        api.call('apply',actor='test',reason='模拟停用',base=2,
                 changes=[dict(kind='mask',key='MA:A-TARGET',value=dict(disabled=True))])
        self.assertFalse(api.call('methods',mode='steps')['total'])
        self.assertFalse(api.call('tools',mode='steps')['total'])
        self.assertEqual(api.call('methods',mode='steps',rev=2)['total'],1)

    def test_version_conflict_and_revocation(self):
        self.write('A-TARGET',self.target,method_uses=[dict(self.use,method=self.key,version='wrong')])
        self.receive()
        self.assertIn('版本',self.api.call('methods',id='A-TARGET')['warnings'][0]['reason'])
        self.write('A-SOURCE','不同原件',methods=[self.core])
        self.assertTrue(sync(self.store,self.db)['review_required'])
        with self.assertRaises(ValueError):
            sync(self.store,self.db,apply=True)
        self.receive(True)
        self.assertFalse(self.api.call('methods')['results'])
        self.assertEqual(self.api.call('methods',rev=1)['total'],1)

    def test_reverse_evolution_without_proof_promotion(self):
        self.write('A-TARGET',self.target)
        self.write('A-QUEUE',self.target)
        with closing(sqlite3.connect(self.db)) as db:
            for target,kind in [('A-TARGET','定理演化'),('A-QUEUE','调度')]:
                db.execute('insert into edges values (?,?,?,?)',('A-SOURCE',target,kind,
                           dump(dict(source='example.md',line=1,relation='模拟承接'))))
            db.commit()
        self.receive()
        result=self.api.call('methods',id='A-TARGET')
        self.assertEqual(result['results'][0]['via_evolution'][0]['source'],'A-SOURCE')
        self.assertFalse(result['counts'])
        self.assertFalse(self.api.call('methods',id='A-QUEUE')['total'])
        self.assertFalse(self.api.call('methods',id='A-TARGET',mode='proof')['total'])

    def test_lookalike_untrusted_and_holdout_isolation(self):
        trap = 'MOCK_PRIVATE_CANARY'
        (self.store.home/'trials').mkdir()
        (self.store.home/'trials'/'state.json').write_text(trap,encoding='utf8')
        self.write('A-BAD','not indexed',methods=[dict(self.core,answers=trap)])
        self.receive()
        result = self.api.call('methods')
        self.assertNotIn(trap,dump(result))
        holdout=result['results'][0]['holdout']
        self.assertEqual(holdout['status'],'untested')
        self.assertEqual(set(holdout),{'status','boundary'})
        self.assertIn('不算独立留出',holdout['boundary'])
        self.assertFalse(result['results'][0]['checked_targets'])
        for kw in (dict(offset=-1),dict(limit=201),dict(trial=trap),dict(advice=True),dict(target='UNKNOWN'),
                   dict(mode='scores'),dict(mode='leads',target='A-SOURCE')):
            with self.assertRaises(ValueError):
                self.api.call('methods',**kw)

    def test_pinned_catalog_and_mask(self):
        source = self.write('A-SOURCE',self.body)
        target = self.write('A-TARGET',self.target)
        self.receive(True)
        pins = {'A-SOURCE':mv.digest(source),'A-TARGET':mv.digest(target)}
        payload = dict(pins=pins,methods=[dict(self.core,uses=[self.use])])
        path = self.store.home/mv.CATALOG
        path.write_text(dump(dict(format=1,digest=mv.digest(payload),payload=payload)),encoding='utf8')
        self.assertEqual(self.api.call('methods',mode='proof')['total'],1)
        self.api.call('apply',actor='unit',reason='test',base=2,
                      changes=[dict(kind='mask',key='MA:A-TARGET',value=dict(disabled=True))])
        self.assertNotIn('未经核验的自述',dump(self.api.call('methods')))
        self.assertEqual(self.api.call('methods',mode='proof')['total'],0)
        self.assertEqual(self.api.call('methods',mode='proof',rev=2)['total'],1)
        self.write('A-SOURCE',self.body,summary='范围发生变化')
        self.receive(True)
        out = self.api.call('methods',id='A-SOURCE')
        self.assertEqual(out['total'],0)
        self.assertTrue(out['preflight']['conflicts'])
        self.assertNotIn('未经核验的自述',dump(out))
        payload['methods'][0]['title']='corrupt'
        path.write_text(dump(dict(format=1,payload=payload,digest='a'*64)),encoding='utf8')
        with self.assertRaisesRegex(ValueError,'校验失败'):
            Service(self.store).call('methods')

    def test_empty_workspace(self):
        with tempfile.TemporaryDirectory() as folder:
            api = Service(Store(folder,create=True))
            self.assertFalse(api.call('methods')['results'])
