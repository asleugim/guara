#!/usr/bin/env python3
"""Guarda a senha do Wi-Fi de reserva. Com sudo, na TV box: python3 wifi-senha.py "nome da rede\""""
import getpass, hashlib, json, os, shutil, subprocess, sys, time
from pathlib import Path
ARQ = "/etc/netplan/30-wifi-reserva.yaml"
if len(sys.argv) != 2: sys.exit('Uso: sudo python3 wifi-senha.py "nome da rede"')
rede = sys.argv[1]
if os.geteuid(): sys.exit("Rode com sudo.")
if not shutil.which("netplan"): sys.exit("Este sistema não usa o netplan; configure o Wi-Fi com armbian-config.")
placa = next((p.name for p in Path("/sys/class/net").glob("wl*")), None)
if not placa: sys.exit("Não achei placa de Wi-Fi.")
senha = getpass.getpass(f"Senha do Wi-Fi {rede} (nada aparece na tela): ")
if not 8 <= len(senha) <= 63: sys.exit("A senha de Wi-Fi tem de 8 a 63 caracteres. Nada foi salvo.")
# Guarda só a chave derivada (PSK): ela serve para esta rede, mas não revela a senha digitada.
psk = hashlib.pbkdf2_hmac("sha1", senha.encode(), rede.encode(), 4096, 32).hex(); del senha
# Sem macaddress: com outro endereço físico o chip não recebe as respostas do roteador e nunca conecta.
conteudo = f"""network:
  version: 2
  renderer: networkd
  wifis:
    {placa}:
      optional: true
      dhcp4: true
      dhcp4-overrides: {{route-metric: 600}}
      dhcp6: false
      access-points:
        {json.dumps(rede)}:
          auth: {{key-management: psk, password: "{psk}"}}
"""
antigo = open(ARQ).read() if os.path.exists(ARQ) else None
def grava(txt):
    if txt is None: os.path.exists(ARQ) and os.unlink(ARQ); return
    fd = os.open(ARQ + ".novo", os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f: f.write(txt)
    os.replace(ARQ + ".novo", ARQ)
grava(conteudo)
if subprocess.run(["netplan", "generate"], capture_output=True).returncode:
    grava(antigo); sys.exit("A configuração não foi aceita. Voltei a anterior.")
subprocess.run(["netplan", "apply"], capture_output=True)
print("Senha guardada. Conectando", end="", flush=True)
for _ in range(20):
    time.sleep(2); print(".", end="", flush=True)
    ip = subprocess.run(["ip", "-4", "-br", "addr", "show", placa], capture_output=True, text=True).stdout.split()
    if len(ip) > 2: print(f"\nConectou ao Wi-Fi {rede}, endereço {ip[2].split('/')[0]}."); break
else: print("\nAinda não conectou. Pode ser a senha: rode de novo para corrigir.")
