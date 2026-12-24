#!/bin/bash
# Compila, pelo DKMS, o driver dos chips de Wi-Fi SSV6x5x (SV6256P, SSV6006), comuns em TV boxes com RK322x.
# Só para quem tem esse chip e está sem Wi-Fi; antes, leia o README desta pasta. O driver é de outro projeto, com licença própria.
set -euo pipefail
[ "$(id -u)" = 0 ] || { echo "Rode com sudo."; exit 1; }
V=6.0.0; S=/usr/src/ssv6x5x-$V; VERSAO=d0c7c5a966e520ece255e5b4d68d1c744e957c3e
command -v dkms >/dev/null && command -v curl >/dev/null || { echo "Instale antes: dkms, curl e os cabeçalhos do kernel em uso."; exit 1; }
d=$(mktemp -d); trap 'rm -rf "$d"' EXIT
curl -fsSL "https://github.com/cdhigh/armbian_sv6256p/archive/$VERSAO.tar.gz" | tar xz -C "$d" --strip-components=1
if dkms status ssv6x5x/$V 2>/dev/null | grep -q ssv6x5x; then dkms remove ssv6x5x/$V --all; fi
rm -rf "$S"; mkdir "$S"; cp -r "$d"/. "$S"; chown -R root:root "$S"; chmod -R go-w "$S"
dkms add ssv6x5x/$V
dkms build ssv6x5x/$V || { tail -40 /var/lib/dkms/ssv6x5x/$V/build/make.log; exit 1; }
dkms install ssv6x5x/$V
# O kernel do Armbian escolhe para esse chip um driver que não funciona com ele.
echo "blacklist ssv6051" > /etc/modprobe.d/ssv6051-errado.conf
echo "Driver instalado. Vale depois de reiniciar."
