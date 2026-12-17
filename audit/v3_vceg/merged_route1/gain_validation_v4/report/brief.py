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
pdf=Canvas(str(dest/'secsa_没有教学也会检出进步吗.pdf'),pagesize=A4,invariant=1)
pdf.setTitle('没有教学，为什么也会检出进步？｜secsa 独立验证 03')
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
    text(65,39,'SECSA     /     MEASUREMENT STUDY     •     03',9,'D',green)
    text(552,39,'16 DEC 2026     /     '+tag,9,'D',muted,'right')
    rule(43,54,552,54,navy,1.15)
    text(43,96,title,24.5,'B',navy,limit=510)
    text(43,123,sub,11,'N',muted,limit=508)
    rule(43,793,552,793)
    text(43,812,'secsa    /    教学增益独立验证      ·      公开数据复核与条件重排',9,'N',muted)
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
a=read('replication/decisions.json')['models']
b=read('selection/stress.json')['panels']
z=read('replication/result.json')['panels']
names=['reuse_ignore_screen','reuse_condition_screen','separate']
rows=[(k,[v[n]['rate'] for n in names]) for k,v in [
    ('Llama 8B',a['8']['stress']),('Llama 70B',a['70']['stress']),
    ('官方 Llama 测试',b['Llama_test']['rejection']),('历史 Qwen 测试',b['Qwen_history']['rejection']),
    ('官方 Llama 训练子集',b['Llama_train_494']['rejection'])]]
start(1,'FINDING','没有教学，为什么也会检出进步？','同一批作答，先凭低分挑题，再用这次低分当起点，就可能把自然波动当成进步。')
box(146,91,'先把筛题和前测分开。只有旧记录可用时，在检验中还原筛题条件。','在五组无教学重排中，直接检验正确率变化，忽略筛选时有 13.78% 至 31.71% 报告进步。纳入筛选条件后降至 4.28% 至 4.74%，与另留一组前测的结果接近。')
section(270,'无教学时，有多少次检验报告了进步？')
text(43,291,'每行随机重排 10,000 次。检验原始正确率差，单侧显著性水平为 5%。',10,'N',muted)
text(43,324,'数据与抽样方案',10,'B',ink)
for x,title,col in [(361,'忽略筛选',orange),(455,'保留筛选条件',green),(548,'另留前测',muted)]:
    text(x,324,title,10,'B',col,'right')
rule(43,332,552,332)
for j,(label,vals) in enumerate(rows):
    y=[372,406,474,508,542][j]
    if j in (0,2):
        text(43,y-21,'MATH-500   /   192 题，筛题时答对不超过 12/16，前后各 16 次' if not j else 'EduardoRL 题对   /   494 对，双门槛，前后各 4 次',9.2,'B',muted)
    text(43,y+2,label,10.3,'B',ink)
    rect(155,y-6,151,8,'#EDF1F3');rect(155,y-6,151*vals[0]/.35,8,'#CB6131')
    rule(155+151/7,y-10,155+151/7,y+6,navy,1.05)
    for x,v,col in zip([361,455,548],vals,[orange,green,muted]):text(x,y+2,pct(v),11.2,'D',col,'right')
rule(43,560,552,560)
para(578,'橙条表示忽略筛选时的误报率，短竖线标记 5%。每格模拟标准误约 0.20 至 0.47 个百分点。每行三种检验共用入选题和后测。不同记录有题目交集，不能相加当作独立重复。',sz=9.5,lead=15,c=muted,end=618)
section(641,'这会改变一次具体判断')
para(665,'8B 第一段入选 129 题，用筛题成绩做前测，后测高出 2.47 个百分点。\n忽略筛选时，单侧 p = 0.034。只保留符合筛题条件的分组，p = 0.217。\n观察到的分差完全相同。考虑筛选后，证据不足以认定有进步。',end=718)
para(733,'这些比例只适用于本次设计的随机重排。没有新生成学生作答，没有检验真实教师排名，也不知道原研究是否复用了筛题作答。不能据此估算原论文的误报率。',sz=10.4,lead=16,c=muted)
end()
start(2,'MECHANISM','五道题都涨分，为什么还不能说有进步？','假设五道题相互独立，每题都有下表中的两种分法。筛题规则会排除其中一种。')
section(164,'每道题都有两种看似对等的分法')
para(189,'假设原题筛选答对 4/8。迁移题有 4 次专供筛选，答对 3 次。其余用于计分的 8 次一共答对 7 次，分成 4 次前测和 4 次后测。前测同时用于筛题。',end=235)
para(239,'入选要求是迁移题筛选最多答对 6/8，且与原题相差不超过 3/8。',sz=11.2)
table(258,['前测','后测','迁移筛选合计','与原题差距','能否入选'],[['3 / 4','4 / 4','6 / 8','2 / 8','能'],['4 / 4','3 / 4','7 / 8','3 / 8','不能']],[54,205,330,450,540],(4,),31)
rect(43,371,245,97,'#FDF1E9');rect(297,371,255,97,pale)
for x,lab,p,desc,col in [(56,'忽略筛选','p = 0.03125','五题都上升的概率为 (1/2) 的五次方。',orange),(310,'已知五题全部入选','p = 1','筛选已经排除了全部下降方向。',green)]:
    text(x,394,lab,10.5,'B',col);text(x,427,p,20,'D',col);text(x,451,desc,9.5,'N',ink,limit=221)
