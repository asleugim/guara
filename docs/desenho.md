# Desenho

## Objetivo

Conversar com o Guará pelo Home Assistant, inclusive no celular, e deixar que ele controle luzes, TVs e música sem
que um texto da internet, um erro do modelo ou uma TV box comprometida alcance o resto da casa.

## Caminhos avaliados

| Caminho | Por que ficou de fora |
| --- | --- |
| Dar à TV box um token do Home Assistant | O token alcança tudo que a conta alcança, e a TV box lê páginas da internet. |
| Usar a lista do Assist | Ela costuma ter muito mais do que luzes e TVs, como interruptores que param serviços do servidor. |
| Plugin de conversa pronto, falando direto com o serviço de IA | Não junta a TV, as tarefas e os avisos, e não separa casa de internet. |
| Abrir o MCP do OpenBot na rede | Exigiria endereço público com HTTPS, e a chave ficaria exposta fora do servidor. |
| **Plugin próprio, com a TV box conectando** | Escolhido: o Home Assistant decide tudo, e a TV box só leva o texto ao modelo. |

## Quem decide o quê

O Home Assistant conduz a conversa e confere cada pedido. O modelo só pode chamar estas ferramentas: ver aparelhos, ver a previsão do tempo (sem o nome do lugar),
controlar um aparelho, tocar uma música da biblioteca, ver as leituras da rede e dos servidores, ler uma página
pública e, se liberado, pedir, ver ou parar um trabalho no OpenBot. A TV box aceita só os comandos de `const.COMANDOS`; nenhum executa
programa.

## Proteções

1. **Lista do dono.** Só os aparelhos escolhidos na integração são vistos ou acionados.
2. **Proibidos sempre**, mesmo se estiverem na escolha guardada: tudo que não é luz, tocador de mídia ou interruptor
   de modelo (`template`), além de grupos, disfarces de interruptor, itens ocultos ou de configuração, e tudo que
   pertence a um aparelho com câmera, sirene, fechadura ou alarme. A regra é conferida de novo a cada pedido.
3. **Interruptor geral.** "Permitir controle da casa" corta a conversa e a TV na hora, e o Guará não o alcança.
4. **Casa e internet separadas.** O primeiro uso decide o lado da conversa. Quem leu uma página não vê nem aciona
   aparelhos; quem acionou não abre páginas, para não levar dados da casa para fora.
5. **Ritmo e registro.** Há limite de pedidos por minuto, e cada pedido entra no histórico do aparelho.
6. **Rede e servidores só para ler.** O Guará conta como estão os itens escolhidos em "Internet, rede e servidores",
   e não há ação que os altere. Celular, presença e tudo que tenha endereço de rede ou de aparelho ficam de fora,
   mesmo se escolhidos. Ler não depende de "Permitir controle", e quem leu não abre páginas na mesma conversa.
7. **Voz só de saída.** Com "Responder em voz" ligado, a resposta também toca na caixa escolhida. Antes, saem dela
   endereços e chamados como "ok Google", para que uma página lida não dê ordens a outro assistente da sala.
8. **Música só da biblioteca da casa.** Toca apenas itens guardados no Music Assistant e só em caixas que estejam entre os
   aparelhos liberados: a que a pessoa disser ou, sem isso, a escolhida para a voz. O modelo recebe o nome do que começou e, quando não acha, os nomes das
   playlists.
9. **OpenBot em um terceiro lado.** Só existe com "Usar o OpenBot" ligado. O pedido leva apenas o que a pessoa disse:
   quem já usou a casa ou leu uma página não pede nada ao OpenBot naquela conversa, e quem falou com ele não vê a casa.
   A resposta é só mostrada e lida, nunca aciona nada. O pedido vai sempre ao agente **Guará Orchestrator**, achado pelo
   nome exato, um de cada vez. O plugin fala com uma ponte por um arquivo de soquete no próprio servidor, sem porta na
   rede; ela aceita só listar agentes, pedir, esperar e parar tarefa. A chave fica no OpenBot e quem a lê é o comando
   oficial dele: não passa pelo Home Assistant, pela TV box nem pelo modelo.
10. **Memória simples e do lado da casa.** Um arquivo SQLite com busca FTS5, em `.storage/guara.memoria.db`, que só a
    conta do Home Assistant lê e que entra nos backups dele. Cada pergunta leva ao modelo no máximo oito memórias. Quem
    leu uma página ou falou com o OpenBot não lê nem grava, para um site não plantar uma lembrança. O que parece senha,
    chave, cartão ou CPF é recusado. O texto não vai para o estado das entidades, o histórico nem o diagnóstico.
