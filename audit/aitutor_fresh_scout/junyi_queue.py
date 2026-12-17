"""Read J.db created by junyi_probe.py, duckdb==1.4.5. Exploratory.
First item per return, group by (exercise, week) only for scoring. No model fitting.
"""
import duckdb
d=duckdb.connect("J.db",read_only=True)
d.execute("set threads=4;set memory_limit='3GB'")
d.execute("""create temp table q as
with p as (select u,c,t::date day1, arg_min((a>1 and not b)::int,n) z, arg_min((not y)::int,n) yy, arg_min(b::int,n) hh, count(*)=count(distinct n) good from J group by all),
v as (select u,d as day1, sum(n) nt,sum(w) wt,sum(e) et from D group by all),
past as (select u,day1,sum(nt) over win np,sum(wt) over win wp,sum(et) over win ep from v
window win as(partition by u order by day1 rows between unbounded preceding and 1 preceding))
select u,c,day1,z,yy,hh,np,wp,ep,w,n,e,h,t2, date_trunc('week',day1) wk
from (select *, t2::date day1 from A where h>0 and t2-t1 between interval 24 hours and interval 30 days) a0 join p using(u,c,day1) join past using(u,day1) where good""")
d.execute("""create temp table sc as
with ref as (select c,(sum(z)+2)/(count(*)+20) pc,(sum(yy)+8)/(count(*)+20) pw
from q where u%2=0 and day1<date '2019-02-01' group by c)
select q.*,coalesce(pc,0.1) itemz, coalesce(pw,0.4) itemy, (wp+4)/(np+10) err,
(ep+1)/(np+10) silent,(ep+1)/(wp+4) pref,(e+1)/(n+10) localz,(w+4)/(n+10) localy
from q left join ref using(c) where u%2=1 and day1>=date '2019-02-01'""")
print(d.execute('select count(*),count(distinct u),count(distinct c),avg(z),avg(yy),avg(hh) from sc').fetchone())
for group in ['wk','wk,c']:
 d.execute(f"""create or replace temp table q1 as select *,count(*) over(partition by {group}) nn from sc qualify nn>=10""")
 print(group,d.execute('select count(*),count(distinct u),count(distinct c),avg(z),avg(yy),avg(hh) from q1').fetchone())
 for val in ['err','pref','silent','localz','itemy','itemz','itemy*localy*err','itemz*localz*silent','itemz*silent','itemy*localy*err*pref','sqrt(itemy*localy*err)*pref','z']:
  sql=f"""with r as (select *,row_number() over(partition by {group} order by {val} desc,hash(u,c,day1)) rk from q1)
  select count(*),round(avg(z),5),round(avg(yy),5),round(avg(hh),5),count(distinct u) from r where rk<=floor(nn/10)"""
  print(val,d.execute(sql).fetchone())
# Follow-on outcomes are hidden from all scoring rules. Only observed later same-day questions.
d.execute("""create temp table later as with firsttwo as
(select j.u,j.c,j.t::date day1,j.y,j.b,j.a,j.p,row_number() over(partition by j.u,j.c,j.t::date order by j.n) nr
 from J j join sc on j.u=sc.u and j.c=sc.c and j.t::date=sc.day1 qualify nr<=2),
b as (select u,c,day1,max((not y)::int) filter(nr=2) y2,max((a>1 and not b)::int) filter(nr=2) z2,
count(distinct p)=2 diffp from firsttwo group by all)
select * from sc join b using(u,c,day1)""")
print('z,yy,hh,n,n2,distinct_pid_n2,P(Y2|diff),P(Z2|diff)')
print(d.execute('select z,yy,hh,count(*),count(y2),sum(diffp),avg(y2) filter(diffp),avg(z2) filter(diffp) from later group by all order by 1,2,3').fetchall())
for score in ['itemy*localy*err','itemz*localz*silent','localz','itemz*localz*err','itemz*localz*pref']:
 print('Later event, differ from first item. Unobserved seconds count as no documented event.',score,d.execute(f"""with s as (
 select *,row_number() over(partition by wk order by {score} desc,hash(u,c,day1)) rk,count(*) over(partition by wk) nn from later)
 select count(*), sum(z),sum(z*diffp::int*coalesce(y2,0)),sum(z*diffp::int*coalesce(z2,0)),sum(diffp),sum(yy),sum(hh) from s where rk<=floor(nn/10)""").fetchone())
# Capacity frontier under competition with prompt-using cases, no learned weights.
print('week, within exercise/week: score, k, Z, Y, H, both Z on different items, Z then Y on different items')
for group in ['wk','wk,c']:
 for val in ['itemy*localy*err','itemz*localz*silent','localz','itemy*localy*err*pref','itemy*localy*err*localz','itemy*localy*err*sqrt(localz)','itemy*localy*err*sqrt(localz*itemz*silent)','itemy*localy*err*itemz*localz*silent','z*diffp::int*coalesce(z2,0)']:
  print(group,val,d.execute(f"""with s as (
  select *,row_number() over(partition by {group} order by {val} desc,hash(u,c,day1)) rk,count(*) over(partition by {group}) nn from later)
  select count(*),sum(z),sum(yy),sum(hh),sum(z*diffp::int*coalesce(z2,0)),sum(z*diffp::int*coalesce(y2,0)) from s where rk<=floor(nn/10)""").fetchone())
