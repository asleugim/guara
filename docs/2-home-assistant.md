# 2. Ligar ao Home Assistant

## Instalar a integração

**Pelo HACS:** em HACS, abra o menu de três pontos, Repositórios personalizados, cole `https://github.com/asleugim/guara`,
escolha o tipo Integração e adicione. Depois procure Guará e baixe.

**À mão:** copie a pasta `custom_components/guara` deste repositório para `custom_components/guara`, dentro da pasta de
configuração do Home Assistant, onde fica o `configuration.yaml`.

Nos dois casos, reinicie o Home Assistant.

## Parear

1. Na TV box, veja o código: seta para a direita na TV, ou `sudo guara-codigo` no terminal.
2. No Home Assistant, abra Configurações, Dispositivos e serviços, Adicionar integração e escolha **Guará**.
3. Digite o código. Em até 45 segundos ele encontra a TV box.
4. Escolha os aparelhos que o Guará pode ver e controlar. Comece com poucos: dá para mudar depois, na engrenagem da
   integração.

Na mesma tela, tudo o mais é opcional: leituras de rede e sensores que ele pode contar, a caixa de som para voz e música,
a cidade, o celular que recebe avisos e a TV que o deixa quieto enquanto reproduz algo.

Para o Guará controlar os aparelhos, ligue **Permitir controle** na página do dispositivo Guará.

## Criar o assistente

1. Abra Configurações, Assistentes de voz, Adicionar assistente.
2. Dê um nome, escolha o idioma português e, em agente de conversa, **Guará**.
3. Deixe **desligada** a opção de processar os comandos localmente primeiro. Com ela ligada, parte dos pedidos seria
   respondida pelo Home Assistant, sem passar pela lista de aparelhos do Guará.

Já dá para conversar pelo ícone do Assist, no computador e no celular.

## Pôr o card no painel

1. Copie `cartao/guara-card.js` para `www/guara/guara-card.js`, dentro da pasta de configuração do Home Assistant. Se a
   pasta `www` não existia, reinicie o Home Assistant depois de criá-la.
2. Em Configurações, Painéis, menu de três pontos, Recursos, adicione `/local/guara/guara-card.js?v=1` como módulo
   JavaScript. Se Recursos não aparecer, ligue o modo avançado no seu perfil.
3. No painel, adicione um card manual:

```yaml
type: custom:guara-card
```

O card acha sozinho as entidades do Guará, o assistente e a previsão do tempo. Se você tiver mais de uma previsão ou mais
de um assistente com o Guará, diga qual:

```yaml
type: custom:guara-card
tempo: weather.minha_cidade
pipeline_id: 01abcdefghijklmnopqrstuvwx
```

Ao trocar o arquivo por uma versão nova, aumente o número depois de `?v=`, ou o navegador continua com a antiga.

## Voz e música (opcional)

- **Voz:** precisa de um serviço de fala no Home Assistant, da caixa de som escolhida nas opções e de **Responder em voz**
  ligado.
- **Música:** precisa do Music Assistant com uma biblioteca, e a caixa também na lista de aparelhos liberados. Libere outras
  caixas do Music Assistant para escolher onde tocar. Se uma delas sai na TV em que o Guará aparece, marque-a em **Som da
  TV em que o Guará aparece**: ele liga a TV antes de tocar.

## OpenBot (opcional)

Quem usa o OpenBot pode deixar o Guará passar trabalhos a ele. Veja [a ponte](../ponte/README.md).

Próximo: [Usar](3-uso.md).
