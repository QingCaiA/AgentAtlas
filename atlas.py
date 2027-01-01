"""AgentAtlas CLI. Uses Python 3.11+ standard library."""
from pathlib import Path
import sys,json,argparse
from agentatlas.store import HOME,Store
from agentatlas.adapter import import_db
from agentatlas.service import Service
from agentatlas.sync import sync, DEFAULT

def main():
    p=argparse.ArgumentParser(description='AgentAtlas 本地研究工作台')
    p.add_argument('--home',type=Path,default=HOME,help='独立数据库目录')
    sp=p.add_subparsers(required=True,dest='command')
    a=sp.add_parser('init',help='创建或追加导入只读研究库快照')
    a.add_argument('--source',type=Path)
    a=sp.add_parser('sync',help='预览单向同步，--apply 才导入新快照')
    a.add_argument('--source',type=Path,default=DEFAULT)
    a.add_argument('--apply',action='store_true')
    a.add_argument('--accept-revisions',dest='accept',action='store_true')
    a.add_argument('--expect-id',dest='expected_id')
    a.add_argument('--sha',help='限定预览时所见源库 SHA-256')
    a.add_argument('--rev',type=int,help='限定预览时的本地版本')
    a=sp.add_parser('harvest',help='更新本地资源，预览后仅接收预期的纯新增研究')
    a.add_argument('--expect-id',dest='expected')
    a.add_argument('--queued',nargs='+',dest='only')
    a.add_argument('--source',type=Path,default=DEFAULT)
    a=sp.add_parser('capture',help='无正式成果时只提取指定文稿中的失败线索')
    a.add_argument('file',type=Path)
    a.add_argument('--id',dest='study')
    a.add_argument('--check',dest='dry',action='store_true')
    a=sp.add_parser('verify-chains',help='使用本地受信 Lean 工具链重放组合，独立于网页服务')
    a.add_argument('--config',action='append',type=Path,help='可重复指定本机工具链配置')
    a.add_argument('--out',type=Path,required=True)
    a.add_argument('--rev',type=int)
    a.add_argument('--id',action='append',dest='select')
    a.add_argument('--limit',type=int,default=0)
    a.add_argument('--timeout',type=int,default=1800)
    a.add_argument('--incremental',action='store_true',help='按依赖摘要检查，生成 delta.json')
    a.add_argument('--baseline',type=Path,help='前一次增量检查的 delta.json')
    a.add_argument('--plan',action='store_true',help='只计算增量计划')
    a=sp.add_parser('attach-checks',help='绑定本地完整报告，未授权外部文件请勿导入')
    a.add_argument('report',type=Path)
    a.add_argument('--actor',required=True)
    a=sp.add_parser('serve',help='仅在 127.0.0.1 启动')
    a.add_argument('--port',type=int,default=0)
    a.add_argument('--open',action='store_true')
    a.add_argument('--readonly',action='store_true')
    a=sp.add_parser('apply',help='从文件读取事务，使用 - 从标准输入读取')
    a.add_argument('file')
    a=sp.add_parser('lean-audit',help='仅核验受信本机 Lean 源码，入口导入闭包、独立重放与公理审计')
    a.add_argument('--root',type=Path,required=True)
    a.add_argument('--module',required=True)
    a.add_argument('--theorem',action='append',required=True)
    a.add_argument('--version',choices=['4.19.0','4.36.0'],required=True)
    a.add_argument('--out',type=Path,required=True)
    a.add_argument('--bin-dir',type=Path)
    a.add_argument('--timeout',type=int,default=600)
    a.add_argument('--baseline',type=Path)
    a.add_argument('--package',type=Path,dest='packages',action='append',default=[])
    a.add_argument('--plan',action='store_true')
    a=sp.add_parser('review-check',help='独立核对送审包的文件、清单和证据行号，不执行内容')
    a.add_argument('path',type=Path)
    a=sp.add_parser('review-pack',help='导出本机送审包到新 ZIP 文件并自检')
    a.add_argument('--id',required=True)
    a.add_argument('--rev',type=int)
    a.add_argument('--out',type=Path,required=True)
    a=sp.add_parser('use-event',help='仅在本机按快照登记人工说明，独立于证明调用')
    for name in ('source','target','tool','note'):a.add_argument('--'+name,required=True)
    a.add_argument('--kind',required=True,choices=['blocked','contribution','discharged'])
    a.add_argument('--count',type=int,default=0)
    a.add_argument('--event-id')
    a=sp.add_parser('query',help='默认只读查询，仅 tools 的 --record-lookup 显式记录检索')
    a.add_argument('--record-lookup',action='store_true',help='显式记录当前工具结果中的有效入口，不保存查询文本')
    a.add_argument('op',choices=['use-stats','risk','dossier','reviewpack','screen','overview','study','search','claims','claim','evidence','routes','match','coverage','gaps','packet','opinions','source','files','lean','change','verify','watch','handoff','extract','discover','intake','questions','checks','agenda','tree','lessons','brief','evolution','resume','resources','rank','methods','tools','modules','proofpaths','lemmas'])
    a.add_argument('--target',help='methods 同时核对一个目标题')
    a.add_argument('--offset',type=int)
    a.add_argument('--trial',help='临时对照一段新文稿，不写入研究库')
    a.add_argument('--id');a.add_argument('--q')
    a.add_argument('--mode',help='proofpaths 用 joint / calls / effects / shared / boundaries / drafts / pending。methods 用 steps 查具体调用，proof 查跨研究使用，internal 查同项使用。tools 用 steps 仅列有已核步骤的研究。')
    a.add_argument('--status');a.add_argument('--limit',type=int);a.add_argument('--rev',type=int)
    a.add_argument('--at');a.add_argument('--before',type=int)
    a.add_argument('--sha');a.add_argument('--line',type=int)
    a.add_argument('--scope',type=json.loads);a.add_argument('--delivered',nargs='*')
    a.add_argument('--advice',action='store_true')
    a.add_argument('--markdown',action='store_true',help='将 brief 或 dossier 输出为 Markdown')
    a.add_argument('--compact',action='store_true',help='精简 tools / methods / questions / discover 的证据，checks 只压缩空白')
    a=sp.add_parser('scan',help='冻结全库候选清单，仅使用指定版本')
    a.add_argument('--summary-only',action='store_true',help='只向规则传递每条摘要文本')
    a.add_argument('--rev',required=True,type=int)
    a.add_argument('--out',required=True,type=Path)
    a.add_argument('--sha')
    a=sp.add_parser('trial',help='冻结、预注册、运行或复验独立选题')
    a.add_argument('phase',choices=['freeze','register','run','verify'])
    a.add_argument('folder',type=Path)
    a.add_argument('--rev',type=int)
    a.add_argument('--sha')
    args=vars(p.parse_args())
    command=args.pop('command')
    home=args.pop('home')
    if command=='review-check':
        from agentatlas.packet_check import verify_packet
        print(json.dumps(verify_packet(args['path']),ensure_ascii=False,indent=2))
        return
    if command=='lean-audit':
        from agentatlas.lean_audit import run
        print(json.dumps(run(home,**args),ensure_ascii=False,indent=2))
        return
    db=None if command=='trial' and args['phase']!='freeze' else Store(home,create=command=='init')
    if command=='trial':
        from agentatlas import prospect
        phase=args.pop('phase')
        if phase=='freeze':res=prospect.freeze(db,**args)
        else:
            if args.get('rev') is not None or args.get('sha'):raise ValueError('版本仅在冻结时指定')
            res=getattr(prospect,phase)(args['folder'])
    elif command=='init':
        src=args.get('source')
        if not src:res=db.verify()
        elif db.read()['import']:res=sync(db,src,apply=True)
        else:res=import_db(db,src)
    elif command=='sync':
        res=sync(db,**args)
        if args['apply'] and args.get('expected_id'):
            try:res['intake']=Service(db).call('intake',rev=res['rev'],id=args['expected_id'])
            except Exception as e:res['intake_error']='快照已确认，生成接收单失败。'+str(e)
    elif command=='harvest':
        from agentatlas.harvest import run
        res=run(db,**args)
    elif command=='capture':
        from agentatlas.harvest import capture
        res=capture(db,**args)
    elif command=='verify-chains':
        from agentatlas.kernel import campaign
        configs=args.pop('config') or [db.home/'engine'/f for f in ('config.json','config36.json') if (db.home/'engine'/f).is_file()]
        if not configs:raise ValueError('请用 --config 提供受信的本机 Lean 配置')
        from agentatlas.incremental import execute
        incremental=args.pop('incremental') or args['baseline'] or args['plan']
        if not incremental:
            args.pop('baseline')
            args.pop('plan')
        ix=Service(db).get(args.pop('rev'))
        from agentatlas.methods import before_campaign
        before_campaign(db,ix,args.get('select'),args.get('limit'))
        res=(execute if incremental else campaign)(db,ix,configs,args.pop('out'),**args)
    elif command=='attach-checks':
        from agentatlas.kernel import attach
        res=attach(db,**args)
    elif command=='serve':
        from agentatlas.server import serve
        return serve(db,**args)
    elif command=='scan':
        from agentatlas.scan import freeze
        res=freeze(db,**args)
    elif command=='review-pack':
        from agentatlas.review_pack import export
        out=args.pop('out')
        if out.suffix.lower()!='.zip':raise ValueError('请指定新的 ZIP 路径')
        res=export(Service(db).call('reviewpack',**args),db,out)
    elif command=='use-event':
        from agentatlas.use_stats import outcome
        res=outcome(db,Service(db),**args)
    elif command=='query':
        record_lookup=args.pop('record_lookup')
        if record_lookup and (args['op']!='tools' or args['rev'] is not None or args['at']):
            raise ValueError('仅 tools 当前版本可选择记录检索')
        markdown=args.pop('markdown')
        compact=args.pop('compact')
        if compact and args['op'] not in ('tools','methods','questions','discover','checks','modules','proofpaths','lemmas','reviewpack'):
            raise ValueError('--compact 仅支持 tools / methods / questions / discover / checks / modules / proofpaths / lemmas / reviewpack')
        if markdown and args['op'] not in ('brief','dossier'):raise ValueError('--markdown 仅适用于 brief 或 dossier')
        api=Service(db)
        res=api.call(**{k:v for k,v in args.items() if v is not None})
        if compact and args['op']=='reviewpack':
            from agentatlas.review_pack import compact as preview_pack
            print(json.dumps(preview_pack(res),ensure_ascii=False,separators=(',',':')));return
        if record_lookup:
            from agentatlas.use_stats import record_lookup
            res['lookup_receipt']=record_lookup(db,api,res)
        if compact and args['op']=='lemmas':
            for x in res.get('results',[]):
                for k in ('proposals','demo','limits','refs','verified','before'):x.pop(k,None)
            print(json.dumps(res,ensure_ascii=False,separators=(',',':')));return
        if compact and args['op']=='proofpaths':
            from agentatlas.proof_match import brief
            res=brief(res)
            print(json.dumps(res,ensure_ascii=False,separators=(',',':')));return
        if compact and args['op']=='modules':
            res['results']=[{k:x[k] for k in ('id','title','status')} for x in res['results']]
            print(json.dumps(res,ensure_ascii=False,separators=(',',':')));return
        if compact:
            from agentatlas.compact_view import page_view
            print(json.dumps(page_view(args['op'],res),ensure_ascii=False,separators=(',',':')))
            return
        if markdown:
            if args['op']=='dossier':from agentatlas.research_flow import render
            else:from agentatlas.agenda import render
            print(render(res))
            return
    else:
        packet=json.loads(sys.stdin.read() if args['file']=='-' else Path(args['file']).read_text(encoding='utf-8-sig'))
        res=Service(db).call('apply',**packet)
    print(json.dumps(res,ensure_ascii=False,indent=2))

if __name__=='__main__':
    try:main()
    except KeyboardInterrupt:pass
    except Exception as e:
        print('AgentAtlas:',e,file=sys.stderr)
        raise SystemExit(1)
