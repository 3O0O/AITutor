from common import *
def build(directory):
 v=get(directory/'tables.json')
 v.update(get(W/'protocol/commentary.json'))
 v['matched']=get(directory/'matched.json')['table']
 text=(W/'protocol/report_template.md').read_text()
 names=re.findall(r'{{(\w+)}}',text)
 assert sorted(names)==sorted(v)
 for k,t in v.items():text=text.replace('{{'+k+'}}',t)
 assert '{{'not in text
 return text
if __name__=='__main__':
 out=build(W/'results');path=W.parent/'MORNING_CCFA_PROGRESS_REPORT.md'
 if '--check'in sys.argv:assert path.read_text()==out
 else:
  with path.open('x')as f:f.write(out)
