# Ponte com o OpenBot

Opcional. Deixa o Guará entregar trabalhos a um agente do OpenBot que rode em Docker, no mesmo servidor do Home Assistant.
A ponte escuta em um arquivo de soquete, sem porta na rede, e aceita só listar agentes, pedir, esperar e parar tarefa.

1. No OpenBot, crie o agente **Guará Orchestrator**.
2. Crie a conexão só para ele, com uma tarefa por vez e teto de gasto, e reinicie o OpenBot. A chave fica dentro do
   contêiner e não é mostrada. O comando supõe que o contêiner se chama `openbot`:

   ```bash
   docker exec openbot node /opt/OpenBot/app/resources/cli/openbot-mcp.mjs grant guara ID-DO-AGENTE --max-concurrent 1 --budget-usd 5
   ```

   Para cancelar o acesso, use `revoke guara` no lugar de `grant` e do que vem depois.
3. Com a conta que usa o Docker, e a pasta de configuração do Home Assistant no lugar do exemplo:

   ```bash
   bash instalar_ponte.sh /caminho/da/config
   ```

   Essa conta precisa poder escrever na pasta, e o Home Assistant precisa conseguir abrir o soquete criado nela.
4. No Home Assistant, ligue **Usar o OpenBot**.

`journalctl --user -u guara-ponte` mostra o registro, sem o texto dos pedidos.