11. **Modos no código, não no modelo.** Volume da noite e silêncio durante a TV são regras do plugin; só o tamanho da
    resposta depende de o modelo obedecer. O cinema acaba 2 minutos depois de a TV parar, porque algumas TVs piscam no meio do
    vídeo, e uma pausa maior que isso solta os lembretes que esperavam. Se o Home Assistant reiniciar no meio, eles não
    são falados, mas continuam no sino.
12. **Conferir é só ler.** `conferir_a_casa` cruza as leituras no código e entrega ao modelo só o que foge do normal,
    com limites acima do dia a dia da casa. Ela não aciona nada: a rotina é executada por `controlar_aparelho`, com as
    regras de sempre. Seguir a rotina à risca depende do modelo; o que ele alcança, não.
13. **O diagnóstico roda no Home Assistant.** Um assistente parado não avisa que parou. A TV box só manda leituras de
    si mesma; os limites ficam no plugin. Os 5 minutos evitam aviso a cada reinício ou troca do cabo para o Wi-Fi.
14. **Hábito é conta, não modelo.** Vale a primeira vez que liga e a última que desliga em cada dia, que vira às 5h.
    Horário idêntico todo dia é ignorado, porque já é automação de outro aplicativo. O Guará nunca cria automação: o card
    usa o mesmo caminho do editor do Home Assistant, que exige administrador.
15. **CEC direto, sem programa novo.** A integração `hdmi_cec` do Home Assistant exigiria um adaptador no servidor. Muitas TV
    boxes já têm um: `cec.py` fala com `/dev/cec0` e só liga a TV e troca a entrada. O serviço enxerga só esse dispositivo.
    Para o resto, o Home Assistant já controla as TVs pela rede.
16. **Conexão.** Código de 128 bits, prova dos dois lados, AES-256-CBC com selo HMAC-SHA256 e contador contra
   repetição, só pela rede local. Na TV box, o serviço da casa tem usuário próprio: o agente que lê a internet não
   alcança a chave nem a página de controle.

## Na TV box

Três serviços, três usuários: `guara-agente` lê a internet e faz as tarefas, `guara-casa` fala com o Home Assistant e
`guara-tela` desenha. O primeiro recusa, no próprio código, abrir páginas em endereços que não sejam públicos. Os
dois primeiros também são limitados pelo systemd: na rede da casa, só alcançam os endereços que o instalador liberou, que
são o serviço de IA, se for local, e o servidor de nomes; o segundo alcança também o Home Assistant. A chave de IA chega aos dois primeiros pelo
systemd, sem que o arquivo fique legível para eles.

## Limites conhecidos

- O código do Guará não passou por auditoria de segurança externa.
- A memória não é cifrada: a chave teria de ficar no mesmo servidor. Quem administra o servidor pode lê-la.
- A recusa de segredos reconhece formatos comuns; uma senha escrita como frase qualquer passa.
- Mostrar na TV vale só para a TV em que a TV box está ligada.
- Hábitos dependem dos dias que o Home Assistant guarda, dez por padrão, e não distinguem dia útil de fim de semana.
- Lembrete não se repete: cada um avisa uma vez.
- O que o agente do OpenBot pode fazer depende da configuração dele no OpenBot, não deste plugin.
- A conta do servidor que roda a ponte já controla o Docker; a ponte não aumenta o alcance dela.
- O serviço de IA vê o texto das conversas, o nome e o estado dos aparelhos liberados e,
  quando você pergunta, as leituras escolhidas, o resumo do dia e as memórias ligadas à pergunta. A cidade só vai se for preenchida nas opções. O serviço de fala recebe o texto que será dito. Presença,
  câmera, localização e título do que está tocando não são enviados.
- Interruptores de modelo entram na lista porque servem para ligar TVs por infravermelho. Ao marcar um, confira o que ele aciona.
- Quem tem acesso físico à TV e ao controle remoto pode usar os aparelhos liberados.
- O código aparece na TV enquanto falta parear. Quem o ler e estiver na rede poderia se passar pela TV box, com
  alcance só aos aparelhos liberados. `casa-novo-codigo` o troca.

## Modelo reserva

Fica só na TV box, na conversa (`casa.py`, `pensa`) e nas tarefas (`agente.py`, `passo_ia`); o Home Assistant não sabe da troca. Se o modelo escolhido dá erro, a mesma
pergunta vai na hora ao reserva (`GUARA_RESERVA`, em `/etc/guara/guara.conf`). Se fica calado, a troca vem aos 30 s, porque há
serviço que leva mais de 20 s para começar em qualquer modelo, e trocar antes só recomeçaria a espera. Depois da primeira palavra
não há troca. Na conversa, quem falhou passa 10 minutos atrás do reserva. Na tarefa, a
espera é de 60 s, porque ninguém está aguardando a voz, e quem respondeu segue nela até o fim; o histórico e a TV mostram
o modelo que de fato respondeu.
