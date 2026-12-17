"""Check the exact registered shards and seal them in memory for one worker."""
import os
import time
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
import hashlib
import fcntl
import shutil

MODELS = {'llama': '<MODEL_ROOT>/Llama-3.1-8B-Instruct',
 'lrec': '<CLUSTER_DATA_ROOT>/projects/acl-main-vceg/models/towards-reward-modeling-tutors',
 'mistral': '<CLUSTER_DATA_ROOT>/projects/acl-route1-models/Mistral-Small-24B-Instruct-2501',
 'native': '<CLUSTER_DATA_ROOT>/projects/acl-main-vceg/models/Qwen2.5-1.5B-pedagogical-rewardmodel',
 'prm': '<CLUSTER_DATA_ROOT>/projects/acl-route1-models/Qwen2.5-Math-PRM-7B'}
WEIGHTS = {'<MODEL_ROOT>/Llama-3.1-8B-Instruct/model-00001-of-00004.safetensors': '2b1879f356aed350030bb40eb45ad362c89d9891096f79a3ab323d3ba5607668',
 '<MODEL_ROOT>/Llama-3.1-8B-Instruct/model-00002-of-00004.safetensors': '09d433f650646834a83c580877bd60c6d1f88f7755305c12576b5c7058f9af15',
 '<MODEL_ROOT>/Llama-3.1-8B-Instruct/model-00003-of-00004.safetensors': 'fc1cdddd6bfa91128d6e94ee73d0ce62bfcdb7af29e978ddcab30c66ae9ea7fa',
 '<MODEL_ROOT>/Llama-3.1-8B-Instruct/model-00004-of-00004.safetensors': '92ecfe1a2414458b4821ac8c13cf8cb70aed66b5eea8dc5ad9eeb4ff309d6d7b',
 '<CLUSTER_DATA_ROOT>/projects/acl-main-vceg/models/Qwen2.5-1.5B-pedagogical-rewardmodel/model-00001-of-00002.safetensors': '10afd620f2fb053d467255a277155fae5f6c7aa585f87307b42dfdd6e40dfc0c',
 '<CLUSTER_DATA_ROOT>/projects/acl-main-vceg/models/Qwen2.5-1.5B-pedagogical-rewardmodel/model-00002-of-00002.safetensors': '3dcccd5a1d86211cd3d443dfed3bb7c22377bfdc1c9b969a4fa73d3c185d4f28',
 '<CLUSTER_DATA_ROOT>/projects/acl-main-vceg/models/towards-reward-modeling-tutors/model.safetensors': '635b63db74e1006eda0763ae456f5a4c2b3de17d58e35c2aebeda1231810c3d0',
 '<CLUSTER_DATA_ROOT>/projects/acl-route1-models/Mistral-Small-24B-Instruct-2501/model-00001-of-00010.safetensors': '75a14c708eea501700a723dc74bc886cf36a1393686a3fb098ee106b160da32f',
 '<CLUSTER_DATA_ROOT>/projects/acl-route1-models/Mistral-Small-24B-Instruct-2501/model-00002-of-00010.safetensors': '1ff40fbfd9e042b7dab3f3c9442f870a4701f53e394dda769807a160ba40f32a',
 '<CLUSTER_DATA_ROOT>/projects/acl-route1-models/Mistral-Small-24B-Instruct-2501/model-00003-of-00010.safetensors': '4cc2d059fded71efd2947a414f32053b4ed3fa84383edf97b6d91fd9f04e4235',
 '<CLUSTER_DATA_ROOT>/projects/acl-route1-models/Mistral-Small-24B-Instruct-2501/model-00004-of-00010.safetensors': 'aa0e9acacf161c45ae0d71ca3f7e4ec9ee55dae2153398da52f81ee4f9e1b8d2',
 '<CLUSTER_DATA_ROOT>/projects/acl-route1-models/Mistral-Small-24B-Instruct-2501/model-00005-of-00010.safetensors': 'dafb696763d31a1fda58010b73ecc05c19d395da8ec2c24aa9c41da33f2230d3',
 '<CLUSTER_DATA_ROOT>/projects/acl-route1-models/Mistral-Small-24B-Instruct-2501/model-00006-of-00010.safetensors': 'd9a433b19fd4d6986660a616a0d6fc7d02d9e8c0ab3c9b98940217ee6bd4e053',
 '<CLUSTER_DATA_ROOT>/projects/acl-route1-models/Mistral-Small-24B-Instruct-2501/model-00007-of-00010.safetensors': '5ac5c7b042491f917016c3e9635583177058f736be5fa315019b959fc3c43b63',
 '<CLUSTER_DATA_ROOT>/projects/acl-route1-models/Mistral-Small-24B-Instruct-2501/model-00008-of-00010.safetensors': '3c460c5b957ab3ac81f03bb20c0348820225dd9b819fa4487ae733b1e696e573',
 '<CLUSTER_DATA_ROOT>/projects/acl-route1-models/Mistral-Small-24B-Instruct-2501/model-00009-of-00010.safetensors': '304f66de1aeb55f0b4e1181885e3d15b65b485d5ce5c93b4adcdf7dd2c2d8cc5',
 '<CLUSTER_DATA_ROOT>/projects/acl-route1-models/Mistral-Small-24B-Instruct-2501/model-00010-of-00010.safetensors': 'c4c3bcedc02f4dd7e04c8b0fe1199f4f27de7a37790d1510a8772ffe05093543',
 '<CLUSTER_DATA_ROOT>/projects/acl-route1-models/Qwen2.5-Math-PRM-7B/model-00001-of-00004.safetensors': '6351eb3fdb31ff4d98b7c34080665e925dfa515d5f44fd5a972dbc2612839fcc',
 '<CLUSTER_DATA_ROOT>/projects/acl-route1-models/Qwen2.5-Math-PRM-7B/model-00002-of-00004.safetensors': '9ce988e446c3666bfde723cf53fde432ebe2ec76a5f368fd1578cd46d8474242',
 '<CLUSTER_DATA_ROOT>/projects/acl-route1-models/Qwen2.5-Math-PRM-7B/model-00003-of-00004.safetensors': '4d9eb85ee50decd0682b32e9d351c1e8b53c583903bdf225fc44c5fbe24b06d9',
 '<CLUSTER_DATA_ROOT>/projects/acl-route1-models/Qwen2.5-Math-PRM-7B/model-00004-of-00004.safetensors': '97ba1ba0ea27ba56d4c3340601cba7d2a011bf0c957a0ac4a85eda46e0e3a183'}


