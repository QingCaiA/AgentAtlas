import json, unittest, tempfile, sqlite3, threading, hashlib, zlib
from pathlib import Path
from contextlib import closing
from urllib.request import build_opener,ProxyHandler,Request
from urllib.error import HTTPError
from agentatlas import adapter
from agentatlas.store import Store,dump,digest
from agentatlas.logic import canonical
from agentatlas.service import Service,view
from agentatlas.server import create

def obj(t,k,**v):return dict(kind=t,key=k,value=v)
def evidence(k,derived=None):
    return obj('evidence',k,origin='file-'+k,excerpt='line '+k,state='active',derived=derived or [])
def claim(k,*groups,**kw):
    return obj('claim',k,statement=kw.pop('statement','Claim '+k),support=list(groups),gives=kw.pop('gives',[k]),**kw)
def approve(k):
    return obj('review',k,decision='approve',basis='checked text within stated boundary')
def mask(k,value=True):
    return obj('mask',k,disabled=value)
def route(cap,**kw):
    return obj('route','R',goal='Goal',needs=[dict(cap=cap,**kw)])

class Core(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.st=Store(self.tmp.name,True); self.api=Service(self.st)
    def add(self,*args):
        return self.api.call('apply',changes=list(args),actor='self',reason='test',base=self.st.read()['rev'])
    def status(self,k='A',**kw):
        return self.api.call('claim',id=k,**kw)['claim']['check']['status']
    def state(self,**kw):
        return self.api.call('routes',**kw)[0]['state']
    def test_alternative_evidence(self):
        self.add(evidence('1'),evidence('2'),evidence('3'),claim('A',['e:1','e:2'],['e:3']),approve('A'),route('A'))
        self.add(mask('2'))
        self.assertEqual(self.state(),'ready')
        self.assertEqual(self.api.call('claim',id='A')['claim']['check']['roots'],['file-3'])
        self.add(mask('3'))
        self.assertEqual(self.state(),'blocked')
        self.add(mask('2',False))
        self.assertEqual(self.state(),'ready')
    def test_derived_loss(self):
        self.add(evidence('X'),evidence('Y',['X']),claim('A',['e:X'],['e:Y']),approve('A'),claim('B',['c:A']),approve('B'))
        self.assertEqual(self.api.call('claim',id='B')['claim']['check']['roots'],['file-X'])
        self.add(mask('X'))
        self.assertEqual(self.status('B'),'blocked')
        self.assertEqual(self.api.call('evidence',id='Y')['check']['status'],'stale')
    def test_shadow_approval(self):
        self.add(evidence('X'),claim('A',['e:X']),approve('A'))
        self.add(obj('evidence','X',origin='updated',state='active',excerpt='changed'))
        self.assertEqual(self.status(),'blocked')
        self.add(approve('A'))
        self.assertEqual(self.status(),'active')
        self.add(claim('A',['e:X'],scope={'bound':'all'}))
        self.assertEqual(self.status(),'stale')
    def test_conflict(self):
        self.add(evidence('X'),evidence('Y'),mask('Y'),claim('A',['e:X'],against=['e:Y']),approve('A'),route('A'))
        self.add(mask('Y',False))
        self.assertEqual(self.status(),'conflict')
        self.assertEqual(self.state(),'blocked')
        self.assertFalse(self.api.call('packet',id='R')['complete'])
    def test_need_scope(self):
        self.add(evidence('x'),claim('A',['e:x'],scope={'max':'2'}),approve('A'),route('A',scope={'max':'3'}))
        n=self.api.call('gaps',id='R')['needs'][0]
        self.assertEqual(n['different_scope'],['A'])
        self.assertFalse(n['matched'])
    def test_coverage_and_opinion(self):
        self.add(evidence('X'),claim('A',['e:X']),approve('A'),route('B',any=['A']),
                obj('opinion','1',author='model-X',target='R',note='PRIOR-SECRET'))
        a=self.api.call('packet',id='R')
        b=self.api.call('packet',id='R',advice=True)
        self.assertNotIn('PRIOR-SECRET',dump(a))
        self.assertIn('PRIOR-SECRET',dump(b))
        self.assertTrue(a['complete'])
        self.assertEqual(a['receipt'],digest(dump({k:v for k,v in a.items() if k!='receipt'})))
        self.assertFalse(self.api.call('coverage',id='R',delivered=[])['complete'])
        self.assertTrue(self.api.call('coverage',id='R',delivered=['A'])['complete'])
        small=self.api.call('packet',id='R',limit=1)
        self.assertFalse(small['complete'])
        self.assertEqual(small['omitted'],['e:X'])
    def test_bitemporal_cut(self):
        self.add(route('A'));t=self.st.read()['stamp']
        self.add(claim('A',['e:X']),evidence('X'),approve('A'))
        self.assertEqual(self.state(at=t),'blocked')
        self.assertEqual(self.state(rev=2),'ready')
        self.assertEqual(self.api.call('overview',at='2019-01-01T00:00:00Z')['counts']['claim'],0)
        self.assertEqual(self.api.call('change',before=1)['alerts'][0]['new'],'ready')
    def test_review_required(self):
        self.add(route('A'),evidence('1'),claim('A',['e:1']))
        self.assertEqual(self.state(),'blocked')
        self.assertEqual(self.add(approve('A'))['alerts'],[('R','blocked','ready')])
    def test_cycle(self):
        with self.assertRaises(ValueError):self.add(claim('A',['c:B']),claim('B',['c:A']))
        self.assertEqual(self.st.read()['rev'],0)
    def test_no_partial_commit(self):
        with self.assertRaises(ValueError):self.add(claim('A',['e:missing']),approve('A'))
        self.assertEqual(self.st.read()['rev'],0)
    def test_invalid_mutation(self):
        with self.assertRaises(ValueError):self.add(obj('claim','MA:R77',statement='overwrite'))
        with self.assertRaises(ValueError):self.add(dict(_import=True,kind='study',key='R'))
        with self.assertRaises(ValueError):self.add(obj('evidence','bad',origin='x',anchor='invalid',excerpt='x'))
    def test_cas(self):
        self.add(evidence('X'))
        with self.assertRaises(ValueError):
            self.api.call('apply',changes=[evidence('Y')],base=0,reason='other',actor='user')
    def test_audit(self):
        self.add(evidence('1'))
        with closing(self.st.connect()) as db:
            with self.assertRaises(sqlite3.IntegrityError):db.execute("update events set actor='oops'")
        self.assertEqual(self.st.verify()['integrity'],'ok')
    def test_compare(self):
        self.assertEqual(canonical('∀ x, x ≥ 1'),canonical('forall y, y >= 1'))
        self.assertNotEqual(canonical('∀ x, x ≥ 1'),canonical('∀ x, x > 1'))
        self.assertEqual(canonical('X ∧ Y ⇒ Z'),canonical('Y & X -> Z'))
        self.add(claim('A',statement='∀ x, x ≥ 1'))
        self.assertTrue(self.api.call('match',q='forall y, y >= 1')[0]['normalized_equal'])
        self.assertEqual(self.status(),'pending')
    def test_mapping_revision(self):
        self.add(claim('A'),claim('B'),obj('mapping','M',left='A',right='B',relation='related',basis='manual'))
        self.add(claim('B',statement='different'))
        self.assertFalse(self.api.call('claim',id='A')['mappings'][0]['current'])
    def test_integer_inequality(self):
        scope={'domain':'integer'}
        self.add(claim('strict',statement='P > b',scope=scope),claim('broad',statement='P >= b',scope=scope))
        found=self.api.call('match',q='2*P - 2*b >= 1',scope=scope)
        self.assertEqual(found[0]['match'],'integer_equivalent')
        self.assertEqual(found[0]['id'],'strict')
        self.assertEqual([x['id'] for x in found if x['normalized_equal']],['strict'])
        self.assertFalse(any(x['match']=='integer_equivalent' for x in self.api.call('match',q='P >= b+1')))
    def test_integer_scope(self):
        from agentatlas.linear import integer_key
        s={'域':'整数'}
        self.assertEqual(integer_key('2*n >= 10*m+4',s),integer_key('5*m+1 < n',s))
        self.assertNotEqual(integer_key('2*n > 10*m+4',s),integer_key('5*m+1 < n',s))
        for bad in ['a*b>=3','print(1)>0','n<=x<=y','a>2.5','y**2>9']:
            self.assertIsNone(integer_key(bad,s))
    def test_partial_visibility(self):
        x=view(dict(summary='a'*400,limits='x',verification='v'*420))
        self.assertEqual(x['omitted'],['summary','verification'])
    def test_server(self):
        server,link=create(self.st,readonly=True)
        thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
        try:
            base,token=link.split('#')
            http=build_opener(ProxyHandler({}))
            def post(op,secret):
                with http.open(Request(base+'api',data=dump(dict(op=op)).encode(),headers={'X-Atlas':secret}),timeout=4) as r:
                    return json.load(r)
            self.assertEqual(post('overview',token)['rev'],0)
            for name,key in [('overview','bad'),('apply',token),('sync_apply',token)]:
                with self.assertRaises(HTTPError) as error:post(name,key)
                self.assertEqual(error.exception.code,403)
        finally:server.shutdown();server.server_close();thread.join()
    def test_source_dedup_and_time(self):
        p=Path(self.tmp.name)/'fixture.db'
        with closing(sqlite3.connect(p)) as c:
            c.executescript('''create table studies(id,doc);create table blobs(digest,encoded);
            create table files(study,path,digest);create table edges(src,dst,kind,doc);
            create table decls(id);create table cases(id,study,doc);create table ideas(id,study,doc);''')
            def addfile(value):
                h=digest(value)
                c.execute('insert into blobs values(?,?)',(h,zlib.compress(value.encode())))
                c.execute('delete from files')
                c.execute("insert into files values('R','paper.md',?)",(h,))
                c.commit()
            c.execute("insert into studies values('R',?)",(dump(dict(title='demo',summary='abc',verification='unverified',sources=['paper.md'],status='draft',limits='small')),))
            addfile('first line');old=adapter.hashfile(p)
            self.assertEqual(adapter.import_db(self.st,p)['rev'],1)
            self.assertEqual(adapter.import_db(self.st,p)['changes'],0)
            self.assertEqual(adapter.hashfile(p),old)
            self.add(obj('cite','X',study='R',line=1),claim('A',['e:X']),approve('A'))
            addfile('new line');adapter.import_db(self.st,p)
            self.assertEqual(self.status(),'blocked')
            self.assertEqual(self.api.call('source',id='R',rev=1)['lines'],['first line'])
            self.assertEqual(self.api.call('source',id='R')['lines'],['new line'])
            self.assertEqual(self.st.verify()['snapshots'],2)
