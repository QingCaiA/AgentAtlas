"""Minimal MathAtlas-style fixtures. No live projects, database or compiler required."""
import json
import sqlite3
import unittest
import zlib
from types import SimpleNamespace
from agentatlas.store import digest, dump
from agentatlas.review_pack import inspect


class TraceTests(unittest.TestCase):
    def setUp(self):
        self.db=sqlite3.connect(':memory:')
        self.addCleanup(self.db.close)
        self.db.executescript('''
        create table studies(id primary key,doc);
        create table files(study,path,category,digest);
        create table blobs(digest,encoded);
        create table decls(study,path,kind,line,name,qualified,code_hash,signature,important);
        create table imports(study,path,module);''')
        self.board=SimpleNamespace(studies={'T':dict(title='测试',summary='组合表述',limits='小范围',
            verification='检查记录',status='待核')},history={'T':dict(predecessors=[])})
        self.paper='fixture/report.md'
        self.target='fixture/Lean/Six.lean'

    def add(self,path,data):
        h=digest(data)
        self.db.execute('insert into files values(?,?,?,?)',('T',path,'lean' if path.endswith('.lean') else 'document',h))
        self.db.execute('insert into blobs values(?,?)',(h,zlib.compress(data.encode())))
        if path==self.paper:self.board.studies['T']['doc']=h
        return h

    def decl(self,name,line):
        self.db.execute('insert into decls values(?,?,?,?,?,?,?,?,?)',
            ('T',self.target,'theorem',line,name.split('.')[-1],name,digest(name),'True',0))

    def card(self,**fields):
        self.db.execute("insert or replace into studies values('T',?)",(json.dumps(fields),))
        return inspect(self.db,self.board,'T')

    def test_direct_links_not_capped(self):
        names=['p'+str(n) for n in range(39)]
        self.add(self.paper,'\n'.join('['+n+'](Lean/Six.lean)' for n in names))
        self.add(self.target,'\n'.join(names))
        for i,n in enumerate(names,1):self.decl('Case.'+n,i)
        c=self.card()
        self.assertEqual(len(c['declarations']),39)
        self.assertEqual(c['trace'][38]['evidence'][1]['line'],39)
        self.assertEqual(c['trace'][38]['evidence'][1]['declaration'],'Case.p38')
        self.assertTrue(all(t['origin']=='candidate' for t in c['trace']))
        self.assertFalse(c['registered_claims'])
        self.assertEqual(dump(c),dump(self.card()))

    def test_ambiguous_and_external(self):
        self.add(self.paper,'[same](Lean/Six.lean) [abc](../lost.lean) [url](https://example.org/X.lean)')
        self.add(self.target,'L1\nL2')
        self.decl('One.same',1)
        self.decl('Two.same',2)
        c=self.card()
        self.assertEqual([x['status'] for x in c['trace'][0]['evidence']],['included','ambiguous','unresolved'])
        self.assertFalse(c['trace'][0]['evidence'][1]['declaration'])
        self.assertNotIn('fixture/',dump(c))

    def test_registered_pin_and_changed_input(self):
        self.add(self.paper,'有界情形')
        h=self.add(self.target,'test')
        self.decl('One.test',1)
        entry=dict(kind='lean',source=self.target,line=1,sha=h,declaration='One.test',code_hash=digest('One.test'))
        claim=dict(id='Q',name='局部',statement='小范围成立',scope='有界',evidence=[entry],remaining='尚缺一般情况')
        c=self.card(main_claims=[claim])
        self.assertEqual(c['trace'][0]['origin'],'registered')
        self.assertEqual(c['trace'][0]['evidence'][0]['status'],'included')
        for field in ['sha','code_hash','declaration','anchor_state']:
            changed=dict(claim,evidence=[dict(entry,**{field:'changed'})])
            v=self.card(main_claims=[changed])
            self.assertEqual(v['trace'][0]['evidence'][0]['status'],'mismatch')
            self.assertEqual(v['completeness']['unresolved'],1)

    def test_script_and_dependency(self):
        self.add(self.paper,'[test](Lean/Six.lean)\n[有限数据](rows.csv)\n'+'\n'.join('python -B run%d.py'%i for i in range(8)))
        self.add(self.target,'import Dep\ntheorem test')
        dep=self.add('fixture/Lean/Dep.lean','theorem dep')
        self.add('fixture/rows.csv','a,b')
        self.add('fixture/run0.py','raise RuntimeError()')
        self.decl('One.test',2)
        self.db.execute('insert into imports values(?,?,?)',('T',self.target,'Dep'))
        c=self.card()
        self.assertEqual(c['completeness']['commands'],8)
        self.assertTrue(any(r['sha']==dep and r['member'] for r in c['inventory']))
        self.assertTrue(any(r['member'].endswith('.csv') for r in c['inventory']))
        self.assertEqual(c['completeness']['unresolved'],7)
        self.assertFalse(any(r['member'] for r in c['inventory'] if r['kind']=='script'))
