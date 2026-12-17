"""Exploratory Junyi audit. Python 3.9, DuckDB 1.4.5. Run in a fresh temporary folder
containing the three CSVs extracted from Junyi's 2018-19 release. Aggregate output only.
The scratch database contains hashed learner keys. Do not distribute it.
"""
import duckdb
db=duckdb.connect('J.db')
db.execute('set threads=5; set memory_limit="3GB"')
db.execute("""create or replace table J as
select hash(uuid) u, hash(ucid) c, hash(upid) p, strptime(left(timestamp_TW,19),'%Y-%m-%d %H:%M:%S') t, problem_number n, exercise_problem_repeat_session r, is_correct y, total_sec_taken s, total_attempt_cnt a, used_hint_cnt h, is_hint_used b, level l 
from read_csv_auto('Log_Problem.csv',types={'timestamp_TW':'VARCHAR'})
""")
print(db.execute('select count(*),count(distinct u),count(distinct c),count(distinct p),min(t),max(t), count(distinct minute(t)), avg(y::int) from J').fetchall())
print(db.execute('select y,b,a>1,count(*) from J group by all').fetchall())
print(db.execute('select count(*),count(distinct ucid),count(distinct content_pretty_name) from read_csv_auto(\'Info_Content.csv\')').fetchall())
print(db.execute("select count(*),count(distinct uuid) from read_csv_auto('Info_UserData.csv')").fetchall())
db.execute('''create or replace table B as
select u,c,t,count(*) n,sum((not y)::int) w,sum(b::int) h,sum((a>1 and not b)::int) e,avg(s) dur from J group by all''')
db.execute('''create or replace table D as select u,c,t::date d, min(t) t0,max(t) t1, sum(n) n,sum(w) w,sum(h) h,sum(e) e,sum(n*dur)/sum(n) dur,
arg_max(w/n,t) final, arg_min(w/n,t) initial, arg_min(h/n,t) hint0, arg_min(e/n,t) error0, arg_min(n,t) n0, arg_max(n,t) n1 from B group by all''')
db.execute('''create or replace table A as select *,lead(t0) over ord as t2,lead(initial) over ord as target,lead(hint0) over ord as hb,lead(error0) over ord as eb,lead(n0) over ord as n2,
count(*) over (partition by u,d) as ex from D window ord as (partition by u,c order by d)''')
# Check first item by unique minimum problem_number for every user, ucid, date.
db.execute("""create or replace temp table FI as
with q as (select u,c,t::date tt,min(n) mn, min(t) tmin,
arg_min(t,n) tf, arg_min((a>1 and not b)::int,n) z0, arg_min((not y)::int,n) y0,
arg_min(r,n) rn,max(n) mx, count(*) k,count(distinct n) nk
from J group by all)
select *,lag(mx) over (partition by u,c order by tt) prev from q""")
print('seq checks',db.execute('select count(*),sum(k!=nk),sum(tmin!=tf),sum(mn<=prev) from FI').fetchall())
for outcome in ['bucket','first']:
 print('Outcome',outcome)
 if outcome=='bucket':
  targets='(eb>0)::int z, (target>0)::int yz'
  filenames='where'
 else:
  targets='z0 z, y0 yz'
  filenames='join FI using (u,c) where FI.tt=t2::date and tmin=tf and mn>prev and k=nk and'
 for cond in ['h>0','w>0','h>0 and e>0','h>0 and e=0']:
  print(cond)
  db.execute(f"""create or replace temp table F as
  with f0 as (select u,c,t2::date tt, t2, t1::date d,
  {targets}, target ym,hb nh, eb zv,n2,
  w/n wr,e/n er,h/n hr, final, dur,n, (t2::date-t1::date) lag1,
  least(5,n) qn,least(2,h) qh,least(2,e) qe, floor(3*w/n) qw
  from A {filenames} t2-t1 between interval 24 hours and interval 30 days and {cond})
  select * from f0 qualify count(*) over(partition by u,tt)>=2""")
  print(db.execute("select count(*),count(distinct (u,tt)),count(distinct u),count(distinct c) from F").fetchone())
  db.execute("""create or replace temp table ref as select * from F where u%2=0 and tt<date '2019-02-01'""")
  db.execute("""create or replace temp table test as
  with p as (select c,(sum(z)+3)/(count(*)+20) ps,(sum(yz)+10)/(count(*)+20) py from ref group by all),
  g as (select qn,qh,qe,qw,(sum(z)+3)/(count(*)+20) gs,(sum(yz)+10)/(count(*)+20) gy from ref group by all)
  select F.*,coalesce(ps,0.15) s1,coalesce(py,0.5) s2,
  coalesce(gs,0.15) s3, coalesce(gy,0.5) s4, coalesce(ps,0.15)*coalesce(gs,0.15) s5,coalesce(py,0.5)*coalesce(gy,0.5) s6,
  coalesce(ps,0.15)*(0.1+er) s7
  from F left join p using(c) left join g using(qn,qh,qe,qw)
  where u%2=1 and tt>=date '2019-02-01'""")
  print(db.execute("select count(*),count(distinct (u,tt)),count(distinct u),count(distinct c) from test").fetchone())
  for src,fil in [('F','true'),('test','true'),('test','n2>=3')]:
   scores=['1','z','zv','wr','er','hr','final','dur','n','lag1']
   if src=='test':scores += ['s1','s2','s3','s4','s5','s6','s7']
   for col in scores:
    vals=db.execute(f"""with b as (select *,max({col}) over p m from {src} where {fil} window p as(partition by u,tt))
    select count(*),round(100*avg(zz),3),round(100*avg(yy),3),round(100*avg(r),3),round(avg(kk),2) from (select u,tt,avg(z) filter({col}=m) zz,avg(yz) filter({col}=m) yy,avg(zv) filter({col}=m) r,avg(n2) filter({col}=m) kk from b group by u,tt having count(*)>=2)""").fetchone()
    print(src,fil,col,vals)
  for rule in ['true','n2>=3','n2>=2','n2dense']:
   src = '(select * from test qualify min(n2) over (partition by u,tt)=max(n2) over (partition by u,tt))' if rule=='n2dense' else '(select * from test where '+rule+')'
   r=db.execute(f"""
   with b as (select *,max(s5) over p m5,max(s6) over p m6 from {src} window p as(partition by u,tt)),
   q as (select u,tt,avg(z) filter(s5=m5)-avg(z) filter(s6=m6) delta,
   avg(z) filter(s5=m5) z5,avg(z) filter(s6=m6) z6,avg(yz) filter(s5=m5) y5,avg(yz) filter(s6=m6) y6,avg((z=1 and nh=0)::int) filter(s5=m5) h5,avg((z=1 and nh=0)::int) filter(s6=m6) h6,
   max(z) zz from b group by u,tt having count(*)>=2),
   dat as (select u, sum(delta) d, count(*) n from q group by u),
   mu as (select count(*) ng, sum(d)/sum(n) av, sum(n) total from dat)
   select max(ng),max(total),avg(av),sqrt(sum((d-av*n)^2))/max(total),(select avg(z5) from q),(select avg(z6) from q),(select avg(y5) from q),(select avg(y6) from q),(select avg(h5) from q),(select avg(h6) from q),(select avg(zz) from q) from dat,mu""").fetchone()
   print("paired",cond,rule,r)
  if cond=='h>0':
   print(db.execute("""with b as (select *,max(s5) over p m5,max(s6) over p m6,count(*) over p k from test window p as(partition by u,tt)),
   h as (select *, substr(sha256(u::varchar || tt::varchar),1,12) grp from b where k=2)
   select grp,content_pretty_name, n, wr,hr,er,s5,s6,n2,z,yz,nh from h join read_csv_auto('Info_Content.csv') on hash(ucid)=c where grp in
   (select grp from h group by grp having count(*) filter(s5=m5 and s6<m6 and z=1 and nh=0)=1 and count(*) filter(s6=m6 and s5<m5 and z=0 and nh>0)=1 and min(n2)=max(n2) order by grp limit 2)
   order by grp,c""").fetchall())
