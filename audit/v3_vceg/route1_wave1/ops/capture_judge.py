"""Wait on one existing interface allocation. Never score or trigger a job."""
from pull import *
def run(which):
 assert re.fullmatch(r'[jf][a-z0-9]+',which)
 j=(ROOT/'logs'/(which+'.job')).read_text().strip().split(';')[0];assert j.isdecimal()
 while True:
  _,r=poll(j)
  if len(r)==2 and not any(row[1] in ('RUNNING','CONFIGURING','PENDING','COMPLETING')for row in r):break
  time.sleep(9)
 return pull(which)
if __name__=='__main__':sys.exit(run(sys.argv[1]))
