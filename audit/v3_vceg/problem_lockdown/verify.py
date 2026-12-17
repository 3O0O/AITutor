from stats import *
import csv
checkfile('registered.sha',True);checkfile('freeze.sha',True);checkfile('grading_freeze.sha',True)
checkfile('mtb_registered.sha',True);checkfile('mtb.sha');checkfile('cpu4.sha');checkfile('budget.sha',True)
for line in Path('remote.sha').read_text().splitlines():
 h,f=line.split('  ');assert h==sha('raw/'+f)
assert Path('blind/review0.tsv').read_bytes().replace(b'k=109',b'k=210')==Path('blind/review0_amended.tsv').read_bytes()
assert 'P037' in read('sealed/exclusions.json')
for name in ('follow.sha','follow_remote.sha','claim.sha'):
 for line in Path(name).read_text().splitlines():
  h,f=line.split('  ');assert h==sha(f.replace('logs/','raw/').replace('results/','raw/')),f
account={z['JobID']:z for z in csv.DictReader(open('raw/sacct.psv'),delimiter='|')}
account.update({z['JobID']:z for z in csv.DictReader(open('raw/sacct_follow.psv'),delimiter='|')})
assert 'gres/gpu=1' in account['116318']['AllocTRES'] and 'gpu=' not in account['116322']['AllocTRES']
assert '--gres=gpu:1\n' in Path('follow/run.sbatch').read_text()
for j in ('116304','116304.batch','116312','116312.batch','116318','116318.batch','116322','116322.batch'):
 assert account[j]['State']=='COMPLETED' and account[j]['ExitCode']=='0:0'
assert 'gres/gpu=1' in account['116304']['AllocTRES'] and 'gpu=' not in account['116312']['AllocTRES']
assert '--gres=gpu:1\n' in Path('code/run.sbatch').read_text()
assert 'grade' not in [v for q in read('sealed/cases.json') for v in q]
a=read('trial_stats.json');b=read('budget_stats.json');m=read('mtb_stats.json');j=read('joined.json')
assert a['n']==len(j)==124
assert len(read('raw/grades4.json'))==1488 and len(read('raw/students.json'))==372
for z in 'TUF':
 x=a['overall']['arms'][z];v=x['totals']
 for cap in ('800','1600'):
  assert sum(v[f+cap] for f in 'HWM')==496
 assert sum(x['moves'].values())==496 and sum(a['blind'][z]['counts'].values())==124
 assert len(b[z]['sources'])==124
 assert sum(y['arms'][z]['totals']['H800'] for y in a['panel'].values())==v['H800']
 assert a['blind'][z]['counts'].get('Y',0)==v['repair']
 assert b[z]['all']['base_rate']==v['H800']/496
assert m['native']['main']['n']==m['lrec']['main']['n']==19
assert all(len(read('raw/mtb_'+name+'.json')['rows'])==152 for name in ('native','lrec'))
assert sha('raw/students.json') in Path('raw/116304.out').read_text()
for name in ('native','lrec'):
 assert len(read('mtb/output_'+name+'.json')['rows'])==76
assert sha('raw/students.json') in Path('raw/116318.out').read_text()
assert all(sum(v.values())==496 for v in read('follow_stats.json')['counts'].values())
assert all(z['length']>800 for z in read('raw/grades4.json') if z['y800']=='M')
assert all(read('sealed/pool.json')[z['id']]['native']==z['arms']['T'] for z in read('sealed/cases.json'))
for f in ('blind','repair','n','iaa'):
 assert a[f]==read('local_repair_only.json')[f]
import crosscheck
paths=[p for p in Path('.').rglob('*') if p.is_file() and p.name not in ('manifest.json',) and not p.name.startswith('.')]
report=Path('../PROBLEM_LOCKDOWN_VERDICT.md')
if report.exists():paths.append(report)
files={str(p):sha(p) for p in sorted(paths)}
if Path('manifest.json').exists():
 assert files==read('manifest.json')
else:save('manifest.json',files)
print('verified',len(files),'files',len(j),'sources',round(sum(int(account[n]['ElapsedRaw']) for n in ['116304','116318'])/3600,6),'GPU allocation h')
