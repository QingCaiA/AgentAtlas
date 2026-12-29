"""Append-only transactions. All mutable data live in a private local directory."""
import hashlib, json, re, sqlite3
from pathlib import Path
from datetime import datetime, timezone, timedelta
from contextlib import closing, contextmanager

HOME = Path(__file__).resolve().parents[1] / '.local'
KEY = re.compile(r'^[A-Za-z0-9][A-Za-z0-9._:/-]{0,155}$')
KINDS = ('claim','evidence','route','opinion','review','mapping','study','import','mask')
def dump(obj):
    return json.dumps(obj,ensure_ascii=False,sort_keys=True,separators=(',',':'),allow_nan=False)
def digest(s):
    return hashlib.sha256(s if isinstance(s,bytes) else s.encode()).hexdigest()
def require(b,msg):
    if not b:raise ValueError(msg)
def moment(t=None):
    d=datetime.fromisoformat(t.replace('Z','+00:00')) if t else datetime.now(timezone.utc)
    require(d.tzinfo is not None,'时间必须带时区')
    return d.astimezone(timezone.utc).isoformat(timespec='microseconds')
def readonly(p):
    c=sqlite3.connect(p.resolve(strict=True).as_uri()+'?mode=ro&immutable=1',uri=True)
    c.row_factory=sqlite3.Row
    c.execute('pragma query_only=ON')
    return c

DDL="""
create table if not exists events(
 seq integer primary key, stamp text not null unique, actor text not null, reason text not null,
 previous text not null, checksum text not null);
create table if not exists items(
 kind text not null, key text not null, seq integer references events(seq),
 body text not null, primary key(kind,key,seq));
create index if not exists ix_items_rev on items(seq);
create table if not exists alerts(seq integer references events(seq),route text,old text,new text,primary key(seq,route));
"""
class Store:
    def __init__(self,home=HOME,create=False):
        self.home=Path(home).resolve()
        self.path=self.home/'atlas.sqlite'
        if create:
            self.home.mkdir(parents=True,exist_ok=True)
            with closing(self.connect()) as db:
                db.executescript(DDL)
                for t in ('events','items','alerts'):
                    for op in ('update','delete'):
                        db.execute(f"create trigger if not exists no_{op}_{t} before {op} on {t} begin select raise(abort,'append only');end")
                db.commit()
        require(self.path.is_file(),'尚未初始化，请先运行 init')
    def connect(self):
        c=sqlite3.connect(self.path,timeout=15)
        c.row_factory=sqlite3.Row
        c.execute('pragma foreign_keys=ON')
        return c
    def snapshot(self,sha):
        require(bool(re.fullmatch('[0-9a-f]{64}',sha)),'快照编号无效')
        return self.home/'snapshots'/(sha+'.sqlite')
    def read(self,rev=None,at=None):
        require(not (rev is not None and at),'版本与时间只能选其一')
        with closing(self.connect()) as db:
            db.execute('begin')
            head=db.execute('select coalesce(max(seq),0) from events').fetchone()[0]
            if at: rev=db.execute('select coalesce(max(seq),0) from events where stamp<=?',(moment(at),)).fetchone()[0]
            rev=head if rev is None else int(rev)
            require(0<=rev<=head,'无效修订号')
            state={k:{} for k in KINDS}
            for k,key,n,b in db.execute('select kind,key,max(seq),body from items where seq<=? group by kind,key',(rev,)):
                obj=json.loads(b)
                if not obj.get('_removed'):state[k][key]={**obj,'_rev':n}
            state['rev']=rev
            state['stamp']=db.execute('select stamp from events where seq=?',(rev,)).fetchone()[0] if rev else None
            return state
    def append(self,base,changes,actor,reason,alerts=()):
        require(changes and actor.strip() and reason.strip(),'需要变更、操作者和原因')
        packed=[]
        for (k,key),v in sorted(changes.items()):
            require(k in KINDS and KEY.fullmatch(key),f'非法标识 {k}/{key}')
            packed.append([k,key,dump({a:b for a,b in v.items() if a!='_rev'})])
        alerts=sorted([list(z) for z in alerts])
        with closing(self.connect()) as db:
            db.execute('begin immediate')
            last=db.execute('select * from events order by seq desc limit 1').fetchone()
            require((last['seq'] if last else 0)==base,'其他写入已发生，请刷新再操作')
            seq=base+1
            stamp=moment()
            if last and stamp<=last['stamp']:
                stamp=(datetime.fromisoformat(last['stamp'])+timedelta(microseconds=1)).isoformat(timespec='microseconds')
            fields=[seq,stamp,actor,reason,last['checksum'] if last else '']
            checksum=digest(dump([fields,packed,alerts]))
            db.execute('insert into events values(?,?,?,?,?,?)',(*fields,checksum))
            db.executemany('insert into items values(?,?,?,?)',((k,key,seq,b) for k,key,b in packed))
            db.executemany('insert into alerts values(?,?,?,?)',((seq,*v) for v in alerts))
            db.commit()
        return seq
    def log(self,rev):
        with closing(self.connect()) as db:
            return [dict(r) for r in db.execute('select e.*, (select count(*) from items where seq=e.seq) as changes from events e where seq<=? order by seq desc',(rev,))]
    def alerts(self,rev):
        with closing(self.connect()) as db:
            return [dict(r) for r in db.execute('select * from alerts where seq<=? order by seq desc, route',(rev,))]
    def verify(self):
        previous=''
        with closing(self.connect()) as db:
            db.execute('begin')
            require(db.execute('pragma integrity_check').fetchone()[0]=='ok','主库完整性异常')
            require(not db.execute('pragma foreign_key_check').fetchall(),'外键异常')
            seq=0
            for row in db.execute('select * from events order by seq'):
                seq+=1
                items=[list(r) for r in db.execute('select kind,key,body from items where seq=? order by kind,key',(seq,))]
                alerts=[list(r) for r in db.execute('select route,old,new from alerts where seq=? order by route',(seq,))]
                require(seq==row[0] and previous==row[4] and digest(dump([list(row)[:5],items,alerts]))==row[5],f'事件校验失败 {seq}')
                previous=row[5]
            files=set()
            for (b,) in db.execute("select body from items where kind='import'"):
                sha=json.loads(b)['sha']
                if sha in files:continue
                with self.snapshot(sha).open('rb') as fh:
                    require(hashlib.file_digest(fh,'sha256').hexdigest()==sha,'快照校验异常')
                files.add(sha)
            return {'rev':seq,'checksum':previous,'snapshots':len(files),'integrity':'ok'}