section(506,'在实际记录中怎样算')
for j,(head,body) in enumerate([
    ('固定总数','固定每题前后测合计答对的次数。假设无教学时两组可交换，列出前测可能答对的次数，数出对应的分组方式。'),
    ('保留筛选','如果前测参与筛题，就让每种分组重新过一遍同样的门槛。删去无法入选的分组，按剩余分组数重算概率。'),
    ('汇总证据','按题独立重分，合并前测总命中数的概率分布。前测总命中不高于观测值的概率，就是检验正向变化的单侧 p 值。')]):
    y=537+55*j
    text(43,y,head,11.2,'B',green);para(y,body,116,433,10.7,17,end=y+42)
box(700,76,'校准只改变检验的参照分布','它不会自动修正观察到的正确率差。若入选后只有一种可能方向，这道题已经无法提供比较证据。若还有未记录的择优或删题步骤，现有校准也可能不适用。')
end()
start(3,'SCORING','即使不筛题，增益分数也可能偏高','第二个问题来自计分公式。前后测互换仍保留的部分，无法告诉我们进步的方向。')
section(163,'同一道题只差一次答对，得分绝对值相差十六倍')
para(187,'EduardoRL 式（4）把上升幅度除以剩余进步空间，下降时直接使用正确率差。下表将得分乘以 100。正反均分指同一对作答交换先后次序后，两种得分的平均。',end=234)
table(235,['前测命中','后测命中','正确率变化','式（4）得分'],[
    ['15 / 16','16 / 16','+6.25 个百分点','+100.00'],
    ['16 / 16','15 / 16','−6.25 个百分点','−6.25'],
    ['两种顺序平均','—','0 个百分点','+46.875']],[54,244,401,540],(3,),27)
section(374,'10 万份公开作答中，未插入任何教学')
para(397,'Llama 3.1 Instruct 两种规模各有 500 题，每题 100 份作答。沿用事先锁定的 192 题，各取两个不重叠的 16+16 区段，先在同题内平均。完整题库作为敏感性检查。',end=438)
t=[]
for key,tag in [('8B_192','8B  /  192'),('70B_192','70B  /  192'),('8B_500','8B  /  500'),('70B_500','70B  /  500')]:
    q=z[key]['paired']
    mid,lo,hi=q['sym']
    t.append([tag,val(q['raw_pp'][0]),val(q['G'][0]),val(q['reverse'][0]),f'{mid:.2f}  [{lo:.2f}, {hi:.2f}]'])
table(442,['学生 / 题数','原差（百分点）','正向分','反向分','正反均分与 95% 区间'],t,[54,234,307,376,540],(4,),24)
para(582,'区间按题重抽 20,000 次。70B 的 192 题第二段少答对 40 次，原差为 −1.30 个百分点，双侧 p = 0.0256。完整 500 题同段原差为 +0.04。存档顺序不保证随机独立，未调整多重检查。',sz=9.8,lead=15,c=muted,end=632)
section(657,'判分差异能否解释这一现象？')
para(681,'有些回答提取出的答案相同，发布标签却不同。在 192 题中，允许每一组冲突统一判对或判错，取正反均分最低的组合，8B 仍有 7.66 分，70B 仍有 6.15 分。',end=726)
para(739,'这项检查只覆盖一种修正。若专门翻转最能影响得分的单条标签，70B 的 12,288 个计分位中只需改 56 个就能将均分压到 2 分以内。实际误判数未知。',sz=10.3,lead=16,c=muted)
end()
start(4,'JOINT TEST','同样 48 次作答，能否更容易检出进步？','保留独立前测来估计涨幅。检验时，把筛题信息也用上，同时考虑哪些题能入选。')
section(162,'每题仍然只答三组，每组 16 次')
for j,(h,body) in enumerate([('筛题 S','答对不超过 12 次才入选。'),('前测 A','单独留出，不参与选题。'),('后测 B','与前测相比，估计涨幅。')]):
    x=43+174*j
    rect(x,178,161,59,pale if not j else '#F1F5F6')
    text(x+10,200,h,12,'B',green if not j else navy)
    text(x+10,221,body,10,'N',ink,limit=143)
