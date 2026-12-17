#!/bin/bash
# Archived cluster script. Configure a separate deployment before use.
printf '%s\n' 'Cluster execution disabled in public archive.' >&2
return 64 2>/dev/null || exit 64
set -euo pipefail
cd "$(dirname "$0")"
socket="$HOME/.ssh/${SSH_SOCKET:?}"
transport="ssh -F /dev/null -S $socket -o ControlMaster=no -o BatchMode=yes -o StrictHostKeyChecking=yes -o ForwardAgent=no -o ProxyCommand=false"
host=${CLUSTER_USER:?}@${CLUSTER_HOST:?}
project=${CLUSTER_DATA_ROOT:?}/projects/acl-main-vceg
stage=$(mktemp -d "$PWD/.wave5-stage.XXXXXX")
trap 'rm -r "$stage"' EXIT
for f in port.py english_edit.py port_grammar.py controls.py rollout.py wave3_diagnostic.py run.py history.py tasks.py wave3_hash.py eduardo.py wave5_wire.py wave5_cohort.py; do
  if [[ -f wave5_candidate/$f ]]; then cp "wave5_candidate/$f" "$stage/$f"; else cp "$f" "$stage/$f"; fi
done
fingerprint=$(cd "$stage" && python3 -B -c 'from wave3_hash import code_hash; print(code_hash())')
(cd "$stage" && shasum -a 256 *.py > SHA256SUMS)
remote="$project/src/wave5-releases/$fingerprint"
$transport "$host" "mkdir -p '$remote'"
rsync -rtv --checksum --ignore-existing -e "$transport" "$stage/" "$host:$remote/"
$transport "$host" "cd '$remote' && sha256sum -c SHA256SUMS >/dev/null && python3 -B -c 'from wave3_hash import code_hash; assert code_hash() == \"$fingerprint\"'"
rsync -rt --checksum -e "$transport" "$host:$remote/SHA256SUMS" "$stage/remote-manifest"
cmp "$stage/SHA256SUMS" "$stage/remote-manifest"
printf '%s\n' "$fingerprint" >wave5_release.sha256
