"""Deterministic capture of every candidate before using any evaluation labels."""
from pathlib import Path
from .store import dump,digest,require
from .adapter import hashfile
from .search import Index
from .agenda import Agenda,gaps
from .frontier import collect


class Snapshot:
    """Allow the algorithm to request exactly one immutable source database."""
    def __init__(self,path,sha):
        self.path=path
        self.sha=sha

    def snapshot(self,sha):
        require(sha==self.sha,'禁止跨版本读取')
        return self.path


def blind(summaries):
    # Only strings are passed to the generator. No tags, topics, prior directions or ranking.
    return [dict(kind=t,question=title,quote=quote) for text in summaries
            for t,title,_,quote,derived in gaps(dict(summary=text,limits='')) if derived]


def freeze(store,rev,out,sha=None,summary_only=False):
    state=store.read(rev)
    source=state['import']['MA:library']['sha']
    path=store.snapshot(source)
    require((not sha or sha==source) and hashfile(path)==source,'源快照不匹配')
    frozen=Snapshot(path,source)
    if summary_only:
        from collections import Counter
        from .logic import Evaluate
        check=Evaluate(state)
        summaries={k:v['summary'] for k,v in state['study'].items() if check.check('e:MA:'+k)['status']=='active'}
        derived=[dict(study=k,**r) for k,v in sorted(summaries.items()) for r in blind([v])]
        data=dict(rev=rev,snapshot=source,study_count=len(summaries),results=derived,
                  total=len(derived),counts=dict(Counter(r['kind'] for r in derived)),
                  inputs_sha=digest(dump(summaries)),summary_only=True)
    else:
        ix=Index(frozen,state)
        rules=collect(frozen,ix)
        board=Agenda(frozen,ix,rules)
        data=board.page('','','',len(board.rows),0)
        data.update(study_count=len(board.studies),
                    sources={k:{f:v[f] for f in ('title','summary','limits','status','doc','_rev')}
                             for k,v in board.studies.items()},structural=rules)
    data.update(stamp=state['stamp'],state_sha=digest(dump(state)),
                methods={p.name:hashfile(p) for p in sorted(Path(__file__).parent.glob('*.py'))})
    require(hashfile(path)==source,'快照运行中发生变化')
    out=Path(out)
    out.parent.mkdir(parents=True,exist_ok=True)
    with out.open('x',encoding='utf8') as f:f.write(dump(data))
    return dict(rev=rev,snapshot=source,studies=data['study_count'],total=data['total'],
                counts=data['counts'],sha256=hashfile(out))