para(264,'只比较 A 和 B 时，筛题成绩不再参与检验。联合检验固定每题三组合计答对的次数，枚举所有能入选的分法，计算后测总命中数达到或超过观测值的概率。',end=314)
section(332,'给定同一进步信号，四组检出率都更高')
para(355,'设后测答对的优势比为 1.25。原本答对概率为 50% 的题，设定后约为 55.56%。\n下表前三列数字反映检出能力，最后一列给出无进步信号时的误报概率。',end=398)
joint=read('replication/joint.json')
power=read('replication/power.json')['models']
rr=[]
for m,w in [('8','1'),('8','2'),('70','1'),('70','2')]:
    info=joint[m][w]
    held=power[m][w]['ratios']['1.25']['separate']['rate']
    pooled=info['rates']['1.25']
    rr.append([f'{m}B  /  第 {w} 段',pct(held),pct(pooled),f'+{100*(pooled-held):.2f}',pct(info['rates']['1.0'])])
table(399,['模型与分段','仅留出前测','联合检验','增加（百分点）','无信号时联合误报'],rr,[54,230,310,418,540],(2,),27)
para(551,'留出检出率来自每格 2,000 次模拟，标准误为 0.66 至 1.12 个百分点。联合检验用整数枚举，采用单侧 5% 的非随机拒绝规则。两者使用相同的入选题和逐题总命中数。',sz=9.8,lead=15,c=muted,end=598)
box(603,93,'把这项结果作为候选方法，留待独立验证','这是看到前面结果后提出的分析。计算假设各题独立、同题筛题与前测的答对概率相同，后测优势比在题目间相同。若筛题使用不同提示或判分器，优先单用留出的前测做检验。')
para(724,'四段原始存档的联合单侧 p 值依次为 0.126、0.575、0.233、0.807，没有一段达到 5% 阈值。完整的四档信号结果、推导和使用条件见复算包中的 replication/JOINT.md。',sz=10.4,lead=16,c=muted)
end()
start(5,'DECISION','现在能改变哪些实验做法？','先用无教学对照检查误报率，再用真实教学记录检验教师排名是否可靠。')
section(163,'新实验优先单独留出前测')
para(187,'筛题、前测、后测分开取样，原始正确率差作为主读数，同时报告筛题门槛、分组大小和无教学对照。若目标是平均答对概率变化，原始差的单位最直观。',end=242)
para(244,'旧记录若必须复用，保存每题筛选、计分的重叠位置与命中数。工具可按门槛重算单侧和双侧概率。若筛选过程不完整，或样本之间存在未建模依赖，应保留不确定性。',end=293)
box(295,94,'缺少独立前测时，校准复用仍可能漏报','70B 两段模拟中，设后测答对的优势比为 1.5。只用筛题和后测这两组做校准，检出率为 88.30% 和 84.95%，分别比用独立前测低 3.50 和 3.85 个百分点。该比较未优化各组的作答次数。')
section(423,'回到原论文，哪些数字能复算？')
para(447,'官方训练集有 9,876 个有效题对。将迁移题的 16 次前测随机平分，式（4）期望为 2.76 分。按附录 E.1 的两项难度条件复筛，保留 9,268 对，期望降为 2.08 分。计算未使用真实后测。',end=500)
para(504,'按附录 E.2 文字，训练集和测试集分别剩 5,943 和 307 对。若只剔除两侧同为零或两侧都超过 90% 的题对，得到 8,238 和 433 对，吻合表 5 的题数。训练集 12 项汇总均吻合，测试集有一项范围差异。无法据此确定作者实际代码。',end=570)
section(596,'证据边界与复查入口')
para(619,'当前环境拒绝访问 CLUSTER 的 SSH 控制连接。独立 Qwen2.5-7B 计划仍为 0 / 6,144，未提交 GPU 作业。此轮没有验证真实教师排名，也没有测试含效率衰减和质量门控的完整奖励。',end=673)
para(678,'复算包内 replay_v3.py 可离线检查结果。replication 目录内的 decision.py 和 joint.py 分别适用于两组和三组计数。每种方案均已保留逐题输入和模拟所用的随机种子。',sz=10.3,lead=16,c=muted,end=735)
links=[('EduardoRL 原文与附录','https://arxiv.org/pdf/2610.06446'),('官方数据集','https://huggingface.co/datasets/dmacjam/eduardoRL-transfer-dataset'),('Llama 8B 作答','https://huggingface.co/datasets/hazyresearch/MATH500_with_Llama_3.1_8B_Instruct_v1'),('Llama 70B 作答','https://huggingface.co/datasets/hazyresearch/MATH500_with_Llama_3.1_70B_Instruct_v1'),('MATH-500','https://huggingface.co/datasets/HuggingFaceH4/MATH-500')]
for x,(lab,url) in zip([43,181,275,379,493],links):
    length=width(lab,'B',9.3)
    text(x,761,lab,9.3,'B',green)
    rule(x,765,x+length,765,green,.45)
    pdf.linkURL(url,(x,H-768,x+length,H-747),relative=0,thickness=0)
end()
pdf.save()
