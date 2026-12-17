#!/bin/bash
# Archived cluster script. Configure a separate deployment before use.
printf '%s\n' 'Cluster execution disabled in public archive.' >&2
return 64 2>/dev/null || exit 64
set -euo pipefail
umask 077
cd "$(dirname "$0")"
src=$1
case "$src" in
easy) configs=(E1 E3) ;;
hard) configs=(H7) ;;
*) exit 2;;
esac
host=${CLUSTER_USER:?}@${CLUSTER_HOST:?}
opt=(-S "$HOME/.ssh/${SSH_SOCKET:?}" -o BatchMode=yes -o ControlMaster=no -o ForwardAgent=no -o StrictHostKeyChecking=yes -o ProxyCommand=false)
remote=${CLUSTER_DATA_ROOT:?}/projects/acl-calib-20261217-0013/$src
ssh "${opt[@]}" -O check "$host"
test ! -e logs/"$src".sha
tail -n +2 register.sha|shasum -a 256 -c -
python3 -BS -c 'from pathlib import Path
import json,sys
for p in Path("code").glob("*.py"):compile(p.read_text(),str(p),"exec")
data=sys.argv[1]
a,b,c=[json.loads(Path(x).read_bytes()) for x in ["inputs/"+data+".json","inputs/"+data+"_gold.json","exams/"+data+".json"]]
assert 24<=len(a)<=32 and set(a)==set(b)==set(c)
assert all(len(w)==2 and w[0]["answer"]!=w[1]["answer"] for w in c.values())
assert len({z["q"] for pair in c.values() for z in pair})==2*len(a)
for pair in c.values():
 for q in pair:assert all(q["q"] not in str(p) for p in a.values())' "$src"
files=(code/* PREREG.md register.sha inputs/models.json inputs/"$src".json inputs/"$src"_gold.json exams/"$src".json)
shasum -a 256 "${files[@]}" >logs/"$src".sha
(date -u; shasum -a 256 logs/"$src".sha submit.sh) >logs/"$src".lock
tar --no-xattrs --no-mac-metadata -cf - logs/"$src".sha "${files[@]}" | ssh "${opt[@]}" "$host" "umask 077; mkdir $remote && cd $remote && mkdir results && tar -kxmf - && cp -n logs/$src.sha frozen.sha && sha256sum -c --quiet frozen.sha"
for n in "${configs[@]}";do
 case "$n" in E1) t=06;;E3) t=07;;H7) t=11;;esac
 ssh "${opt[@]}" "$host" "cd $remote && sbatch --parsable --partition=gpu --qos=gpu_queue --gres=gpu:nvidia_h100_80gb_hbm3:1 --time=00:$t:00 code/run.sbatch $n" | tee logs/"$n".job
done
