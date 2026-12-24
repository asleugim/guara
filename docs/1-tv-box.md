# 1. Preparar a TV box

Trocar o sistema de uma TV box pode inutilizá-la. Use uma que você possa perder, e faça a cópia de segurança do passo 2.

Já tem um computador com Debian 13 ou Ubuntu 24.04? Vá direto a [Instalar o Guará](#instalar-o-guará).

## Descobrir o chip

O nome na caixa não diz muito: o que importa é o chip. Veja no Android, em um aplicativo como o CPU-Z, ou abra a caixa e
leia o que está escrito no maior chip da placa.

- **RK3228A, RK3228B ou RK3229:** siga esta página. Foi em uma RK3229 com 1 GB que o Guará nasceu.
- **Outro chip:** procure por ele no [fórum do Armbian](https://forum.armbian.com/). O caminho até o Armbian muda; o resto
  desta página, não.

O Armbian para TV box é mantido por voluntários, sem suporte oficial. A referência para esses chips é
[este tópico do fórum](https://forum.armbian.com/topic/34923-csc-armbian-for-rk322x-tv-box-boards/). Se ele discordar
desta página, siga o tópico.

## Separar o material

- Um cartão microSD de 8 GB ou mais, de boa marca. Ele será apagado.
- Um pendrive ou outro cartão, para guardar a cópia do Android.
- Cabo de rede, teclado USB e um programa para gravar imagens, como o [balenaEtcher](https://etcher.balena.io/).
- A imagem do [Multitool](https://users.armbian.com/jock/web/rk322x/multitool/multitool.img.xz).
- A imagem do Armbian para `Rk322x-box`, nas
  [versões da comunidade](https://github.com/armbian/community/releases). Escolha a que tem `trixie` e `minimal` no nome.

## Trocar o Android pelo Armbian

1. Grave o Multitool no cartão, ponha o cartão na caixa desligada e ligue-a. O menu dele aparece na TV.
2. Escolha **Backup flash** e espere terminar. Depois, copie o arquivo do cartão para outro lugar: é o único jeito de
   voltar ao Android.
3. Escolha **Erase flash**. É isso que apaga o Android e faz a caixa ligar pelo cartão. Se o Multitool avisar que a memória
   é do tipo **NAND**, não apague: use **Install Jump Start for Armbian**.
4. Desligue, grave a imagem do Armbian no cartão e ligue de novo, com o cabo de rede e o teclado.
5. Na primeira partida, crie a senha do root e o seu usuário. Use senhas próprias, diferentes das outras.
6. Rode `sudo rk322x-config`, escolha o chip e as opções da sua placa e reinicie.
7. Atualize: `sudo apt update && sudo apt full-upgrade`.

Assim o sistema roda do cartão. Prefira o cabo de rede ao Wi-Fi: essas caixas costumam ter um Wi-Fi fraco. Se ele nem
aparecer, veja [os extras](../tvbox/extras/README.md).

Reserve um IP para a caixa no roteador e entre nela por SSH a partir do computador: `ssh seu-usuario@IP-DA-CAIXA`.

## Instalar o Guará

Tenha em mãos o IP do Home Assistant, o endereço do serviço de IA e o nome do modelo.

```bash
sudo apt install -y git
git clone https://github.com/asleugim/guara.git
cd guara/tvbox
sudo bash instalar.sh
```

O instalador pergunta:

| Pergunta | Exemplo |
| --- | --- |
| Endereço do Home Assistant | `192.168.1.10:8123` |
| Endereço do serviço de IA | `https://api.exemplo.com/v1`, ou `http://192.168.1.30:11434/v1` para um Ollama em casa |
| Modelo de IA | o nome exato que o serviço usa |
| Modelo reserva | outro modelo do mesmo serviço, usado quando o principal falha; pode ficar vazio |
| Mapa do controle remoto | vazio, ou `xplus` se a caixa for uma XPLUS |
| Chave do serviço de IA | nada aparece na tela enquanto você cola |

Sem HTTPS, o serviço de IA só é aceito pelo IP e dentro da rede de casa; do contrário, a chave e as conversas passariam
abertas pela internet.

No fim, ele mostra o **código de pareamento**, que também aparece na TV ao apertar a seta para a direita. Guarde-o para o
próximo passo.

![Página Casa na TV, com o código de pareamento](imagens/tela-codigo.png)

## Depois

| Para | Comando na TV box |
| --- | --- |
| Mudar uma resposta ou atualizar | `git pull` e `sudo bash instalar.sh` de novo; Enter mantém o que estava |
| Trocar a chave do serviço de IA | `sudo guara-chave` |
| Ver o código de pareamento | `sudo guara-codigo` |
| Criar um código novo | `sudo casa-novo-codigo` |
| Remover | `sudo bash desinstalar.sh`, ou com `--tudo` para apagar também as tarefas feitas |

Os botões de volume do controle mudam a primeira TV ligada que você liberar. Para fixar uma, rode
`sudo GUARA_TV="quarto" bash instalar.sh`, com um pedaço do nome ou do cômodo dela.

O instalador também faz o botão de energia do controle parar de desligar a caixa, porque ele não conseguiria ligá-la de
novo.

Próximo: [Ligar ao Home Assistant](2-home-assistant.md).