def stage_memory(source,shards):
 out=Path(os. environ["TMPDIR"])/source.name
 out.mkdir()
 for f in source.iterdir():
  if f.is_file() and f.suffix in ('.json','.jinja','.txt','.model') and f.stat().st_size<100*(1<<20):
   shutil.copyfile(f,out/f.name)
 def copy(f):
  fd=os.memfd_create(f.name,flags=os.MFD_ALLOW_SEALING)
  dig=hashlib.sha256()
  with f.open("rb")as src,os.fdopen(fd,"wb",closefd=False)as dst:
   while True:
    block=src.read(8<<20)
    if not block:break
    dig.update(block)
    assert dst.write(block)==len(block)
  assert dig.hexdigest()==WEIGHTS[str(f)]
  fcntl.fcntl(fd,fcntl.F_ADD_SEALS,fcntl.F_SEAL_SHRINK|fcntl.F_SEAL_GROW|fcntl.F_SEAL_WRITE|fcntl.F_SEAL_SEAL)
  os.lseek(fd,0,0)
  (out/f.name).symlink_to("/proc/self/fd/"+str(fd))
  return fd
 with ThreadPoolExecutor(5)as pool:fds=tuple(pool.map(copy,shards))
 print("STAGED_LOCKED",source.name,len(fds),time.time(),flush=True)
 return str(out),fds


WEIGHTS.update({'<MODEL_ROOT>/Qwen3-32B/model-00001-of-00017.safetensors': '52562b2ff97b61764260273e71bf5b4cf8a66f569399398f26dec0300fcf1316', '<MODEL_ROOT>/Qwen3-32B/model-00002-of-00017.safetensors': 'e26764b2c6878e3fb7198895fa833ec62838d84a19665e6abfbae43c6daf02b3', '<MODEL_ROOT>/Qwen3-32B/model-00003-of-00017.safetensors': '6c5ba7bed9c52bc121e75cbe8a7be46936d0006cc80f42a6d5886ed40b4c2a62', '<MODEL_ROOT>/Qwen3-32B/model-00004-of-00017.safetensors': 'f736f6ac4d8c30866107fb1185a05b3c3cfce9717720082f466fa44e691bcec8', '<MODEL_ROOT>/Qwen3-32B/model-00005-of-00017.safetensors': 'a52ed375c083209c54d42ac510afeb1fbb5af4f193be2dc7d103f665a0f212d3', '<MODEL_ROOT>/Qwen3-32B/model-00006-of-00017.safetensors': '37fae28990b0e4a70228549d040c0393e87bee3820d59e58e47844974d8dff5b', '<MODEL_ROOT>/Qwen3-32B/model-00007-of-00017.safetensors': '37776006aeaba29eca8bc73b2b963fe3477e1c2e3f6a27cb9527be75b905e1bf', '<MODEL_ROOT>/Qwen3-32B/model-00008-of-00017.safetensors': '73e74e9129674fe330948005075d70ab4fa0b92b68fb220c5a693f9cea553730', '<MODEL_ROOT>/Qwen3-32B/model-00009-of-00017.safetensors': 'a044b3602a01bd8ea62ff51badf9cc038ab1d73d97399480e6a55b4c86fa7fa6', '<MODEL_ROOT>/Qwen3-32B/model-00010-of-00017.safetensors': '9966612ba7ecfc2cd2e592fb95224b86d743271ff88e172cc272a4b26382aa75', '<MODEL_ROOT>/Qwen3-32B/model-00011-of-00017.safetensors': 'e2a058a0ac7d4b992b731c29221ecfb4b76b8a48d9004d0e8a62ba44f699845c', '<MODEL_ROOT>/Qwen3-32B/model-00012-of-00017.safetensors': '58a1aa89093fea07325f787072a468e3482a470ff4b7fe5ead5f749683907c40', '<MODEL_ROOT>/Qwen3-32B/model-00013-of-00017.safetensors': '35f3381bab31a23370c37d922290aeecdf603418336058fb86fe42d8f51ac40c', '<MODEL_ROOT>/Qwen3-32B/model-00014-of-00017.safetensors': '8713b062ddc178acf5917610b7f4b64eede833b2ea4aa37bd562dcf2f3a3339d', '<MODEL_ROOT>/Qwen3-32B/model-00015-of-00017.safetensors': 'bec439d23931821a236d8f62fa79deecf5551bd25602278aa2ae0ce432b378cf', '<MODEL_ROOT>/Qwen3-32B/model-00016-of-00017.safetensors': 'e569139fadd61fe7c8f9eb1c976d9a627cae48c57ddf228cfbd0593c59c64ff7', '<MODEL_ROOT>/Qwen3-32B/model-00017-of-00017.safetensors': '1f47c318fcd7797c0f85b4233cb754438b10e795b8bc874889090c416a94bd38'})
