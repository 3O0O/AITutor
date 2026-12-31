"""Compile paired, verified measurements. Extrapolations are scenarios, not observed wall times."""
import json
from collections import Counter, defaultdict
from statistics import median
from inspect_eye_v7 import read
from gate3_benchmark import REPORT
from verify_sweep_v7 import profiles
from protocol_v7 import MAIN, CORE, ABLATION, THINK
from telemetry_v7 import metrics

NAMES={'qwen':'Qwen 0','replica/qwen':'Qwen 1','edu':'Eduardo 1','llama':'Llama 0'}
def fmt(x,scale=1):
    return '—' if x is None else f'{x*scale:.2f}'

def points():
    result=defaultdict(list)
    verification=json.loads((REPORT/'sweep_verification.json').read_text())
    for series,role,n,path in profiles():
        r=json.loads((path/'summary.json').read_text())
        assert r['seqs']==n and r['service']==role
        review=verification['points'][f'{series}_{n}']
        for k in ('physical_calls','logical_calls','physical_tokens','logical_tokens'):
            assert review[k]==r[k]
        r['telemetry_errors']=r.pop('failures')
        r.update(review)
        result[series].append(r)
    for series,rows in result.items():
        assert len({r['workload'] for r in rows})==1
    assert result['qwen'][0]['workload']==result['replica/qwen'][0]['workload']
    return result

def issues(x,strict=True):
    flags=[]
    if x['prompt_ids_equal']!=x['physical_calls']:
        flags.append('输入不一致')
    if x['counter_resets'] or x.get('telemetry_errors') or x['cache_details']!=x['physical_calls'] or any(
            x.get(metric) is None for metric in ('gpu_util_pct_mean','prefill_tps','kv_max','mean_ttft_s')):
        flags.append('指标缺失')
    for key,label in [('preemptions','抢占'),('retries','网络重试'),('server_request_delta','请求差'),
                      ('server_prompt_delta','输入差'),('server_decode_delta','输出差')]:
        if x.get(key)!=0:
            flags.append(label)
    if strict:
        for key,label in [('length','截断'),('malformed_json','JSON 错误'),('rejected_by_controller','控制器拒绝')]:
            if x[key]:
                flags.append(label)
        if x['invalid']>x['length']:
            flags.append('其他无效输出')
    return flags

def select(data,strict=True):
    clean=[r for r in data if not issues(r,strict)]
    if not clean:
        return None
    fastest=min(r['elapsed_s'] for r in clean)
    return min((r for r in clean if r['elapsed_s']<=1.05*fastest),key=lambda r:r['seqs'])

def projection():
    """Weight each method by the locked matrix. One A sample per method is only a stress test."""
    physical,logical,_=read()
    cells=defaultdict(Counter)
    for x in logical:
        r=physical[x['key']]
        cell=(x['track'],x['policy'],x['family'])
        if x['role']=='post_test':
            continue
        if x['role']=='student':
            if not x['turn']:
                continue
            category='reply'
        else:
            category='draft' if x['role']=='draft' else 'analyzer'
        cells[cell][category]+=r['usage']['completion_tokens']
    demand=Counter()
    for method in CORE+MAIN+ABLATION+THINK:
        for track in ('A','B'):
            if track=='A':
                count=320 if method in CORE else 160 if method in MAIN else 100 if method in ABLATION else 40
            else:
                count=272 if method in CORE+MAIN else 100 if method in ABLATION else 0
            if not count:
                continue
            sample=[v for (t,m,f),v in cells.items() if t==track and m==method.removesuffix('_Think')]
            if not sample:
                raise ValueError((method,track))
            for v in sample:
                for k in ('draft','analyzer','reply'):
                    demand[k]+=2*count*v[k]/len(sample)
    for kind,draws in [('opening',320),('cold',320*16),('masked_transfer',4240*16),
                       ('final_only',4240*4),('full_dialogue',80*2*3*4)]:
        requests=[r for r in physical.values() if r['slot'].split(':')[0]==kind]
        unique=sum(not r['attempt'] for r in requests)
        demand[kind]=draws*sum(r['usage']['completion_tokens'] for r in requests)/unique
    return demand

