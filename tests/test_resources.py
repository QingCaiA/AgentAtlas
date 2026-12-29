"""Local synthetic fixtures, never modify the live Atlas databases."""
import unittest,sqlite3,json,zlib,tempfile
from zipfile import ZipFile
from contextlib import closing
from pathlib import Path
from agentatlas import resources,harvest,adapter
from agentatlas.service import Service
from agentatlas.store import Store,digest,dump
from agentatlas.resource_score import evaluate

class Tests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.file=self.root/'origin.db'
        self.st=Store(self.root/'app',create=True)
        self.api=Service(self.st)
        with closing(sqlite3.connect(self.file)) as db:
            db.executescript("""create table studies(id primary key,doc);create table blobs(digest primary key,encoded);
            create table files(study,path,category,digest,primary key(study,path));create table edges(src,dst,kind,doc);
            create table decls(id,study,path,line,kind,signature,code_hash,important,name,qualified);
            create table cases(id,study,doc);create table ideas(id,study,doc);""")
        self.add('R01','原来的分支尚未覆盖足够大的参数。')
        adapter.import_db(self.st,self.file)
    def add(self,k,limits,claim=False):
        h=digest(limits)
        with closing(sqlite3.connect(self.file)) as db:
            db.execute('insert or replace into studies values(?,?)',(k,dump(dict(title=k,sources=['test.md'],
                status='fixture',summary=limits+'另有一个局部上界。',verification='仅合成示例，未执行数学验证。',limits=limits))))
            db.execute('insert or replace into files values(?,?,?,?)',(k,'test.md','document',h))
            db.execute('insert or ignore into blobs values(?,?)',(h,zlib.compress(limits.encode())))
            if claim:
                db.execute('insert into edges values(?,?,?,?)',('R01',k,'研究承接',dump(dict(relation='范围改变',source='test.md',line=1))))
                db.execute('insert into cases values(?,?,?)',('EX1',k,dump(dict(source='test.md',line=1,witness='测试实例甲',title='测试见证',
                        statement='测试断言',scope='限定样本乙',verification='fixture'))))
            db.commit()
    def test_clean_and_misread(self):
        for line in ['限时 70 分钟，证明该命题或给出对原命题有效的严格反例。','失败原因 | 删除量上界','允许结果为未证或被反例否定。','若反例为 70 的倍数，它必为 2450 的倍数。']:
            self.assertFalse(list(resources.signals(line)))
        self.assertEqual(list(resources.signals('未构造出任何反例，也未发现证明缺口。\n已有方法未能给出新的反例。')),[])
        self.assertEqual(list(resources.signals('原证明缺少共同见证，密钥: something\n~~~\n原证明缺少共同见证，无法通过。\n~~~')),[])
        self.assertEqual(list(resources.signals('试验表明这个构造失败，不能直接推广。'))[0][1],'方法受阻')
    def test_add_repeat_mask_and_history(self):
        self.add('A-R01-1','原证明缺少共同见证，两个条件不相容。',True)
        v=harvest.run(self.st,'A-R01-1',self.file)
        self.assertEqual(v['state'],'ready')
        self.assertEqual(v['counts']['failures_by_kind'],dict(lead=1,case=1))
        self.assertEqual(v['counts']['tasks_by_kind']['handoff'],1)
        self.assertEqual(self.api.call('resources',mode='failures',rev=1)['total'],0)
        self.assertEqual(self.api.call('resources',mode='history',rev=1)['results'][0]['successors'],[])
        repeat=harvest.run(self.st,'A-R01-1',self.file)
        self.assertEqual(repeat['sha256'],v['sha256'])
        self.assertFalse(repeat['updated'])
        p=self.st.home/'resources/current.zip'
        with ZipFile(p) as z:
            questions=[json.loads(b) for b in z.read('tasks.jsonl').splitlines()]
            answers=[json.loads(b) for b in z.read('key.jsonl').splitlines()]
            self.assertTrue(all('label' not in q and 'study' not in q and 'sources' not in q for q in questions))
            self.assertEqual({q['id'] for q in questions},{q['id'] for q in answers})
            ref={r['id']:r for r in answers}
            self.assertTrue(all(ref[q['id']]['label'] in q['options'] for q in questions))
            self.assertTrue(all(r['items']==r['correct'] for r in evaluate(ref,ref).values()))
            with self.assertRaises(ValueError):evaluate(ref,{})
        self.api.call('apply',base=2,actor='test',reason='停用',changes=[dict(kind='mask',key='MA:A-R01-1',value=dict(disabled=True))])
        self.assertEqual(self.api.call('resources',mode='failures')['total'],0)
        with ZipFile(p) as z:
            self.assertNotIn(b'A-R01-1',z.read('history.jsonl'))
            self.assertEqual(json.loads(z.read('manifest.json'))['rev'],3)
        self.assertEqual(self.api.call('resources',mode='failures',rev=2)['total'],2)
    def test_no_unexpected_changes(self):
        self.add('A-X','新的材料，留作测试。')
        self.assertEqual(harvest.run(self.st,'R01',self.file)['state'],'review')
        self.add('R01','对已有内容的改写。')
        self.assertEqual(harvest.run(self.st,'A-X',self.file)['state'],'review')
        with self.assertRaises(ValueError):harvest.run(self.st,'A-MISSING',self.file)
        self.assertEqual(self.st.verify()['rev'],1)
    def test_attempt(self):
        folder=self.root/'outputs'
        folder.mkdir()
        paper=folder/'证明.md'
        paper.write_text('原证明缺少共同见证，两路选择不兼容。',encoding='utf8')
        self.assertEqual(harvest.capture(self.st,paper,'R01',True)['hits'],1)
        self.assertEqual(self.st.read()['rev'],1)
        self.assertEqual(harvest.capture(self.st,paper,'R01')['hits'],1)
        self.assertEqual(harvest.capture(self.st,paper,'R01')['changes'],0)
        self.assertEqual(len(self.st.read()['study']),1)
        self.assertEqual(self.api.call('resources',mode='failures')['total'],1)
        self.assertEqual(self.api.call('resources',mode='history')['total'],2)
        self.assertEqual(self.api.call('resources',mode='history',rev=1)['total'],1)
        self.assertEqual(self.api.call('resources',mode='tasks')['total'],3)
        with self.assertRaises(ValueError):harvest.capture(self.st,self.file)
        paper.write_text("未发现反例，暂时停止。",encoding="utf8")
        self.assertEqual(harvest.capture(self.st,paper)['state'],"no_signal")
        self.assertEqual(self.st.read()['rev'],2)
    def test_unique(self):
        def one(k,answer):
            return resources.task(k,'field','匹配','重复文本',resources.ROLES,answer,'依据',[dict(study=k)])
        a,b=one('A','limits'),one('B','limits')
        merged=list(resources.unique_tasks([a,b]))
        self.assertEqual(len(merged),1)
        self.assertEqual(merged[0]['same_prompt_studies'],['A','B'])
        self.assertEqual(merged[0]['id'],list(resources.unique_tasks([b]))[0]['id'])
        self.assertFalse(list(resources.unique_tasks([a,one('C','summary')])))
    def test_empty(self):
        empty=Service(Store(self.root/'empty',create=True))
        self.assertEqual(empty.call('resources')['total'],0)
        with self.assertRaises(ValueError):empty.call('resources',mode='unknown')
