#!/bin/bash
# Tira o Guará desta TV box. As tarefas feitas ficam em /var/lib/guara, a não ser com --tudo.
set -euo pipefail
[ "$(id -u)" = 0 ] || { echo "Rode com sudo."; exit 1; }
systemctl disable -q --now guara-tela guara-casa guara-agente 2>/dev/null || true
rm -rf /opt/guara /etc/guara /var/lib/guara-casa /run/guara-casa /etc/systemd/system/guara-{casa,agente}.service.d
rm -f /etc/systemd/system/guara-{agente,casa,tela}.service /etc/systemd/system/guara-usb@.service
rm -f /etc/udev/rules.d/80-guara.rules /etc/tmpfiles.d/guara-casa.conf /etc/systemd/logind.conf.d/guara-energia.conf
rm -f /usr/local/bin/tarefa /usr/local/sbin/{guara-chave,guara-codigo,casa-novo-codigo,guara-usb}
systemctl daemon-reload; udevadm control --reload || true
if [ "${1:-}" = --tudo ]; then
  rm -rf /var/lib/guara
  for u in guara-casa guara-tela guara; do userdel $u 2>/dev/null || true; done
  echo "Guará removido, com as tarefas."
else echo "Guará removido. As tarefas continuam em /var/lib/guara; para apagá-las também, rode com --tudo."; fi
echo "No Home Assistant, remova a integração Guará."
