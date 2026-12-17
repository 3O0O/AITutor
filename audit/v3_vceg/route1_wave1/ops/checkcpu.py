"""No model inference, no labels, compatibility smoke."""
import os,sys,json,importlib.metadata as meta
from pathlib import Path
print({n:meta.version(n)for n in ('torch','transformers','tokenizers','safetensors','sympy','vllm')})
from rm import run as rm
sys.path.insert(0,'llm')
from llm import run as lm
from transformers import AutoTokenizer
for role,model in json.loads(Path('locations.json').read_text()).items():
 model=Path(model)
 if role in ('prm','mistral')and not Path(model.parent/(role+'.verified.json')).exists():continue
 if role in ('qwen','mistral','llama'):
  eos=lm.metadata(model,role)
  tok=AutoTokenizer.from_pretrained(str(model),trust_remote_code=False,local_files_only=True)
  assert tok.eos_token_id in eos and tok.is_fast
  sizes=[len(lm.render(tok,role,lm.solve_prompt(x['problem'])))for x in lm.read_items(Path('items'))]
  print(role,'independent prompt max',max(sizes),'eos',eos)
 else:
  rm.check_metadata(role,model);rm.check_shards(role,model)
  tok=rm.make_tokenizer(role,model)
  allseq=[s for x in rm.panel(Path('items'))for s in rm.encode(role,tok,x)]
  print(role,len(allseq),max(s['tokens']for s in allseq))
