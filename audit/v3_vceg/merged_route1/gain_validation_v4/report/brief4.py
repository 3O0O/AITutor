"""Rebuild the five-page private brief on macOS using ReportLab 4.4.9."""
import json
from pathlib import Path
from reportlab.pdfgen.canvas import Canvas
from reportlab.lib.pagesizes import A4
from reportlab.lib.colors import HexColor
from reportlab.pdfbase import pdfmetrics as fm
from reportlab.pdfbase.ttfonts import TTFont
ROOT=Path(__file__).resolve().parents[1]
def read(name): return json.loads((ROOT/name).read_text())
for tag,file in [('N','STHeiti Light.ttc'),('B','STHeiti Medium.ttc'),('E','Supplemental/Arial.ttf'),('D','Supplemental/Arial Bold.ttf')]:
    fm.registerFont(TTFont(tag,'/System/Library/Fonts/'+file))
W,H=A4
dest=ROOT/'delivery'
dest.mkdir(exist_ok=True)
pdf=Canvas(str(dest/'secsa_多答对205次意味着什么.pdf'),pagesize=A4,invariant=1)
pdf.setTitle('多答对 205 次意味着什么？｜secsa 独立验证 04')
pdf.setAuthor('secsa')
navy='#102E43'; ink='#19384A'; muted='#465F6B'; green='#006D62'; orange='#AC451C'; line='#CEDBDE'; pale='#ECF5F3'; white='#FFFFFF'
def rect(x,y,w,h,color):
    pdf.setFillColor(HexColor(color));pdf.rect(x,H-y-h,w,h,stroke=0,fill=1)
def rule(x,y,r,z,color=line,width=.65):
    pdf.setStrokeColor(HexColor(color));pdf.setLineWidth(width);pdf.line(x,H-y,r,H-z)
def width(s,font,sz):return fm.stringWidth(s,font,sz)
def text(x,y,s,sz=11,f='N',c=ink,align='left',limit=None):
    if limit and width(s,f,sz)>limit:sz*=limit/width(s,f,sz)
    assert sz>=8.0 and y<=825,(s,sz,y)
    span=width(s,f,sz)
    assert (x+span<=561 if align=='left' else x-span>=33 if align=='right' else (x-span/2>=33 and x+span/2<=562)),(x,y,s,span)
    pdf.setFillColor(HexColor(c));pdf.setFont(f,sz)
    getattr(pdf,{'left':'drawString','right':'drawRightString','center':'drawCentredString'}[align])(x,H-y,s)
def para(y,s,x=43,w=509,sz=11.2,lead=18,c=ink,end=788):
    cur=''
    for ch in s+'\n':
        if ch=='\n' or (width(cur+ch,'N',sz)>w and ch not in '？。！）】，、'):
            assert y<end,(cur,y,end)
            text(x,y,cur,sz,'N',c)
            cur='';y+=lead
        if ch!='\n':cur+=ch
    return y
def start(i,tag,title,sub):
    rect(43,34,15,3,green)
    text(65,39,'SECSA     /     MEASUREMENT STUDY     •     04',9,'D',green)
    text(552,39,'16 DEC 2026     /     '+tag,9,'D',muted,'right')
    rule(43,54,552,54,navy,1.15)
    text(43,96,title,24.5,'B',navy,limit=510)
    text(43,123,sub,11,'N',muted,limit=508)
    rule(43,793,552,793)
    text(43,812,'secsa    /    教学增益独立验证      ·      固定存档与虚拟随机分配',9,'N',muted)
    text(552,812,f'0{i}   /   05',9,'D',green,'right')
def section(y,title):
    text(43,y,title,14.5,'B',navy)
def box(y,h,head,body):
    rect(43,y,509,h,pale);rect(43,y,3,h,green)
    text(58,y+23,head,12.5,'B',green,limit=475)
    para(y+45,body,58,471,10.9,17,end=y+h-6)
def table(y,heads,rows,stops,accent=(),rh=28):
    rect(43,y,509,25,navy)
    for j,(s,stop) in enumerate(zip(heads,stops)):
        text(stop,y+17,s,9.6,'B',white,'right' if j else 'left')
    y+=25
    for i,row in enumerate(rows):
        if i%2==0:rect(43,y,509,rh,'#F1F5F6')
        for j,(s,stop) in enumerate(zip(row,stops)):
            c=green if j in accent else ink
            f='D' if j in accent else 'E'
            text(stop,y+rh*.64,s,10.5,f if s.isascii() else ('B' if j in accent else 'N'),c,'right' if j else 'left',
                 stops[j]-stops[j-1]-9 if j>1 else None)
        y+=rh
    rule(43,y,552,y)
    return y
