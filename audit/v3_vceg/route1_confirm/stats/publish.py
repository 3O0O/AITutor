"""Guarded local unblinding, following receipt.py, then render sources."""
import sys,os
from pathlib import Path
import subprocess,shutil
from unblind import W,lock,unblind,data,dump
from independent import check
from tables import tables
import json
def main():
 p=W/'results'
 lock('protocol/analysis.sha256');lock('protocol/ready.sha256')
 assert not(p/'decision.json').exists()
 unblind(p);check(p)
 dump(p/'ledger.json',data(W/'logs/ledger.json'))
 with (p/'tables.json').open('x')as f:json.dump(tables(p),f,ensure_ascii=False,indent=1,sort_keys=True)
 for script in ('fig5.py','verify5.py'):
  subprocess.run([sys.executable,'-B',script],cwd=W/'figures',check=True)
if __name__=='__main__':main()
