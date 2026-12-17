"""Static inspection only. Reads ProgFeed git archive and grades without extracting or running code."""
import zipfile,collections,csv,io,ast,json,re,hashlib
Z=zipfile.ZipFile('progrepo.zip')
root='progFeed-dataset-public-e020c7c013187dba7b4130991eadc539d115526a/'
csv_bytes=Z.read(root+'all_submissions_consolidated.csv')
assert hashlib.sha256(csv_bytes).hexdigest()=='228124c59a5b5a87dec983b43099ec31abe6ca1dcfba45e3aaddc3d83382895b'
allrows=list(csv.DictReader(io.StringIO(csv_bytes.decode(),newline='')))
d=collections.defaultdict(lambda:collections.defaultdict(dict))
for r in allrows:
 if r['lab'] in ['lab05','lab06','lab07','lab09'] and r['exp_group']:
  d[r['student_id'],r['lab']][r['submission_timestamp']][r['test_name']]=r
def path(r):return root+'all_labs/'+'/'.join([r['lab'],r['student_id'],r['submission_timestamp'],''])
def body(r):
 try:return Z.read(path(r)+r['source_file']).decode('utf-8-sig',errors='replace')
 except KeyError:return ''
def signature(r):
 f=body(r)
 if not f:return 'absent',None
 try:t=ast.parse(f)
 except SyntaxError:return 'unparseable',None
 nodes=[n for n in t.body if type(n)==ast.FunctionDef and n.name==r['function_name']]
 return ('defined',ast.dump(nodes[0],include_attributes=False)) if len(nodes)==1 else ('missing-or-duplicate',None)
C=collections.Counter()
for (u,l),G in d.items():
 ts=sorted(G)
 for j,t in enumerate(ts):
  for n,r in G[t].items():
   if r['status']!='failed' or len(json.loads(r['testcase_mask'] or '[]'))==10:continue
   log=json.loads(Z.read(path(r)+'results.json'))
   out=next(z['output'] for z in log['tests'] if z['name']==n)
   if '❌ Missing ' not in out:
    C[l,'other']+=1;continue
   state,s0=signature(r);C[l,state]+=1
   if state!='defined':continue
   if j+1==len(ts) or n not in G[ts[j+1]]:continue
   s=G[ts[j+1]][n];C[l,'next']+=1
   if s0!=signature(s)[1]:continue
   C[l,'sameAST']+=1
   if len(json.loads(s['testcase_mask'] or '[]'))!=10:continue
   C[l,'restored']+=1
   if s['status']=='passed':C[l,'passed']+=1
for l in sorted(set(l for l,k in C)):
 print(l,{k:v for (lab,k),v in C.items() if lab==l})
print('all',{k:sum(v for (lab,key),v in C.items() if key==k) for k in sorted(set(k for lab,k in C))})
