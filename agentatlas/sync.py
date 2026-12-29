"""Explicit one-way sync. Inspect a temporary copy, never run SQL on the source."""
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
import json
from .store import require, readonly, digest, dump
from . import adapter

DEFAULT = Path(__file__).resolve().parents[2] / 'math-atlas' / 'vault' / 'research.db'


class Scratch:
    def __init__(self,root):
        self.home=Path(root)
        self.path=self.home/'atlas.sqlite'
    def snapshot(self,sha):
        return self.home/'snapshots'/(sha+'.sqlite')


def inventory(file):
    with closing(readonly(file)) as db:
        require(db.execute('pragma quick_check').fetchone()[0]=='ok','副本完整性检查失败')
        ids={i:digest(dump(json.loads(doc))) for i,doc in db.execute('select id,doc from studies')}
        rows=set()
        for table in ('cases','ideas','edges','files'):
            for data in db.execute('select * from '+table):
                rows.add((table,digest(dump(tuple(data)))))
        return ids,rows


def preview(store,source=DEFAULT,expected_id=None):
    state=store.read()
    old=state['import'].get('MA:library',{}).get('sha')
    p=Path(source).resolve(strict=True)
    require(p!=store.path and p.is_file(),'需要有效的独立来源文件')
    adapter.stable(p)
    sha=adapter.hashfile(p)
    adapter.stable(p)
    now=dict(rev=state['rev'],current=old,incoming=sha,identical=sha==old,
             added=[],edited=[],removed=[],lost={},gained={},review_required=False)
    if old==sha:
        require(adapter.hashfile(store.snapshot(old))==sha,'本地快照校验失败')
        ids=state['study']
    else:
        with TemporaryDirectory(dir=store.home) as tmp:
            view=Scratch(tmp)
            require(sha==adapter.freeze(view,p),'来源已更新，请刷新预览')
            ids,rows=inventory(view.snapshot(sha))
        if old:
            require(adapter.hashfile(store.snapshot(old))==old,'原有快照完整性异常')
        before,base=inventory(store.snapshot(old)) if old else ({},set())
        from collections import Counter
        now.update(added=sorted(ids.keys()-before.keys()),removed=sorted(before.keys()-ids.keys()),
                   edited=sorted(k for k in before.keys()&ids.keys() if ids[k]!=before[k]),
                   lost=dict(Counter(t for t,_ in base-rows)),gained=dict(Counter(t for t,_ in rows-base)))
        now['review_required']=bool(now['lost'] or now['removed'] or now['edited'])
    if expected_id:
        require(expected_id in ids,'预期研究尚未出现在源快照，请先核实 MathAtlas 登记')
    now['count']=len(ids)
    return now


def sync(store,source=DEFAULT,apply=False,accept=False,expected_id=None,rev=None,sha=None,*,rebuild=True):
    plan=preview(store,source,expected_id)
    if not apply:return plan
    require(rev is None or plan['rev']==rev,'本地版本已改变，请重新预览')
    require(sha is None or plan['incoming']==sha,'源库内容已改变，请重新预览')
    def finish(result):
        if not rebuild:return result
        from .harvest import after_write
        return after_write(store,result)
    if plan['identical']:return finish(dict(**plan,changes=0))
    require(not plan['review_required'] or accept,'含修订、移除或替换，先审阅差异，再用 --accept-revisions 明确确认')
    result=adapter.import_db(store,source,expected_rev=plan['rev'],expected_sha=plan['incoming'])
    return finish(dict(**result,plan=plan))
