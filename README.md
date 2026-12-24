# Guará

Um assistente de casa que mora em uma TV box velha. Ele conversa em português pelo Home Assistant, cuida das luzes, TVs
e música que você liberar, faz tarefas com inteligência artificial e aparece na TV como um lobo-guará em pontos.

![Tela inicial do Guará na TV: o lobo, a hora, o tempo e a situação da casa](docs/imagens/tela-inicio.png)

No Home Assistant, ele aparece em um card, onde você conversa com ele (casa e dados de exemplo):

![Card do Guará no painel do Home Assistant: o lobo, uma conversa sobre as luzes e as sugestões](docs/imagens/home-assistant.png)

**In English:** Guará is a Portuguese-speaking home assistant agent. A cheap Armbian TV box runs the AI agent and draws a
pixel-art maned wolf on the TV; a Home Assistant custom integration decides what it may see or control. It works with
any OpenAI-compatible service that supports tool calling, including local ones. The interface and guides are in
Brazilian Portuguese.

## Como funciona

| Parte | Onde roda | O que faz |
| --- | --- | --- |
| Integração (`custom_components/guara`) | Home Assistant | Conduz a conversa e confere cada pedido contra a lista de aparelhos que você liberou |
| Programas da TV box (`tvbox`) | TV box com Armbian | Falam com o serviço de IA, fazem as tarefas e desenham a tela |
| Card (`cartao`) | Painel do Home Assistant | O lobo, a conversa e as sugestões |

A TV box é quem se conecta ao Home Assistant. Ela não recebe senha nem token da casa, e o Guará não abre nenhuma porta
nela.

## O que você precisa

- Home Assistant 2026.12 ou mais novo, com um IP fixo na rede de casa e atendendo em HTTP nela.
- Uma TV box que rode Armbian, com 1 GB de memória, ou outro computador com Debian 13 ou Ubuntu 24.04. Foi feito e usado em
  uma caixa com chip RK3229.
- Um serviço de IA compatível com a API da OpenAI, com um modelo que saiba usar ferramentas (*tool calling*). Serve um
  serviço pago, com chave, ou um local, como o Ollama, em outro computador da casa.

## Passo a passo

1. [Preparar a TV box](docs/1-tv-box.md): trocar o Android pelo Armbian e instalar o Guará.
2. [Ligar ao Home Assistant](docs/2-home-assistant.md): instalar a integração, parear, criar o assistente e pôr o card.
3. [Usar](docs/3-uso.md): o que ele faz e como pedir.

Se algo não funcionar, veja [Problemas comuns](docs/problemas.md).

## Privacidade e segurança

- O serviço de IA que você escolher **lê o texto das conversas**, o nome e o estado dos aparelhos liberados e, quando
  você pergunta, as leituras e memórias ligadas à pergunta. Com um serviço local, isso não sai de casa.
- A chave do serviço fica só na TV box, em um arquivo que só o root lê.
- Só luzes, tocadores de mídia e interruptores de modelo (`template`) podem ser controlados. Aparelhos com câmera,
  sirene, fechadura ou alarme são recusados mesmo se forem escolhidos.
- Uma conversa que leu uma página da internet não aciona a casa, e o contrário também vale.

As escolhas e os limites conhecidos estão em [Desenho](docs/desenho.md).

## Testar o código

Com Docker, `bash testar.sh` roda estilo e testes em um contêiner descartável. As sugestões do card têm conferências
próprias: `python cartao/gera.py`, `python cartao/confere.py`, `node cartao/confere_frases.mjs` e
`node cartao/confere_config.mjs`.

Para mudar algo, veja [Como contribuir](CONTRIBUTING.md). Falhas de segurança vão pelo [canal privado](SECURITY.md).

## Licença

[MIT](LICENSE). O projeto é feito nas horas vagas e não tem garantia nem suporte. Não tem ligação com o Home Assistant, o
Armbian ou os fabricantes citados.
