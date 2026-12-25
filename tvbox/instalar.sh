#!/bin/bash
# Instala ou atualiza o Guará nesta TV box. Pode ser repetido: as respostas anteriores viram a sugestão.
# Sem perguntas: GUARA_HA=... GUARA_URL=... GUARA_MODELO=... sudo -E bash instalar.sh
set -euo pipefail
cd "$(dirname "$0")"
erro() { echo "Erro: $*" >&2; exit 1; }
[ "$(id -u)" = 0 ] || erro "rode com sudo."
[ -d /run/systemd/system ] || erro "este sistema não usa systemd."
command -v apt-get >/dev/null || erro "este instalador é para sistemas da família Debian, como o Armbian."

export DEBIAN_FRONTEND=noninteractive
faltam=(); for p in python3 python3-pil fonts-ibm-plex kbd; do dpkg -s "$p" >/dev/null 2>&1 || faltam+=("$p"); done
if [ ${#faltam[@]} -gt 0 ]; then
  echo "Instalando: ${faltam[*]}"
  apt-get -o DPkg::Lock::Timeout=300 update -qq
  # A fonte da tela fica fora da seção main, e nem todo Debian liga as outras.
  for p in "${faltam[@]}"; do
    [ -n "$(apt-cache show "$p" 2>/dev/null)" ] || erro "o apt não achou o pacote $p. Confira a internet e se a seção contrib (no Ubuntu, multiverse) está ligada em /etc/apt."
  done
  apt-get -o DPkg::Lock::Timeout=300 install -y -qq --no-install-recommends "${faltam[@]}" >/dev/null
fi
python3 -c 'import sys; sys.exit(sys.version_info < (3, 12))' || erro "o Guará precisa do Python 3.12 ou mais novo (Debian 13, Ubuntu 24.04)."
python3 -c 'import ctypes; ctypes.CDLL("libcrypto.so.3")' || erro "falta o OpenSSL 3 (pacote libssl3)."

conf=/etc/guara/guara.conf
guardado() { [ -f "$conf" ] && sed -n "s/^$1=//p" "$conf" | tail -1 || true; }
# pergunta VARIÁVEL "texto" "padrão": a variável de ambiente vence; depois vêm o teclado e o que já estava guardado.
pergunta() {
  local valor=${!1-} padrao; padrao=$(guardado "$1"); padrao=${padrao:-$3}
  if [ -z "${!1+x}" ]; then
    if [ -t 0 ]; then read -rp "$2${padrao:+ [$padrao]}: " valor; fi
    valor=${valor:-$padrao}
  fi
  printf -v "$1" %s "${valor//[[:space:]]/}"
}
pergunta GUARA_HA "Endereço do Home Assistant na rede (IP:porta, por exemplo 192.168.1.10:8123)" ""
pergunta GUARA_URL "Endereço do serviço de IA, compatível com a API da OpenAI (termina quase sempre em /v1)" ""
pergunta GUARA_MODELO "Modelo de IA, como o serviço o chama" ""
pergunta GUARA_RESERVA "Modelo reserva, se o principal falhar (Enter deixa sem)" ""
pergunta GUARA_CONTROLE "Mapa do controle remoto: xplus, ou Enter para o do próprio Linux" ""
GUARA_TV=${GUARA_TV-$(guardado GUARA_TV)}

[[ $GUARA_HA == *:* ]] || GUARA_HA=$GUARA_HA:8123
# Confere tudo antes de gravar; devolve os endereços da casa que cada serviço vai poder alcançar: na
# primeira linha os da ligação com o Home Assistant, na segunda os do agente.
liberados=$(GUARA_URL=$GUARA_URL python3 -I -B - "$PWD" "$GUARA_HA" "$GUARA_URL" "$GUARA_MODELO" "$GUARA_RESERVA" "$GUARA_CONTROLE" "$GUARA_TV" <<'PY'
import ipaddress, re, sys
pasta, ha, url, modelo, reserva, controle, tv = sys.argv[1:]
sys.path.insert(0, pasta)
def sai(m): print("Erro: " + m, file=sys.stderr); sys.exit(1)
ip, _, porta = ha.partition(":")
try: alvo = ipaddress.IPv4Address(ip); assert 0 < int(porta) < 65536
except (ValueError, AssertionError): sai("o Home Assistant precisa ser um IP e uma porta, como 192.168.1.10:8123.")
if not alvo.is_private: sai("o Home Assistant precisa estar na rede de casa.")
try:
    import agente
    host = agente.servico(url)[0].partition(":")[0]
except ValueError as e: sai(f"{e}.")
if not agente.NOME_MODELO.fullmatch(modelo): sai("falta o nome do modelo de IA, ou ele tem um caractere que não serve.")
if reserva and not agente.NOME_MODELO.fullmatch(reserva): sai("o nome do modelo reserva tem um caractere que não serve.")
if controle not in ("", "xplus"): sai("o mapa do controle só pode ser xplus ou vazio.")
if not re.fullmatch(r"[\w .\-]{0,60}", tv): sai("GUARA_TV tem um caractere que não serve.")
lista = []
try: lista.append(str(ipaddress.IPv4Address("127.0.0.1" if host == "localhost" else host)))
except ValueError: pass
# Sem o systemd-resolved, os nomes são resolvidos direto no roteador, que também fica na rede bloqueada.
try: linhas = open("/etc/resolv.conf").read().splitlines()
except OSError: linhas = []
for l in linhas:
    p = l.split()
    if len(p) > 1 and p[0] == "nameserver":
        try: lista.append(str(ipaddress.IPv4Address(p[1])))
        except ValueError: pass
print(" ".join(dict.fromkeys(i for i in [ip, *lista] if not i.startswith("127."))))
# O agente lê páginas da internet, então não alcança o Home Assistant nem o próprio aparelho, fora o que está na lista.
print(" ".join(dict.fromkeys(["127.0.0.53", *lista])))
PY
)

for u in guara guara-tela guara-casa; do
  casa=/nonexistent; [ $u = guara ] && casa=/var/lib/guara
  id $u >/dev/null 2>&1 || useradd --system --user-group --home-dir $casa --shell /usr/sbin/nologin $u
done
dono=${SUDO_USER:-}; if [ -n "$dono" ] && [ "$dono" != root ]; then usermod -aG guara "$dono"; fi

install -d -m 755 /opt/guara
install -d -m 700 /etc/guara
install -d -o guara -g guara -m 2750 /var/lib/guara /var/lib/guara/trabalhos
install -d -o guara -g guara -m 2770 /var/lib/guara/fila
install -m 644 agente.py casa.py casa_tv.py cec.py controle.py lobo.py paineis.py tela.py /opt/guara/
install -m 755 comandos/tarefa /usr/local/bin/tarefa
install -m 755 comandos/guara-chave comandos/guara-codigo comandos/casa-novo-codigo comandos/guara-usb /usr/local/sbin/
install -m 644 servicos/*.service /etc/systemd/system/
install -m 644 servicos/80-guara.rules /etc/udev/rules.d/80-guara.rules
install -D -m 644 servicos/guara-energia.conf /etc/systemd/logind.conf.d/guara-energia.conf
install -m 644 servicos/guara-casa.tmpfiles /etc/tmpfiles.d/guara-casa.conf
systemd-tmpfiles --create /etc/tmpfiles.d/guara-casa.conf

umask 077
printf '%s\n' "# Respostas do instalador. Depois de mudar aqui, rode o instalador de novo." \
  "GUARA_HA=$GUARA_HA" "GUARA_URL=$GUARA_URL" "GUARA_MODELO=$GUARA_MODELO" "GUARA_RESERVA=$GUARA_RESERVA" \
  "GUARA_CONTROLE=$GUARA_CONTROLE" "GUARA_TV=$GUARA_TV" > $conf.novo
mv $conf.novo $conf
[ -e /etc/guara/chave ] || install -m 600 /dev/null /etc/guara/chave
umask 022
{ read -r da_casa; read -r do_agente; } <<< "$liberados"
install -d -m 755 /etc/systemd/system/guara-{casa,agente}.service.d
printf '[Service]\nIPAddressAllow=%s\n' "$da_casa" > /etc/systemd/system/guara-casa.service.d/rede.conf
printf '[Service]\nIPAddressAllow=%s\n' "$do_agente" > /etc/systemd/system/guara-agente.service.d/rede.conf

systemctl daemon-reload
systemctl reload systemd-logind 2>/dev/null || true
udevadm control --reload; udevadm trigger --action=change --subsystem-match=input || true
# Em casa, sem TLS, o serviço costuma dispensar a chave; o Guará só começa se houver alguma.
if [ ! -s /etc/guara/chave ]; then
  if [[ $GUARA_URL == http://* ]]; then printf sem-chave-local > /etc/guara/chave
  elif [ -t 0 ]; then /usr/local/sbin/guara-chave || true; fi
fi

ligar=(guara-agente guara-casa)
if [ -e /dev/fb0 ]; then ligar+=(guara-tela); else systemctl disable -q --now guara-tela 2>/dev/null || true; echo "Não achei saída de vídeo (/dev/fb0): o Guará vai funcionar sem a tela."; fi
systemctl enable -q "${ligar[@]}"
systemctl restart "${ligar[@]}"
sleep 5
echo; echo "Instalado."
for s in "${ligar[@]}"; do printf '  %-13s %s\n' "$s" "$(systemctl is-active "$s" || true)"; done
[ -s /etc/guara/chave ] || echo "Falta a chave do serviço de IA: rode sudo guara-chave"
guara-codigo || true
