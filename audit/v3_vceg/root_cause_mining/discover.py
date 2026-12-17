from common import *
rng=random.Random(370126)
selected=[]
used=set()
def take(j,kind,n,arms,test,focus=True):
 pool=list(pairs[j]);rng.shuffle(pool)
 if focus:pool.sort(key=lambda i:binC(i)!=1)
 ok=0
 for i in pool:
  if group[i] in used or not test(i):continue
  ks=[(j,t,a,i) for t,a in arms]
  if any(k not in data for k in ks) or view(ks[0])==view(ks[1]):continue
  if any(sum(len(z) for _,z in view(k))>60000 for k in ks):continue
  used.add(group[i]);selected.append([kind,*ks]);ok+=1
  if ok==n:break
 assert ok==n,(kind,ok)
def tr(aa):return [('TR',a) for a in aa]
def change(j,xx,yy):return lambda i:(live(j,'TR','N',i)>=9)==xx and (live(j,'TR','C',i)>=9)==yy
for i in [416,456,152]:
 take(new,'E_contrast',1,[('E','N'),('E','R' if i==416 else 'B')],lambda x:x==i)
take(new,'E_control',2,[('E','N'),('E','B')],lambda i:i in ids['e_indices'] and min(live(new,'E',a,i) for a in "NB")>=9,False)
take(new,'persistent_mid',3,tr("NC"),lambda i:max(live(new,'TR',a,i) for a in 'NBURC')<9 and binC(i)==1)
take(new,'persistent_zero',3,tr('NU'),lambda i:max(live(new,'TR',a,i) for a in 'NBURC')<9 and cold(i)==0)
take(old,'rescue_old',4,tr('NC'),change(old,0,1))
take(new,'rescue_new',2,tr('NC'),change(new,0,1),False)
take(new,'drop_new',3,tr('NC'),change(new,1,0))
take(old,'drop_old',2,tr('NC'),change(old,1,0))
for j in (old,new):
 take(j,'pass_control',2,tr('NC'),change(j,1,1),False)
take(fast,'fast',2,tr('NF'),lambda i: True,False)
take(hist,'historical_pair',2,[('E','N'),('TR','N')],lambda i:'transfer' in data[hist,'E','N',i] and not any(i in pairs[j] for j in (fast,old,new)))
assert len(selected)==30
# Paired items never assigned in initial order. Different primary readers for the two sides.
rng.shuffle(selected)
packs=[[] for _ in range(3)]
lookup={};queue=[]
for i,(kind,k,v) in enumerate(selected):
 if rng.random()<.5:k,v=v,k
 queue.extend([(i%3,k,kind),((i+1)%3,v,kind)])
rng.shuffle(queue)
for i,(p,k,s) in enumerate(queue):
 token='D%03d'%(i+1);lookup[token]=[link(k),s]
 packs[p].append((token,k))
for i,pk in enumerate(packs):
 assert len(pk)==20
 rng.shuffle(pk)
 printpacket('blind/discovery%d.json'%i,pk)
save('sealed/discovery_key.json',lookup)
print('packet character counts',[Path('blind/discovery%d.json'%i).stat().st_size for i in range(3)])
