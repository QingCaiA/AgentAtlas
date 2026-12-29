"""Local read-side only. Never imports live MathAtlas or reads an experiment."""
from contextlib import closing
import sqlite3
import zlib

from .adapter import library
from .method_view import Book, CATALOG


def book(store, ix):
    if hasattr(ix,'method_book'):
        return ix.method_book
    if not ix.s['import']:
        return Book(None, None)

    def enabled(k):
        key = 'MA:'+k
        return key in ix.s['evidence'] and ix.check.check('e:'+key)['status']=='active'

    with closing(library(store,ix.s)) as db:
        versions = {k:v['_rev'] for k,v in ix.s['study'].items()}
        ix.method_book = Book(db, store.home/CATALOG, enabled, versions,
                              ix.s['import']['MA:library']['sha'])
    return ix.method_book


def annotate(store, ix, result, key):
    # Enrich only presentation copies returned by discover. Never alter the
    # discovery cache, Lean campaign, handoff hashes or frozen ranking input.
    try:
        catalog = book(store,ix)
        if key in catalog.records:
            result['method_preflight'] = catalog.guard({key})
        for item in result['results']:
            ids = {z['study'] for z in item['steps']}
            info = catalog.guard(ids)
            if any(info[k] for k in ('methods','cases','alerts','revisions','conflicts')):
                item['method_preflight'] = info
    except (ValueError,KeyError,TypeError,OSError,sqlite3.Error,zlib.error):
        # A damaged optional catalog must not make the old discovery API unusable.
        result['method_warning'] = '方法或证据版本异常，核对原件后再组合。'


def checks(store, ix, catalog, key, target, rows):
    """Only receipt-bound, active stages. Study overlap does not prove use of the method."""
    from .kernel import saved
    ids = {key.upper(),target.upper()} & catalog.records.keys()
    names = {(r['study'],r['sha'],r['line'],r['lean']) for c in rows for r in c.get('evidence',[]) if 'lean' in r}
    info = dict(available=False,total=0,results=[],
                notice='同一快照的条件组合单列。研究编号重合不代表使用了这条方法。请用 query checks 核对余下前提。')
    if not ids and not names:
        return info
    report = saved(store,ix)
    if not report:
        return info
    info.update(available=True,report_rev=report['rev'])
    for item in report['results']:
        stages = item['stages']
        if item['status']!='verified' or not all(v['study'] in catalog.records for v in stages):
            continue
        studies = [v['study'] for v in stages]
        hit = any((v['study'],v['sha'],v['line'],v['decl']) in names for v in stages)
        if not hit and ids.isdisjoint(studies):
            continue
        info['total'] += 1
        if len(info['results'])<8:
            info['results'].append(dict(id=item['id'],studies=studies,entry_match=hit,
                                        assumptions=item['report']['assumptions']))
    return info


def before_campaign(store, ix, select, limit):
    """Display only. Never feed warnings into candidate selection or Lean."""
    import sys
    from .discovery import Discovery
    from .kernel import LINKS
    try:
        b = book(store,ix)
        if select or limit:
            d = Discovery(store,ix)
            rows = [r for r in d.all if r['kind'] in LINKS and r['source']=='lean'
                    and (not select or r['id'] in select)]
            ids = {s['study'] for r in rows[:limit or None] for s in d.result(r,'')['steps']}
        else:
            ids = set(b.records)
        info = b.guard(ids)
        print('组合前核对 · v'+str(ix.s['rev']),info['notice'],file=sys.stderr)
        for name in info['methods']:
            card = b.cards[name]
            print(name,card['limits'],file=sys.stderr)
        for version in info['alerts']:
            print(version['study'],version['why'],file=sys.stderr)
        for x in info['cases'][:10]:
            print(x['id'],x['title'],x['scope'],file=sys.stderr)
        if len(info['cases'])>10:
            print('共',len(info['cases']),'条反例与边界，按研究编号用 query methods 查全。',file=sys.stderr)
        for w in info['conflicts']:
            print(w['study'],w['reason'],file=sys.stderr)
    except (ValueError,KeyError,TypeError,OSError,sqlite3.Error,zlib.error):
        print('方法注释不可用，请先核对原件。',file=sys.stderr)
