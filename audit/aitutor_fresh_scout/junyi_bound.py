"""Exploratory achieved Y coverage vs recurrent Z coverage, using the same q2 sample.
Does not change estimates post hoc. Run from the folder containing J.db.
"""
from junyi_queue import d
d.execute("""create temp table hist as
with rp as (select u,c,t::date day1,n,p,(a>1 and not b)::int zi,row_number() over(partition by u,c,t::date order by n) nr
 from J join (select u,c,day1 from q where u%2=0 and day1<date '2019-02-01') times using(u,c) where t::date=day1 qualify nr<=2),
r as (select u,c,day1,(sum(zi)=2 and count(distinct p)=2)::int ri from rp group by all)
select c,(sum(ri)+0.2)/(count(*)+20) ir from r group by all""")
d.execute("""create temp table prep as
with t as (select *,z*diffp::int*coalesce(z2,0) ri,itemy*localy*err sy, itemz*localz*silent sz,coalesce(ir,0.01)*localz*silent sr from later left join hist using(c))
select *,percent_rank() over(partition by wk order by sy) py,percent_rank() over(partition by wk order by sz) pz,percent_rank() over(partition by wk order by sr) pr,percent_rank() over(partition by wk order by localz) pl from t""")
# Rank fusion weight grid. All lists fixed before computing post-hoc constrained maxima.
d.execute("""create temp table pol as with scores as (
 select u,c,day1,wk,yy,ri,mode,t.w,(20-t.w)*py+t.w*case mode when 'Z' then pz when 'L' then pl else pr end score
 from prep cross join range(0,21) t(w) cross join unnest(['Z','L','R']) m(mode)),
 tops as (select *,row_number() over(partition by wk,mode,w order by score desc,hash(u,c,day1)) rk, count(*) over(partition by wk,mode,w) nn from scores)
 select wk,mode,w,sum(yy) y,sum(ri) r,count(*) k from tops where rk<=floor(nn/10) group by all""")
print('Whole-week candidate pools: totals for K, Y, R, eligible rule counts and hindsight bound')
print(d.execute("""with a as (select wk,y b,r br from pol where mode='Z' and w=0),
q as (select wk,any_value(k) k, any_value(b) b,any_value(br) br, max(r) filter(y>=ceil(b*0.98)) ora, count(*) filter(y>=ceil(b*0.98)) n from pol join a using(wk) group by wk)
select count(*),sum(k),sum(b),sum(br),sum(ora),min(n),max(n),sum(ora-br)/sum(k) from q""").fetchone())
print('unconstrained single fixed rules: best R among those preserving 98% of total Y')
print(d.execute("""select mode,w,sum(y),sum(r) from pol group by all having sum(y)>=0.98*(select sum(y) from pol where mode='Z' and w=0) order by sum(r) desc limit 6""").fetchall())
