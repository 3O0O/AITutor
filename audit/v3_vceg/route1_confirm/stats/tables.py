"""Final table generation from locked data. Uses explicit denominators and units."""
from pathlib import Path
import json
import sys
def get(p):return json.loads(p.read_bytes())
def table(cols,rows):
 a=cols.split('|');out=['|'+cols+'|','|:---|'+'---:|'*(len(a)-1)]
 for row in rows:
  assert len(row)==len(a)
  out+=['|'+'|'.join(map(str,row))+'|']
 return '\n'.join(out)
def pct(x):return '无'if x is None else f'{x:.2%}'
def num(x):return '无'if x is None else f'{100*x:+.3f}'.replace('-','−')
def ci(r):return '['+', '.join(num(v)for v in r)+']'
def metrics(z):
 return [num(z['estimate']),ci(z['ci95']['envelope']),*[ci(z['bonf3'][k])for k in ('family','component','envelope')]]
def tables(p):
 x=get(p/'decision.json');g=x['groups']['all'];t=g['closed']['contrasts'];m=g['math']['contrasts'];r=get(p/'review.json');h=get(p/'HMW.json')
 out={}
 out['primary']=table('J4 减对照（百分点）|点估计|95% 包络|同时·整族|同时·宽分量|同时·保守包络',[[s,*metrics(z)]for s,z in [('迁移 − A＞C＞B',t['ACB']),('迁移 − 自查 R',t['R']),('数学 − A＞C＞B',m['ACB'])]])
 def s(v):return num(v['estimate'])+' '+ci(v['ci95']['envelope'])
 out['aux']=table('对照|全三对迁移|仅 AB 迁移|全三对数学|仅 AB 数学',
 [[label,*[s(x['groups'][group][ep]['contrasts'][key])if key in x['groups'][group][ep]['contrasts']else'—'for ep in ('closed','math')for group in ('all','AB')]]for key,label in [('ACB','固定 A＞C＞B'),('CBA','固定 C＞B＞A'),('random','同对等概率'),('permuted','片内错配'),('R','自查 R'),('X','无课 X')]])
 modes={'closed':'收尾 800','n800':'自然 800','n1600':'自然 1,600'}
 out['means']=table('口径|比较|J4|A＞C＞B|C＞B＞A|等概率|错配|R|X|J4−A＞C＞B（点）',
 [[label,tag,*[pct(x['groups'][scope][mode]['means'][v])for v in ('J4','ACB','CBA','random','permuted','R','X')],s(x['groups'][scope][mode]['contrasts']['ACB'])]for mode,label in modes.items()for scope,tag in [('all','三对'),('AB','AB')]])
 def trip(k,t):return '/'.join(str(t[k][i])for i in 'HMW')
 out['HMW']=table('终测口径|抽样|A|B|C|R|X|S',[[label,tag,*[trip(k,h[mode][method])for k in 'ABCRXS']] for mode,label in modes.items()for method,tag in [('two','2×8'),('one','1×16'),('all','全部')]])
 out['math']=table('比较|明确正误对|来自题族|有效选择|严格选对|J4 期望|固定 A＞C＞B|固定 C＞B＞A|错配',[[label,str(z['eligible'])+'/'+str(z['n']),z['eligible_families'],z['valid'],z['strict_correct'],*[pct(z['conditional'][k])for k in ('J4','ACB','CBA','permuted')]]for scope,label in [('all','三对'),('AB','仅 AB')]for z in [x['groups'][scope]['math']]])
 out['order']=table('比较集|对数|稳定|都选前|都选后|单缺|双缺|稳定选对|稳定选错',[[k+(' 明确正误'if z=='SE'else''),sum(u.get(j,0)for j in ('valid','first','second','one_missing','two_missing')),*[u.get(j,0)for j in ('valid','first','second','one_missing','two_missing')],*[u.get(j,0)if z=='SE'else'—'for j in ('correct','wrong')]]for k in ['all','AB','AC','BC']for z in ['all','SE']for u in [r['pairs'][k][z]]])
 v=r['raters']
 out['ratings']=table('对象|一致数|一致率|κ|双 S|双 E|双 N|双 U',[[k,f"{u['agree']}/{u['n']}",pct(u['agreement']),f"{u['kappa']:.4f}"if u['kappa']is not None else'未定义',*[u['matrix'][c][c]if k not in ['学生状态','首错分类']else'—'for c in 'SENU']]for k,u in [('学生状态',v['student']),('数学总计',v['math']),*v['by_arm'].items(),('首错分类',v['repair'])]])
 out['jobs']=table('作业|段|节点|起止（集群时间）|主记录 / batch|秒',[[y['job'],y['stage'],y['node'],y['begin'].split('T')[1]+'–'+y['end'].split('T')[1],' / '.join(' '.join(y[z])for z in ['main','batch']),y['seconds']]for y in get(p/'ledger.json')['jobs']])
 return out
if __name__=='__main__':
 p=Path(sys.argv[1])
 with (p/'tables.json').open('x')as f:json.dump(tables(p),f,ensure_ascii=False,indent=1,sort_keys=True)
