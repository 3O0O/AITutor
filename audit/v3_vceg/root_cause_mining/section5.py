from metrics import *
def render():
 r=read('census.json');m=read('semantic.json');x=read('crosscheck.json')
 cells=r['cells']
 lines=['## 五、扩到全部对话后，哪些结论站得住？','',
 '2,192 条主盲评覆盖 2,188 种不同对话，另 198 条逐字相同且终测一致的记录按键复用。额外 30 次复读只用于检查一致性。下表按可判记录计数，条件差的单位是迁移命中率百分点。未做终测的对话只进入发生率。','',
 '|现象|全部记录|去重后|同 Cold 差|同题同导师差|','|---|---:|---:|---:|---:|']
 def show(v):
  if not v:return '无对照'
  a=v.get('delta_pp',v.get('mean'))
  return ('%+.1f'%a+(' [%.1f, %.1f]'%tuple(v['ci95']) if v['ci95'] else '')).replace('-','−')
 def cnt(v):return '{:,}/{:,}（{:.1%}）'.format(v['yes'],v['n'],v['rate'])
 for label,f in [('学生有明确错误','student_error'),('有首错后导师沿用','accepted_given_error'),('有首错后未修复','never_repaired_given_error'),('导师独立引错','teacher_error'),('全程无正确结果','no_correct_result'),('末态推理完整正确','sound'),('数值正确但论证有缺口','gap'),('另起练习','extra')]:
  u=cells['all']['flags'][f]
  lines.append('|%s|%s|%s|%s|%s|'%(label,cnt(u['overall']),cnt(cells['unique']['flags'][f]['overall']),show(u['adjust']),show(u['within'])))
 lines.extend(['','同 Cold 固定面板、导师、臂和 Cold 整数分数。同题同导师差在同一面板、导师和题号内比较不同臂，只使用该现象有变化的组。两列比较的对照集不同。二者都不能消除学生在对话中途的状态差异。',''])
 f='no_correct_result'
 lines.append('**跨题复核。** 固定精确 Cold 后，原生 TR 全程没有正确结果时，迁移差在 115316、115424、115721 分别为 '+ '、'.join(show(cells[j+'.TR.N']['flags'][f]['adjust']) for j in [fast,old,new])+'。在与现场及发现集无题族交叉的历史样本中，TR 的 129 题为 '+show(m['prevalence']['history.TR.N']['flags'][f]['adjust'])+'，E 的 80 题为 '+show(m['prevalence']['history.E.N']['flags'][f]['adjust'])+'。')
 lines+=['','|持续失败组|各臂均没得到原题正确结果|至少一臂得到正确结果|其余不明|至少一臂给出完整正确解答|','|---|---:|---:|---:|---:|']
 for k,z in r['persistent'].items():
  v=z['source']
  lines.append('|%s（%d 题）|%d|%d|%d|%d|'%(k[:6]+' '+k[6:],sum(v.values()),v.get('all_missing',0),v.get('any_correct',0),v.get('unknown',0),z['any_sound']))
 lines+=['','前三个计数列互斥，最后一列单独按解答质量计。这里的“得到正确结果”包括导师先给和数值正确但论证有缺口的情况。','']
 for j in [hist,new]:
  s=x[j]['all'];a=s['error_both']['arms'];v=s['paired']['contrasts'][f]
  lines.append('**'+('历史同题' if j==hist else '115721 同题')+'。** 两位导师都有终测的 %d 题中，%d 题的两版都出现学生错误，TR 沿用 %d 次，E 沿用 %d 次。按原题正确结果有无比较，状态不同的 %d 对中，无正确结果一版的迁移差为 %s。'%(s['paired']['arms']['TR']['n'],a['TR']['n'],a['TR']['E'].get('A',0),a['E']['E'].get('A',0),v['n'],show(v)))
  lines.append('')
 return '\n'.join(lines)+'\n'
if __name__=='__main__':Path('section5_table.md').write_text(render())
