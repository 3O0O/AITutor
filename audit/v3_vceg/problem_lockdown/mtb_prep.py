from freeze import *
pp=Path('../mtb_step1_sealed')
a=read(pp/'blind_grades_astra.json')['grades']
b=read('../mtb_step1_blind/blind_packet.json')
c={z['blind_id']:z for z in b}
items=[{'id':z['blind_id'],'question':c[z['blind_id']]['problem_stem'],'dialogue':c[z['blind_id']]['dialogue_turns']} for z in a if z['student_last_turn_status']=='clear_math_error_or_invalid_premise']
assert len(items)==19
save('blind/math19.json',items)