def hours(teacher,student,share,rates):
    """Sequential student phase, overlapping Eduardo and Qwen, then Qwen on both devices."""
    q0,q1,e,l=[rates[k] for k in NAMES]
    edu=teacher*share/2/e/3600
    analyzer=teacher*(1-share)/2/q0/3600
    pair=teacher/2/(q0+q1)/3600
    learner=student/l/3600
    return dict(draft=edu,analysis=analyzer,pair=pair,student=learner,
                total=max(edu,analyzer)+pair+learner,serial=edu+analyzer+teacher/2/q0/3600+learner)

def schedule(best,summary):
    lines=[]
    say=lines.append
    rates={k:x['client_decode_tps'] for k,x in best.items()}
    demand=projection()
    tutor=demand['draft']+demand['analyzer']
    student=sum(demand.values())-tutor
    share=demand['draft']/tutor
    base=hours(141e6,67.84e6,share,rates)
    volume=hours(tutor,student,share,rates)
    observed=summary['completion_tokens']/summary['elapsed']
    ratio={k:x['client_prompt_tokens']/x['client_decode_tokens'] for k,x in best.items()}
    # The replica is assumed to take work in proportion to its measured throughput.
    qpair=sum(ratio[k]*rates[k] for k in ('qwen','replica/qwen'))/(rates['qwen']+rates['replica/qwen'])
    teacher_ratio=(share*ratio['edu']+(1-share)*ratio['qwen']+qpair)/2
    uplift=max(1,(750/141)/teacher_ratio)
    scaled=hours(141e6*uplift,67.84e6*max(1,(93.3/67.84)/ratio['llama']),share,rates)
    say('## Stage 1 工期与调度建议\n')
    say(f"按锁定矩阵 4,240 条多轮与 4,608 条课堂回复，沿用 1.41 亿导师及分析输出、6,784 万学生输出。由样例的逻辑用量按各方法和轨道加权，草稿约占导师侧输出的 {share:.1%}。两导师平分任务。每种方法仅有一条多轮样例，思考子组暂借对应常规组的多轮成本。该比例只适合粗估。\n")
    say(f"1. Eduardo 半程由 1 号卡起草，预计 {base['draft']:.1f} 卡时，0 号卡做 Qwen 分析，预计 {base['analysis']:.1f} 卡时。假定完全重叠，按较慢一方计时。分析器才是这段的主要瓶颈。")
    say(f"2. Qwen 半程按两张卡独立实测的混合生成率之和 {rates['qwen']+rates['replica/qwen']:.1f} token/s 分摊，预计 {base['pair']:.1f} 小时。同题同卡，副本未做同步分片长跑。")
    say(f"3. 学生开场、逐层接续、冷测与后测在 0 号卡分波独占，共 {base['student']:.1f} 小时。1 号卡没有该 8B 模型。服务切换次数取决于波次和队列，交替教学需要按深度保存依赖。当前共驻服务不能直接达到这套独占速率。")
    say('4. 自动裁判与切换按 V3 中性情形另计 13 和 12 小时，保守情形各 22 和 20 小时。未测 Gemma 或 Phi，未含人工里程碑核验、复核与等待时间。没有额外乘 APC 或 DAG 的加速系数。\n')
    say('|推算情形|生成小时|裁判加调度小时|总天数|')
    say('|---|---:|---:|---:|')
    for label,h,extra in [('锁定输出量，完全重叠',base['total'],25),
                          ('锁定量，达到回放速率的 75%',base['total']/.75,25),
                          ('输入负担放大，达到 75%',scaled['total']/.75,25),
                          ('按样例重估输出量，达到 75%',volume['total']/.75,25),
                          ('锁定量，达到 50%',base['total']/.5,42),
                          ('锁定量，分阶段全串行',base['serial'],25),
                          ('沿用小面板共驻端到端平均率',208.84e6/observed/3600,25)]:
        say(f'|{label}|{h:.1f}|{extra}|{(h+extra)/24:.2f}|')
    say(f"\n**排期判断**　以达到独占回放的 75% 为工作假设，锁定输出量对应 {(base['total']/.75+25)/24:.2f} 天，较原 7.2 天中性值相差 {(base['total']/.75+25)/24-7.2:+.2f} 天。输入压力或样例外推对应 {(scaled['total']/.75+25)/24:.2f} 和 {(volume['total']/.75+25)/24:.2f} 天。保留原 12–13 天资源窗口，不能承诺上限。利用率系数是敏感性假设，没有从本次单批回放估出置信区间。\n")
    say(f"两项压力检查互相独立。混合窗口中每个输出 token 对应的输入量为导师侧 {teacher_ratio:.2f}、学生侧 {ratio['llama']:.2f}，V3 分别为 {750/141:.2f}、{93.3/67.84:.2f}。用较大比值将导师时间整体放大 {uplift:.2f} 倍作输入压力测试。预填和生成共用同一计时窗口，不能把二者各自除以混合速率后再相加。APC 命中和提示长度变化会改变真实成本。\n")
    say(f"样例外推得到导师侧 {tutor/1e6:.2f}M、学生侧 {student/1e6:.2f}M 输出。只把开场与冷测按 320 个题族计一次，其他按逻辑用量，含实测重试。完整对话仅为估时假设 80 题双导师核心三组，共 1,920 个抽样位，若另加一条诊断轨迹再增加约 {demand['full_dialogue']/480:.0f} 个学生输出 token。尚未指定正式诊断名单。不能把 2434 一次异常长答的影响外推成稳定平均。\n")
    say(f"真实共驻样例耗时 {summary['elapsed']/60:.2f} 分钟，包括同机两次诊断探针的竞争。仅用正式样例输出得到双卡 {observed:.2f} token/s。39 条任务中 28 条只决策一次，长尾阶段很容易只剩一条对话。按该速度外推仅说明小队列的风险，没有测到 64、128 或 256 条完整轨迹的稳态吞吐。当前运行器支持异步依赖就绪，没有实测全矩阵自动换模、两卡重新分配和跨阶段恢复。")
    return lines

