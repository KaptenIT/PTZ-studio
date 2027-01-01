#!/usr/bin/env bash
# No real host operations. Simulate a Proxmox node.
set -euo pipefail
cd "$(dirname "$0")/.."
source create-ct.sh
pvesh() { echo 121; }
pvesm() { printf 'local dir active\nlocal-lvm lvmthin active\n'; }
ip() { :; }
bridge_exists() { [[ $1 == vmbr0 ]]; }
intel_available() { [[ $intel == j ]]; }
pveam() {
    echo "pveam $*" >>"$log"
    case $1 in available) echo "system debian-13-standard_13.1-2_amd64.tar.zst";; esac
}
pct() {
    echo "pct $*" >>"$log"
    case "$*" in
        'exec 121 -- getent group render') echo 'render:x:109:';;
        *rev-parse*) echo 1f8fac6a6ac1443630c3c0da77e3d3a2c0b64a87;;
        *'ip -4 -o addr'*) echo '2: eth0 inet 192.0.2.45/24';;
    esac
}
log=$(mktemp)
intel=n
provision <<< $'\n\n\n\n\n192.0.2.12\nnej'
[[ ! -s $log ]]
provision <<< $'\n\n\n\n\n192.0.2.12\nja'
grep -q 'create 121 .*--unprivileged 1 .*local-lvm:12 .*ip=dhcp' "$log"
! grep -q 'dev0' "$log"
grep -q 'install-lxc.sh 192.0.2.12' "$log"
intel=j
provision <<< $'\n\n\n20\n192.0.2.45/24\n192.0.2.1\n192.0.2.12\nj\nja'
grep -q 'ip=192.0.2.45/24,gw=192.0.2.1,tag=20' "$log"
grep -q 'dev0 path=/dev/dri/renderD128,gid=109,mode=0660' "$log"
grep -q 'exec 121 -- ptz-gpu-check' "$log"
echo OK
