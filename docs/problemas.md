# Problemas comuns

O registro de cada parte da TV box ajuda em quase todos os casos. Ele não guarda conversas, a chave nem o código.

```bash
systemctl status guara-agente guara-casa guara-tela
journalctl -u guara-casa -n 50
```

| O que acontece | O que fazer |
| --- | --- |
| O instalador não acha o pacote `fonts-ibm-plex` | Ligue a seção `contrib` do Debian, ou `multiverse` do Ubuntu, em `/etc/apt`, e rode de novo |
| O instalador pede Python 3.12 | O sistema é antigo: grave uma imagem do Armbian com `trixie` no nome |
| A TV fica no terminal ou apagada | Veja `journalctl -u guara-tela -n 20`. Se ele reclamar do tamanho, a imagem precisa de 1600x900 ou mais: em `/boot/armbianEnv.txt`, acrescente `video=HDMI-A-1:1600x900@60` à linha `extraargs=`, ou crie a linha, e reinicie |
| "O Guará não apareceu em 45 segundos" | Confira o IP do Home Assistant rodando o instalador de novo, e se os dois estão na mesma rede. O Guará fala com ele em HTTP; se o seu só atende em HTTPS, não vai conectar |
| O código não confere | `sudo casa-novo-codigo` e, na integração, Reconfigurar |
| "Falta a chave do modelo" | `sudo guara-chave` |
| Ele conversa, mas não aciona nada | Ligue **Permitir controle** e confira a lista na engrenagem da integração |
| Um aparelho não aparece na lista | Só entram luzes, TVs, som e interruptores de modelo (`template`), e nunca o que tem câmera, sirene, fechadura ou alarme |
| O card diz que falta um assistente | Crie um em Configurações, Assistentes de voz, com o agente Guará |
| O card não aparece depois de atualizar | Aumente o número depois de `?v=` no recurso e recarregue a página |
| Demora para responder | Quase sempre é o serviço de IA. Escolha um modelo mais rápido na lista **Modelo** ou configure um reserva |
| O modelo responde, mas nunca usa os aparelhos | Ele não sabe usar ferramentas (*tool calling*): escolha outro |

Ao abrir um aviso de problema no GitHub, a opção Baixar diagnóstico, na página da integração, oculta a chave e os nomes
dos aparelhos. Leia o arquivo antes de publicar.