def end():pdf.showPage()
def pct(v):return f'{100*v:.2f}%'
def val(v):return ('+' if v>0 else '')+f'{v:.2f}'
a=read('paired_gate/results.json')['N_TR']
b=read('cluster_null/result.json')['panels']['all']['one']
d=read('allocation/results.json')['N_TR']
z=read('rerank/explanation.json')['by_level_locked_test']['A_minus_B']
t=read('paired_gate/three.json')
assert a['N_first']['y_hits']-a['N_first']['x_hits']==205
assert a['N_first']['fixed']==29 and a['N_first']['accepted']==162
assert abs(203/2592*100-a['N_first']['forced_pp'])<1e-10
sand='#FFF2E8'
copper='#B14D26'
def note(y,s):return para(y,s,sz=9.6,lead=15.5,c=muted,end=787)
def body(y,s):return para(y,s,sz=11.2,lead=18.5)
def dot(x,y,r,color):
    pdf.setFillColor(HexColor(color));pdf.circle(x,H-y,r,fill=1,stroke=0)
def finish(msg):
    rule(43,735,552,735)
    note(755,msg)
    end()
start(1,'SELECTION','多答对 205 次，意味着教得更好吗？','从同一道题的两段模拟课堂出发，复查哪些差异能帮助我们区分两组。')
body(157,'336 道题各有两段课堂，每段之后都做了 16 次迁移测验。假设只挑对照组答对不超过 12 次的题，留下 162 道。另一组共答对 792 次，对照组答对 587 次，看起来领先了 7.91 个百分点。')
rect(43,217,509,130,'#F1F5F6')
text(59,241,'把 205 次净增按筛题规则拆开',12,'B',navy)
text(59,285,'203',32,'D',orange)
text(134,282,'次来自交换后会落选的 29 题',12,'B',orange)
text(536,283,'其余 133 题净增 2 次',10.5,'B',green,'right')
rect(59,299,477,12,green);rect(59,299,477*203/205,12,copper)
text(59,331,'固定每题的两份分数和入选名单后，橙色部分只有一个可能的方向。',10,'N',muted)
section(382,'第 17 题说明了为什么')
body(406,'两段课堂各有 16 次测验，一段答对 5 次，另一段答对 14 次。给它们随机贴上两个标签。')
table(430,['标签放法','对照组命中','另一组命中','净增','是否入选'],
 [('第一种','5 / 16','14 / 16','+9','入选'),('交换标签后','14 / 16','5 / 16','−9','落选')],[54,241,353,430,540],accent=(4,),rh=27)
body(536,'只要得知这题入选，就知道低分那段一定在对照组。即使两段课堂靠抛硬币决定归组，这题在入选后也必然贡献 9 次净增。把筛选方向倒过来，另一份名单同样显示新的一方领先 149 次。')
box(604,105,'给定这份名单，能改变比较结果的只剩 82 题。','133 题中有 51 题平分。其余 82 题合计只差 2 次。在这个随机分配对照中，出现至少这么大差值的单侧概率为 0.489。不能从原始差值断定哪段教学更好。')
finish('资料来自独立工作区的历史 TR 与现场 N 迁移命中记录。门槛与随机标签是本次人为设置的压力测试。没有证据表明原始课堂被随机分配，或实际论文采用了这种筛法。详见 paired_gate。')

start(2,'RANDOMIZATION','16 次测验共享一段课堂','同一段课堂之后多答几次，可以更精确地测这段课堂，无法替代多次独立的教学经历。')
section(166,'随机贴标签后，有多大概率误判一方更好？')
body(193,'固定每题的两段课堂，抛一次公平硬币决定哪段属于甲，另一段属于乙。甲乙标签本身没有优势。希望单侧检验把误报率控制在 5% 以内。')
text(43,252,'不复用对照分数筛题',11.4,'B',navy)
text(452,252,'拆开测验',10,'B',orange,'right');text(550,252,'整段交换',10,'B',green,'right')
rule(43,263,552,263)
for j,(s,u,v) in enumerate([('全部 336 题',b['item_naive_size'],b['item_size']),('另用冷测筛出的 182 题',t['cold']['N_TR']['split'],t['cold']['N_TR']['whole'])]):
    y=291+j*54
    text(43,y+4,s,11,'N')
    for h,r,color in [(-9,u,copper),(3,v,green)]:
        rect(195,y+h,181,8,'#EDF1F2');rect(195,y+h,181*r/.25,8,color)
    rule(195+181*.2,y-13,195+181*.2,y+14,navy,.9)
    text(452,y+4,pct(u),12.5,'D',orange,'right');text(550,y+4,pct(v),12.5,'D',green,'right')