def render():
    results=points()
    rows=[(NAMES[key],x) for key,series in results.items() for x in series]
    best={k:select(v,strict=False) for k,v in results.items()}
    strict={k:select(v) for k,v in results.items()}
    eye=json.loads((REPORT/'eye_checks.json').read_text())
    v,s=eye['verification'],eye['summary']
    lines=[]
    put=lines.append
    put('# Gate 3 双 A800 实测与一致性复核\n')
    put('**暂不建议解封。** 吞吐扫描和开发样例已完成。学生重试仍有耗尽，跨批判断会变，另有公开回复角色污染、引用核验和停止归属争议。[原始轨迹](gate3_live_eye_transcripts.md) · [逐例复核](behavioral_review.md) · [独立校验](sweep_verification.json) · [最终服务](serving_state.md)\n')
    put(f"每个 27B 点回放 96 个不同物理请求，8B 点回放 256 个，合计 {sum(x['physical_calls'] for _,x in rows):,} 次物理调用、{sum(x['physical_tokens'] for _,x in rows):,} token。按原始消费者重建 {sum(x['logical_calls'] for _,x in rows):,} 次逻辑调用、{sum(x['logical_tokens'] for _,x in rows):,} token。重复扫描的同一请求不能当作独立样本。模型名末尾数字代表主机编号。\n")
    cloud=results['qwen']+results['replica/qwen']
    student=results['llama']
    failed=sum(r['rejected_by_controller'] for r in cloud)
    structured=sum(r['structured'] for r in cloud)
    changed=sum(r['decision_flips'] for r in cloud)
    comparable=sum(r['decisions_compared'] for r in cloud)
    clipped=sum(r['length'] for r in student)
    calls=sum(r['physical_calls'] for r in student)
    put(f"**复现风险**　全部 {sum(x['prompt_ids_equal'] for _,x in rows):,} 条输入逐 token 一致。两台 Qwen 共 {structured} 条结构化请求，{sum(x['malformed_json'] for x in cloud)} 条 JSON 语法错误，但 {failed} 条未通过实际角色校验。{changed}/{comparable} 个可比的放行、路由或停止判断与原样例不同。Llama 的 {clipped}/{calls} 次生成触顶，占 {clipped/calls:.2%}。仅比较双方均正常结束的后测，仍有 {min(x['both_stopped_changed']/x['both_stopped'] for x in student):.1%}–{max(x['both_stopped_changed']/x['both_stopped'] for x in student):.1%} 的对错翻转。各档共享样例，这些比例描述调度敏感性，不能估计因果效应。19 条校验失败中有 10 条初诊、1 条停止复核，另 8 条都来自同一个算术复核请求在两机四档的重复回放。\n")
    put('## 专卡负载回放\n')
    put('|服务|上限|墙钟 s|全部输入/s|实际预填/s|生成/s|活跃均值 / 峰值|GPU 均值 %|显存峰值 MiB|KV 峰值 %|抢占|APC %|')
    put('|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|')
    for role,x in rows:
        put(f"|{role}|{x['seqs']}|{fmt(x['elapsed_s'])}|{fmt(x['client_prompt_tps'])}|{fmt(x['prefill_tps'])}|{fmt(x['client_decode_tps'])}|{fmt(x['running_mean'])} / {fmt(x['running_max'])}|{fmt(x['gpu_util_pct_mean'])}|{fmt(x['gpu_mem_mib_max'])}|{fmt(x['kv_max'],100)}|{x['preemptions']:.0f}|{fmt(x['usage_hit_rate'],100)}|")
    sources=', '.join(sorted({str(r['prefill_source']) for _,r in rows}))
    put(f"\n各项速度单位均为 token/s，分母为同一批从提交至完成的墙钟，含填充和排空。预填来自 vLLM 的 {sources}，生成来自 API 用量。APC 是逐请求 cached_tokens 之和除以输入总量，抢占按服务计数器差值。GPU 和 KV 约每秒采样，峰值可能漏掉短脉冲。未测禁用 APC 的反事实，不能从命中率推算独立提速倍数。\n")
    put('## 调度、计费与可复现性\n')
    put('|服务|上限|加载 s|平均排队 s|平均首 token s|平均全程 s|物理 / 逻辑调用|物理 / 逻辑 token|调用节省 %|token 节省 %|')
    put('|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|')
    for role,x in rows:
        put(f"|{role}|{x['seqs']}|{fmt(x['server']['load_seconds'])}|{fmt(x['mean_queue_s'])}|{fmt(x['mean_ttft_s'])}|{fmt(x['mean_e2e_s'])}|{x['physical_calls']} / {x['logical_calls']}|{x['physical_tokens']} / {x['logical_tokens']}|{fmt(x['dag_call_saving'],100)}|{fmt(x['dag_token_saving'],100)}|")
    put('\n物理 token 包含缓存输入，逻辑 token 按各消费者独立计费。加载指启动进程至模型列表就绪。测量前只预载分词器，无生成预热。每点新启服务，BF16、TP1、显存比例 0.90、批次 token 上限 8,192，启用前缀缓存和分块预填。没有扫描其余显存比例和批次 token 上限。\n')
    put('|服务|上限|输入相同|输出同样例|输出同首档|同档跨机输出相同|截断数 / %|网络重试|JSON 错 / 结构请求|控制器拒绝|判断翻转 / 可比|')
    put('|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|')
    for role,x in rows:
        ref=x['output_ids_equal'] if x['output_reference']!='eye' else '—'
        flip=f"{x['decision_flips']} / {x['decisions_compared']}" if x.get('decisions_compared') else '—'
        put(f"|{role}|{x['seqs']}|{x['prompt_ids_equal']}|{x['vs_eye']}|{ref}|{x.get('same_ids_other_host','—')}|{x['length']} / {100*x['length']/x['physical_calls']:.2f}|{x['retries']}|{x['malformed_json']} / {x['structured']}|{x['rejected_by_controller'] if x['service']!='llama' else '—'}|{flip}|")
    put('\n逐个核对完整输入、输出 token ID。首档为各机该模型最小上限。跨机列在 Qwen 1 行对照 Qwen 0。判断翻转按原样例共享的放行标记和完整性、路由选项、停止复核结论比较，含能读出所选字段但其他字段未通过的返回。控制器拒绝用真实角色校验器、原始候选编号和学生前缀离线复算，包含引用与算术核验。它与 JSON 语法错误可重叠。两个数字都不能直接当作完整对话的失败率。\n')
    put('|Llama 上限|对话触顶 / 数量|后测触顶 / 数量|未解析正常停止|命中 / 原首答|翻转|得 / 失|双方均正常结束时翻转 / 数量|')
    put('|---|---:|---:|---:|---:|---:|---:|---:|')
    for x in results['llama']:
        put(f"|{x['seqs']}|{x['dialogue_length']} / {x['dialogue']}|{x['post_length']} / {x['post']}|{x['post_review']}|{x['post_correct']} / {x['eye_correct']}|{x['changed_grade']}|{x['gained_hit']} / {x['lost_hit']}|{x['both_stopped_changed']} / {x['both_stopped']}|")
    put('\n上表仅含固定首尝请求，交叉混合各类后测。截断后没有为压测补抽。计数变化只表示评分对批次的敏感性。候选重写、评审重试等已存在于原始负载，新返回不会生成新分支。不能把这些数字当作策略效果或同提示重复采样的置信区间。\n')
    for role,entries in results.items():
        x=entries[0]
        if role=='replica/qwen':
            continue
        put(f"- {NAMES[role]} 有 {x['families']} 个题族或切点、{x['unique_prefixes']} 个轨迹前缀、{x['unique_prompts']} 种提示。实际角色数为 "+'、'.join(f'{k} {v}' for k,v in x['roles'].items())+'。')
    bad=[f"{name} {x['seqs']} ({x['server_request_delta']}, {x['server_prompt_delta']}, {x['server_decode_delta']})" for name,x in rows
         if any(x[k]!=0 for k in ('server_request_delta','server_prompt_delta','server_decode_delta'))]
    put('\n核对服务端减客户端的请求、输入、输出计数。'+('有差值的点为 '+'、'.join(bad)+'。' if bad else '每个点的三项差值均为零。'))
    put(f"观测错误 {sum(x['telemetry_errors'] for _,x in rows)} 次，计数器回退 {sum(len(x['counter_resets']) for _,x in rows)} 次。传输重试 {sum(x['retries'] for _,x in rows)} 次，占请求 {100*sum(x['retries'] for _,x in rows)/sum(x['physical_calls'] for _,x in rows):.2f}%。vLLM 和 Transformers 分别为 {rows[0][1]['vllm']} 和 {rows[0][1]['transformers']}。实测加载时间中位数 {median(x['server']['load_seconds'] for _,x in rows):.1f} 秒。原始请求日志、逐秒指标、哈希及汇总在各服务数字目录，第二张卡的 Qwen 在 replica 子目录。\n")
    logs={}
    for n in (0,1):
        logs.update(json.loads((REPORT/f'compile_host{n}.json').read_text()))
    assert set(logs)=={f'{series}_{x["seqs"]}' for series,entries in results.items() for x in entries}
    warnings=[len(entry['JIT compilation during inference']) for entry in logs.values()]
    put(f"每点推理期间出现 {min(warnings)}–{max(warnings)} 条即时编译提示，合计 {sum(warnings)} 条。日志没有将编译延迟从推理中分离，耗时保留原值。不能假定热机能获得固定比例的提升。见 [0 号卡日志摘录](compile_host0.json) 和 [1 号卡日志摘录](compile_host1.json)。\n")
    put('## 选点依据与限制\n')
    put('下列严格筛查另要求零截断、零无效输出、零字段或证据拒绝。它是本报告的工程检查，不是新增的科学纳入规则。估时只要求输入、指标、调用和用量一致，零抢占、零传输重试。比较同一批完成时间，距最快 5% 内取较小批次。该容差用于减少显存风险，不代表统计显著性。')
    for name,entries in results.items():
        clean=strict[name]
        a=best[name]
        fast=min(entries,key=lambda x:x['elapsed_s'])
        strict_note=str(clean['seqs']) if clean else '无通过点'
        note='、'.join(issues(a)) if a else '没有完整的可靠测量'
        put(f"- {NAMES[name]} 最短耗时档 {fast['seqs']}，严格筛查结果为{strict_note}，估时档 {a['seqs'] if a else '无'}。"+(f"估时档存在{note}。" if note else ''))
    put('\n96 条请求对 64 并发只相当于 1.5 批，256 条对 256 并发只有一批。每档一次，顺序固定，真实生成长度会变。输入、种子、温度、模板和上限相同不能保证同输出，重启、硬件、批内调度和数值路径未隔离。没有据此宣称无损复现、最优批次或稳态加速。两台 Qwen 的配置、分词模板及权重索引已交叉核对，未逐字节核对每个权重分片。\n')
    put('8B 请求中多条共享同一后测提示，但有不同的独立种子，天然有利于前缀缓存。APC 不是答题结果缓存。Qwen 同时承接分析与草稿，Eduardo 只承接草稿，未测纯分析的持续速率。合并速率只用于容量估算。\n')
    put('## 端到端验收\n')
    put(f"实跑 {v['A']} 条多轮和 {v['B']} 条课堂回复，共 {v['decisions']} 个决策、{v['stop_proposals']} 次停止提名、{v['verified_stop']} 次实际停止，{v['turn_cap']} 条达上限后收到第 11 次学生回答。兜底 {v['safe_fallback']} 次，逻辑校验失败 {v['logical_validation_errors']} 次。{v['prompt_ids_checked']} 个物理请求全部核对输入和输出编号，其中 {v['http_tokenizer']} 次使用远端分词。另用原 HTTP 分词接口与进程内模板逐 token 比对 103 种配置。旧历史日志未存完整 token 序列，不能宣称复原了历史采样。\n")
    put(f"物理 {s['physical_calls']} 次 / {s['physical_tokens']} token，逻辑 {s['logical_calls']} 次 / {s['logical_tokens']} token。实省 {100*(1-s['physical_calls']/s['logical_calls']):.2f}% 调用与 {100*(1-s['physical_tokens']/s['logical_tokens']):.2f}% 请求 token。缓存 {s['cached_tokens']} / {s['prompt_tokens']} 输入，命中 {s['cached_tokens']/s['prompt_tokens']:.2%}。首轮及课堂共同候选、对应 Gate 和三对象初诊均逐键核对。逐方法独立成本见 [eye_checks.json](eye_checks.json)。\n")
    put(f"学生独立抽样位 {v['student_unique_slots']}，首次截断 {v['student_initial_length']}，含重试共 {v['student_attempts']} 次。{s['student_retries']} 次额外重抽，相当于初始槽数的 {s['student_retries']/v['student_unique_slots']:.2%}。耗尽 {v['student_exhausted']}，正常停止待审 {v['unparsed_unique_stops']}。全部角色截断 {v['length']}，传输错误 {v['transport_errors']}。所有截断都来自后测。\n")
    pre=[int(metrics((REPORT/f'initial/{port}.prom').read_text())['num_preemptions_total']) for _,port in __import__("serve_v7").MODELS.values()]
    put(f"共驻窗口的 Qwen、Llama、Eduardo 服务累计抢占分别为 {pre[0]}、{pre[1]}、{pre[2]} 次，含两次隔离诊断。不能把这些计数归入独占回放。建议先控制长请求同时在途数量，分离冷测和后测，避免共驻服务被并发挤满。切勿通过缩短 27B 上限抹去长尾。\n")
    put('原机复制日志离线恢复 39/39 条，零网络调用、零新增提交，逐角色与逐方法成本一致。只允许并行候选间的完成顺序不同。Python 3.9 的旧核验器在 3 轮有算术证据偏差，3.12 对齐。详见 [原机回放](recovery_A800_0.json)、[本机 3.12](recovery.json) 和 [3.9 差异](recovery_py39.json)。\n')
    if all(best.values()):
        lines.extend(schedule(best,s))
    else:
        put('缺少可靠的独占吞吐测量，无法按统一规则计算工期。')
    return '\n'.join(lines)+'\n'

if __name__=='__main__':
    (REPORT/'gate3_throughput_and_consistency_report.md').write_text(render(),encoding='utf-8')
