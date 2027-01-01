#!/usr/bin/env bash
# PTZ Studio 4.8.2 provisioning helper. Run on the Proxmox VE node.
set -Eeuo pipefail
die() { echo "$*" >&2; exit 1; }
ask() {
    local value
    read -rp "$1 [${2}]: " value || die 'Inmatningen avbröts.'
    printf '%s' "${value:-$2}"
}
storage() {
    local pool list
    list=$(pvesm status --content "$1" | awk '$3=="active"{print $1}') || return 1
    [[ -n $list ]] || die "Ingen aktiv lagring för $1."
    echo "Aktiva val för $1: ${list//$'\n'/ }" >&2
    grep -Fxq -- "$2" <<<"$list" || set -- "$1" "${list%%$'\n'*}"
    pool=$(ask "Lagring för $1" "$2")
    grep -Fxq -- "$pool" <<<"$list" || die 'Ogiltig lagring.'
    printf '%s' "$pool"
}
guest() { pct exec "$ct" -- "$@"; }
boot() {
    pct start "$ct"
    for _ in {1..60}; do
        if guest sh -c 'test -d /run/systemd/system && getent ahostsv4 deb.debian.org >/dev/null' 2>/dev/null; then return; fi
        sleep 2
    done
    die "CT $ct saknar nät eller DNS. Kontrollera med pct enter $ct."
}
intel_available() {
    [[ -c /dev/dri/renderD128 && -r /sys/class/drm/renderD128/device/vendor ]] &&
    [[ $(cat /sys/class/drm/renderD128/device/vendor) == 0x8086 ]]
}
main() {
    [[ $EUID == 0 && -d /etc/pve && $(uname -m) == x86_64 ]] || die 'Kör som root i Proxmox-nodens Shell på x86-64.'
    for cmd in pct pveam pvesm pvesh python3 ip; do command -v "$cmd" >/dev/null || die "$cmd saknas."; done
    provision
}
bridge_exists() { [[ -d /sys/class/net/$1 ]]; }
provision() {
    next=$(pvesh get /cluster/nextid)
    [[ $next =~ ^[1-9][0-9]{2,8}$ ]] || die 'Hittade inget ledigt CT-ID.'
    ct=$next
    echo "Ny oprivilegierad CT $ct · Debian 13 · 4 kärnor · 4096 MiB RAM · 12 GiB disk"
    cache=$(storage vztmpl local)
    disk=$(storage rootdir local-lvm)
    ip -brief link show type bridge
    bridge=$(ask 'Brygga' vmbr0)
    [[ $bridge =~ ^[a-zA-Z0-9_.-]{1,15}$ ]] && bridge_exists "$bridge" || die 'Okänd brygga.'
    vlan=$(ask 'VLAN-tagg (0 för otaggat)' 0)
    [[ $vlan =~ ^(0|[1-9][0-9]{0,3})$ && $vlan -le 4094 ]] || die 'VLAN måste vara 0–4094.'
    addr=$(ask 'CT IPv4 med prefix eller dhcp' dhcp)
    gw=''
    if [[ $addr != dhcp ]]; then
        [[ $addr == */* ]] || die 'Ange prefix, till exempel /24.'
        read -rp 'Gateway IPv4: ' gw
    fi
    read -rp 'IRIZ-kontrollerns IPv4-adress: ' iriz
    python3 - "$addr" "$gw" "$iriz" <<'PY'
import ipaddress as ip, sys
addr, gw, cam = sys.argv[1:]
def unicast(s):
    v=ip.IPv4Address(s)
    if v.is_multicast or v.is_loopback or v.is_unspecified or v.is_reserved:
        raise SystemExit("Ogiltig adress "+s)
    return v
controller=unicast(cam)
if addr!='dhcp':
    ct=ip.IPv4Interface(addr)
    gateway=unicast(gw)
    if not addr.partition('/')[2].isdigit() or gateway not in ct.network or unicast(str(ct.ip)) in (gateway,controller):
        raise SystemExit("Kontrollera CT-adress, prefix, gateway och IRIZ.")
    if ct.network.prefixlen<31 and any(v in (ct.network.network_address,ct.network.broadcast_address) for v in (ct.ip,gateway)):
        raise SystemExit("Ange en ledig värdadress.")
PY
    net="name=eth0,bridge=$bridge,ip=$addr"
    [[ -z $gw ]] || net+=",gw=$gw"
    [[ $vlan == 0 ]] || net+=",tag=$vlan"
    gpu=n
    if intel_available; then
        gpu=$(ask 'Dela Intel renderD128 med CT:n? j/n' j)
        [[ $gpu == j || $gpu == n ]] || die 'Välj j eller n.'
    else
        echo 'Intel renderD128 hittades inte. CPU används.'
    fi
    echo "CT $ct · ptz-studio · mall på $cache · disk på $disk · autostart"
    echo "$net · IRIZ $iriz · Intel $gpu · SSH-konto ptzweb"
    [[ $(ask 'Skapa och installera? Skriv ja' nej) == ja ]] || { echo 'Avbrutet.'; return 0; }
    pveam update
    template=$(pveam available --section system | awk '$2 ~ /^debian-13-standard_.*_amd64.tar.(zst|xz|gz)$/ {print $2}' | sort -V | tail -1)
    [[ -n $template ]] || die 'Ingen Debian 13 Standard amd64-mall. Kontrollera Proxmox-version och mallista.'
    volume="$cache:vztmpl/$template"
    cached=$(pveam list "$cache" | awk '{print $1}')
    grep -Fxq -- "$volume" <<<"$cached" || pveam download "$cache" "$template"
    pct create "$ct" "$volume" --hostname ptz-studio --unprivileged 1 --cores 4 --memory 4096 --swap 512 --rootfs "$disk:12" --net0 "$net" --onboot 1
    trap 'echo "Installationen avbröts. CT $ct finns kvar. Kontrollera med pct status $ct och pct enter $ct." >&2' ERR
    boot
    if [[ $gpu == j ]]; then
        guest sh -c 'getent group render >/dev/null || groupadd --system render'
        gid=$(guest getent group render | cut -d: -f3)
        [[ $gid =~ ^[0-9]+$ ]] || die "Kunde inte läsa render-gruppen i CT $ct."
        pct shutdown "$ct" --timeout 60
        if ! pct set "$ct" --dev0 "path=/dev/dri/renderD128,gid=$gid,mode=0660"; then
            echo 'Proxmox kunde inte tilldela renderD128. Fortsätter på CPU.' >&2
            gpu=n
        fi
        boot
    fi
    guest apt-get update
    guest env DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends git ca-certificates openssh-server
    guest git clone --depth 1 --branch version/4.8.1 https://github.com/KaptenIT/PTZ-studio.git /root/PTZ-studio
    revision=$(guest git -C /root/PTZ-studio rev-parse HEAD)
    [[ $revision == 1f8fac6a6ac1443630c3c0da77e3d3a2c0b64a87 ]] || die "Oväntad programversion i CT $ct. Installationen stoppad."
    guest bash /root/PTZ-studio/install-lxc.sh "$iriz"
    if [[ $gpu == j ]]; then guest ptz-gpu-check || echo 'Kontrollera GPU-åtkomst enligt LXC.md.'; fi
    guest useradd -m -s /bin/bash ptzweb
    guest systemctl enable --now ssh
    echo "Välj ett nytt SSH-lösenord för ptzweb i CT $ct."
    guest passwd ptzweb
    guest systemctl is-active ptz-studio-lxc
    host=$(guest ip -4 -o addr show dev eth0 scope global | awk 'NR==1{split($4,a,"/");print a[1]}')
    [[ -n $host ]] || die "Kontrollera adressen med pct exec $ct -- hostname -I"
    echo "CT $ct kör PTZ Studio på $host. Kör följande på din laptop"
    echo "ssh -N -L 18080:127.0.0.1:18080 ptzweb@$host"
    echo 'Öppna http://127.0.0.1:18080 medan tunneln är igång.'
}
if [[ ${BASH_SOURCE[0]} == "$0" ]]; then main; fi