note(386,'竖线为 5%。若改成每六题共用一次抛硬币，拆开作答的误报率为 23.83%，按六题整批交换为 4.77%。')
section(436,'如果还用对照组低分筛题，就要同时保留这条规则')
rows=[]
for name,key in [('把每次作答拆开','answer'),('把整段课堂一起交换','pair')]:
    v=a['marginal']['tests']
    rows.append((name,pct(v[key]['mean']),pct(v[key+'_screen']['mean'])))
table(456,['随机化时如何分配','忽略低分筛选','保留低分筛选'],rows,[54,367,540],rh=29)
note(562,'在 336 对课堂中，每次都以对照组答对不超过 12 次为准重新筛选。表中为 4,096 份随机名单的平均误报率，每份名单内枚举全部合规方向。各格模拟标准误不超过 0.06 个百分点。')
box(614,98,'最简单的核对办法','在本例固定入选名单后，只留下两段都答对不超过 12 次的题，再按题整对交换，得到完全相同的尾概率。若只能拿到入选名单，就无法推断落选题上的教学收益。')
finish('这些概率仅描述指定的虚拟实验。四格中的极端值取决于筛选强度和分数差异。若只保留 316 面板原名单，四格分别为 73.32%、62.19%、33.93%、4.53%。')

start(3,'DESIGN','同样测 16 次，怎样分配？','先把两段存档的平均正确率设为参照，比较三种抽法估得有多准。')
section(167,'逐题均方根误差，越短越好')
note(192,'每题共 32 条已有作答，分属两段课堂。每次抽取 16 条，不放回。误差以正确率百分点表示。')
for j,(name,r,c) in enumerate([('随机挑一段，取完 16 次',d['without_replacement']['one16_rmse_pp'],copper),
  ('合并两段，任取 16 次',d['posthoc_pool']['rmse_pp'],'#688694'),
  ('两段各取 8 次',d['without_replacement']['two8_rmse_pp'],green)]):
    y=230+j*48
    text(43,y+10,name,11.3,'N',ink)
    rect(202,y,272,12,'#EDF2F2');rect(202,y,272*r/12,12,c)
    text(543,y+11,f'{r:.2f}',15,'D',c,'right')
rule(43,364,552,364)
body(392,'在这 336 道题上，从只用一段改为两段各取 8 次，逐题均方误差降低 83.38%。两段都已可用时，均匀分配相对混合随机抽取再降低 13.93%。大部分差异来自能否看到第二段课堂。')
section(476,'生成第二段课堂也要花时间')
body(501,'上图的目标就是两段存档的平均值，因此会偏向能看到两段的方案。要给新实验分预算，还得知道重新生成课堂能带来多少新的变化，以及生成一段课堂相当于做几次测验。')
table(566,['假设可在新课堂重现的变异比例','25%','50%','100%'],
      [('每段测 8 次更合算时，课堂成本需低于','10.03 次','20.06 次','40.13 次')],[53,368,452,540],rh=30)
body(651,'例如，一段课堂耗时相当于做 16 次测验。若只有四分之一的课堂间变异会重现，模型建议每段测 16 次。若有一半会重现，模型建议每段测 8 次。实际成本和重现比例都还需要实测。')
finish('上图对固定记录精确积分。下表假定新课堂独立生成，给定课堂后各次测验独立，并忽略批处理与取整开销。尚未测得 GPU 节省量。详见 allocation。')
start(4,'VALIDATION','换一种评分，会选中不同的策略吗？','把公开的数学作答两两配对，比较 19 种评分器各自选出的答案。每次都只从两份答案中挑一份。')
section(164,'70B 的两个第一名不同，差距仍小')
body(190,'先用 192 题分别选出第一名，再看余下 308 题。Llama 70B 两次都由 GPM 拿到更高正确率，按 EduardoRL 式（4）则都选 QwenPRM 的最小步骤分。该式对正向增益按剩余提升空间归一化。8B 上两个标准选出同一个第一名。')
table(251,['70B 验证集','GPM','QwenPRM 最小分','前者减后者及 95% 区间'],
      [('原始正确率','79.08%','78.69%','+0.40 [−0.24, +1.04]'),('式（4）期望分','17.94','18.17','−0.24 [−1.69, +1.22]')],[54,217,352,540],rh=26)
