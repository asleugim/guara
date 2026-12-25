# 3. Usar

Fale com ele pelo card, pelo Assist ou por qualquer aparelho de voz do Home Assistant.

## Casa

- **Aparelhos:** "apague a luz da sala", "deixe o abajur em 30%", "o que está ligado?".
- **TVs:** além de ligar, desligar e volume, "abra a Netflix na TV da sala" troca o aplicativo ou a entrada, só entre os que
  a própria TV informa.
- **Mostrar na TV:** "mostre você na TV" liga a TV em que a caixa está e troca para a entrada dela pelo cabo HDMI. A TV
  precisa ter o HDMI-CEC ligado; cada marca dá um nome a ele.
- **Conferir a casa:** em "estou indo dormir", "vou sair" ou "cheguei", ele olha tudo de uma vez: o que ficou ligado, a
  internet, os serviços, a chuva das próximas 12 horas e os lembretes. Se houver uma rotina para o momento na lista
  Rotinas, faz só o que ela manda; sem rotina, conta o que achou e pergunta.
- **Rede e sensores:** ele conta como estão as leituras escolhidas, sem poder alterá-las.
- **O que aconteceu:** "o que aconteceu ontem?" usa o histórico do próprio Home Assistant.

## Voz e música

- Com **Responder em voz** ligado, as respostas também tocam na caixa escolhida.
- "Toque tal música" procura na biblioteca do Music Assistant. Dizendo onde ("na TV do quarto"), toca em outra caixa
  liberada.
- **Modos automáticos:** das 22h às 7h ele fala baixo, em uma frase, e deixa o fim das tarefas só nas notificações.
  Enquanto a TV escolhida reproduz algo, não fala avisos; os lembretes esperam ela parar por 2 minutos.

## Memória

"Lembre que..." guarda preferências, fatos, rotinas e lembretes. As quatro listas aparecem em Listas de tarefas, no Home
Assistant, para ver, corrigir e apagar. Ele recusa o que parece senha, chave, cartão ou CPF.

## Hábitos

Ele procura no histórico luzes e TVs ligadas ou desligadas em horário parecido e o card sugere uma automação por vez. Só
um administrador consegue criá-la, com um toque; recusada, não volta por 30 dias.

## Tarefas

São trabalhos que ele faz sozinho na TV box, como pesquisar em páginas públicas e escrever textos e páginas. A tela mostra
cada passo.

![Tela de uma tarefa: o código que o Guará está escrevendo](imagens/tela-tarefa.png)

- **No terminal da TV box:** `tarefa "faça uma página sobre o lobo-guará"`, `tarefa ver`, `tarefa lista` e
  `tarefa cancelar`.
- **Em automações:** a ação `guara.enviar_tarefa`, com o campo `texto`. O evento **Fim de tarefa** avisa quando termina.

Os arquivos ficam em `/var/lib/guara/trabalhos`. O agente não executa programas nem alcança a rede da casa.

## Na TV

Com o controle remoto da caixa ou um teclado: direita abre a página Casa, Menu troca o modelo, Vol+ e Vol− mudam o volume da
TV, Mudo liga e desliga a voz, Apagar apaga as luzes liberadas e os números de 1 a 9 brincam com o lobo. Se o controle não
responder, use um teclado USB; o mapa de cada controle é diferente.

## Ele confere a si mesmo

A cada minuto ele olha contato, temperatura, cartão, partes paradas, chave e modelo. O que durar 5 minutos vira
notificação, uma vez só, e aparece no sensor **Problema**. "Você está bem?" confere na hora.

## Mudar as sugestões do card

Elas ficam em `cartao/frases.txt`. Depois de mudar, rode `python cartao/gera.py` e `node cartao/confere_frases.mjs`, e
copie o `guara-card.js` de novo.
