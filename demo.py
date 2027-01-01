"""Build a tiny local fixture from text, then import it through the production adapter."""
from contextlib import closing
import json
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import zlib

from agentatlas.adapter import import_db
from agentatlas.store import HOME, Store, digest, dump

EXAMPLES = Path(__file__).resolve().parent / 'examples'


def sample(path):
    doc = json.loads((EXAMPLES / 'card.json').read_text(encoding='utf-8'))
    name = doc['sources'][0]
    raw = (EXAMPLES / name).read_bytes()
    sha = digest(raw)
    # Mirror the evidence anchors produced when MathAtlas registers this card.
    for claim in doc.get('main_claims', []):
        for ref in claim['evidence']:
            if ref['source'] != name or not 1 <= ref['line'] <= len(raw.splitlines()):
                raise ValueError('演示主张未指向随附原文的有效行')
            ref.update(sha=sha, end_line=ref['line'], anchor_state='located')
    with closing(sqlite3.connect(path)) as db:
        db.executescript((EXAMPLES / 'schema.sql').read_text(encoding='utf-8'))
        with db:
            db.execute('insert into blobs values(?,?,?)', (sha, len(raw), zlib.compress(raw)))
            db.execute('insert into files values(?,?,?,?)', (doc['id'], name, 'document', sha))
            db.execute('insert into studies values(?,?)', (doc['id'], dump(doc)))
            for case in doc['examples']:
                db.execute('insert into cases values(?,?,?)',
                           (case['id'], doc['id'], dump(dict(case, study=doc['id']))))


def main():
    store = Store(HOME / 'demo', create=True)
    if store.read()['rev'] == 0:
        with TemporaryDirectory(dir=store.home) as tmp:
            path = Path(tmp) / 'example.db'
            sample(path)
            import_db(store, path, expected_rev=0)
    if 'A-DEMO' not in store.read()['study']:
        raise SystemExit('演示目录已被其他记录占用。未替换数据。')
    print('演示库 .local/demo  ·  A-DEMO  ·  版本', store.read()['rev'])
    print('查看原件  python -X utf8 atlas.py --home .local/demo query source --id A-DEMO')
    print('预览送审材料  python -X utf8 atlas.py --home .local/demo query reviewpack --id A-DEMO --compact')


if __name__ == '__main__':
    main()