note(350,'原始差用百分点，式（4）差用分。补充的按题重抽区间均跨零。在发现集另外锁定的两对候选中，没有一对在验证集达到预定的实质反向条件。')
section(408,'同一对 8B 策略，重复评估次数会改变分差')
note(432,'横轴为前后各评估几次。纵轴为策略 A 减 B 的式（4）期望分差，短竖线为按题重抽的 95% 区间。')
ym=lambda v:542-v*23
for v in [-3,0,3]:
    rule(93,ym(v),539,ym(v),navy if not v else line,.85 if not v else .5)
    text(78,ym(v)+3,str(v),9,'E',muted,'right')
for j,k in enumerate(['4','8','16','32']):
    x=136+j*119
    v,lo,hi=z[k]
    color=green if v>0 else copper
    rule(x,ym(lo),x,ym(hi),'#81A3A3',1.2)
    for h in [lo,hi]:rule(x-5,ym(h),x+5,ym(h),'#81A3A3',1.2)
    dot(x,ym(v),4.6,color)
    text(x+10,ym(v)-5 if v>0 else ym(v)+9,val(v),11,'D',color)
    text(x,636,k+' 次',10,'N',muted,'center')
body(673,'原始正确率差始终为 +1.49 个百分点。评估从 4 次增至 32 次，分差向 B 移动了 2.16 分。补充的配对区间为 [0.89, 3.47]。点估计过零，尚不能认定新题上两端会稳定给出相反结论。')
finish('公开作答来自 HazyResearch 的两档 Llama 3.1，每题 100 条。8B 两种策略各按难度选用不同评分器。所有计算均为固定存档上的选答回放，没有真实教学。策略定义和不足见 rerank。')

start(5,'DECISION','下一轮先验证课堂能否独立重现','优先验证教学评价的可信度。现有证据不足以启动新导师训练，也不足以宣布导师排名被颠倒。')
section(166,'对上一版联合检验的修订')
body(194,'此前将筛题、前测、后测三组作答合用，需要同题的各个作答位置都可以交换。新压力测试只让三份完整课堂随机互换角色，保留筛题组答对不超过 12 次的条件。')
table(254,['筛题名单取自 N','入选题数','拆开 48 个位置','整段交换'],[
    ('N、TR、C',str(t['N_TR_C']['N']['accepted']),pct(t['N_TR_C']['N']['B_split']),pct(t['N_TR_C']['N']['B_whole'])),
    ('N、F、G',str(t['N_F_G']['N']['accepted']),pct(t['N_F_G']['N']['B_split']),pct(t['N_F_G']['N']['B_whole']))],
    [55,259,417,540],accent=(3,),rh=27)
note(354,'表内均为随机标签下单侧 5% 检验的误报率，统计量为候选组总命中。第二组恰好两法临界值一致。三份记录都来自课堂，实际无教学前测一般不能与教学后测互换。')
section(413,'新实验采用哪一套标准')
for j,(head,detail) in enumerate([
  ('独立筛题','只用预先留出的冷测决定题单。用另一批独立前测报告原始正确率变化。'),
  ('重新生成课堂','同一前缀独立续写多次，记录每次教学和测验成本。按实际随机分配单位进行分析。'),
  ('把联合估计放在补充分析','同一基线模型下，Llama 四组的估计方差约降 22%。若筛题相对前测的答对优势比为 0.8，误差反而可能增大。')]):
    y=[445,504,566][j]
    text(43,y,'0'+str(j+1),11,'D',green)
    text(73,y,head,12,'B',navy)
    para(y+20,detail,x=73,w=475,sz=10.6,lead=16,end=y+57)
box(631,89,'独立 Qwen2.5-7B-Instruct 重测仍待运行','已锁定 192 道题，计划每题独立做两组各 16 次的无教学重测。当前完成 0 / 6,144 次。本轮没有提交 GPU 作业，公开作答和存档分析均不计作独立重测。')
finish('复核包中的 paired_gate、cluster_null、size_only、allocation、estimate 和 rerank 分别提供设计、代码、结果和边界。整组交换与条件估计均有统计学先例，本文只报告针对本项目的验证。')
pdf.save()
