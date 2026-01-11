#!/usr/bin/env bash
# Run as root only in the dedicated Ubuntu 24.04 WSL2 distribution.
set -eo pipefail
[ "$EUID" = 0 ] || { echo "Use wsl -d AeroUbuntu -u root" >&2; exit 1; }
. /etc/os-release
[[ "$ID" == ubuntu && "$VERSION_CODENAME" == noble && "$(dpkg --print-architecture)" == amd64 ]]
grep -qi microsoft /proc/sys/kernel/osrelease
cache="${1:?Pass the Windows AeroTunnel/downloads directory as a /mnt/... path}"
here="$(cd "$(dirname "$0")" && pwd)"
pkgdir="$cache/linux-debs"
version="2412.260127-1"
export DEBIAN_FRONTEND=noninteractive
# Copy only the known packages into apt's cache. Signed repository metadata
# lets apt verify its dependency graph and reject an unexpected package.
cd "$cache"
echo 'e6ddd89ed33131a4fc63460cb131ae7416a2a0062b590f4237121598626edf86  openfoam-pubkey.gpg' | sha256sum -c -
install -d -m 0755 /etc/apt/keyrings
install -m 0644 openfoam-pubkey.gpg /etc/apt/keyrings/opencfd.asc
printf '%s\n' 'deb [arch=amd64 signed-by=/etc/apt/keyrings/opencfd.asc] https://dl.openfoam.com/repos/deb noble main' > /etc/apt/sources.list.d/opencfd.list
apt-get -o Acquire::Retries=3 update
install -d /var/cache/apt/archives
for pkg in openfoam2412{,-tools,-common,-tutorials,-default,-dev}; do
    meta=$(apt-cache show "$pkg=$version")
    file=$(awk '/^Filename: / {print $2;exit}' <<< "$meta")
    sum=$(awk '/^SHA256: / {print $2;exit}' <<< "$meta")
    name=$(basename "$file")
    if [[ -f "$pkgdir/$name" && -n "$sum" ]]; then
        echo "$sum  $pkgdir/$name" | sha256sum -c -
        install -m 0644 "$pkgdir/$name" "/var/cache/apt/archives/$name"
    fi
done
apt-get -o Acquire::Retries=3 install -y "openfoam2412-default=$version" python3-venv git
if ! id aero >/dev/null 2>&1; then
    useradd -m -s /bin/bash aero
fi
home=$(getent passwd aero | cut -d: -f6)
[[ "$home" == /home/aero && "$(id -u aero)" -ne 0 ]]
install -d -o aero -g aero "$home/aero-dev" "$home/aero-dev/tools"
install -m 0755 -o aero -g aero "$here/foam_smoke.sh" "$home/aero-dev/tools/foam_smoke.sh"
init="source /usr/lib/openfoam/openfoam2412/etc/bashrc"
if ! grep -Fxq "$init" "$home/.bashrc"; then
    printf '\n%s\n' "$init" >> "$home/.bashrc"
fi
runuser -u aero -- bash -c 'source /usr/lib/openfoam/openfoam2412/etc/bashrc && simpleFoam -help'
dpkg-query -W 'openfoam2412*'
