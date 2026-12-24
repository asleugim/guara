#!/usr/bin/env bash
# Liga a ponte como serviço desta conta, inclusive quando ninguém está conectado ao servidor.
# Uso: bash instalar_ponte.sh /caminho/da/pasta/de/configuração/do/Home/Assistant
set -euo pipefail
config=$(realpath -e "${1:?diga a pasta de configuração do Home Assistant}")
[ -d "$config/custom_components/guara" ] || { echo "Não achei a integração Guará em $config."; exit 1; }
cd "$(dirname "$0")"
mkdir -p ~/guara-ponte ~/.config/systemd/user/guara-ponte.service.d
install -m 600 ponte.py ~/guara-ponte/ponte.py
install -m 644 guara-ponte.service ~/.config/systemd/user/guara-ponte.service
printf '[Service]\nEnvironment="GUARA_SOQUETE=%s/guara/openbot.sock"\n' "$config" > ~/.config/systemd/user/guara-ponte.service.d/soquete.conf
loginctl enable-linger
systemctl --user daemon-reload
systemctl --user enable guara-ponte
systemctl --user restart guara-ponte
sleep 1
systemctl --user is-active guara-ponte
