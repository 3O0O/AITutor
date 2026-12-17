# Isolated in-memory file and child mmap test. No real model.
import os,subprocess,sys
from pathlib import Path
import modelrun
q=Path.cwd()
os. environ['TMPDIR']=str(q/'temp')
Path(os. environ['TMPDIR']).mkdir()
d=q/'fake'
d.mkdir()
f=d/'model.safetensors'
f.write_bytes(b'file'*4000)
modelrun.WEIGHTS[str(f)]=modelrun.hashlib.sha256(f.read_bytes()).hexdigest()
mem,fds=modelrun.stage_memory(d,[f])
subprocess.run([sys.executable,'-IBS','-c',"import mmap,sys; o=open(sys.argv[1],'rb'); a=mmap.mmap(o.fileno(),0,access=mmap.ACCESS_READ); assert a[:]==b'file'*4000;print('OK mmap')",mem+'/'+f.name],check=True,pass_fds=fds)
