# Extras da TV box

Nada aqui é instalado pelo `instalar.sh`. São ajustes que ajudaram em uma caixa e podem não servir à sua.

## Reiniciar sozinha quando travar

O vigia da placa reinicia a caixa se o sistema inteiro parar por meio minuto, e o outro arquivo faz o mesmo em uma falha
grave do núcleo.

```bash
sudo install -D -m 644 guara-vigia.conf /etc/systemd/system.conf.d/guara-vigia.conf
sudo install -m 644 guara-reinicio.sysctl /etc/sysctl.d/90-guara-reinicio.conf
sudo reboot
```

## Wi-Fi dos chips SSV6x5x

Muitas caixas com RK322x têm o chip SV6256P ou SSV6006, e o Armbian escolhe para ele um driver que não funciona. O
[projeto de cdhigh](https://github.com/cdhigh/armbian_sv6256p), com licença GPL-3.0, tem um que funciona. O script baixa uma
versão fixa dele e o compila; não faz parte do Guará.

```bash
sudo apt install -y dkms curl linux-headers-current-rockchip
sudo bash wifi-ssv6x5x.sh
sudo reboot
```

O nome do pacote de cabeçalhos muda com o núcleo: se esse não existir, veja o seu com `uname -r`. Não remova o `dkms`, o
compilador nem os cabeçalhos: o driver é compilado de novo a cada atualização do núcleo.

## Wi-Fi como reserva do cabo

`sudo python3 wifi-senha.py "nome da rede"` pede a senha sem mostrá-la, guarda só a chave derivada dela e testa a conexão.
Precisa do `netplan`, que o Armbian já usa. O cabo continua com preferência.
