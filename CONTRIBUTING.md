# Como contribuir

Correções e ideias são bem-vindas. Para uma mudança grande, abra antes uma ideia nos relatos, para combinar o caminho.

## Antes de enviar

1. Com Docker, rode `bash testar.sh`: estilo e testes, em um contêiner descartável.
2. Se mexeu em `cartao/` ou em `tvbox/lobo.py`, gere o card de novo e confira:

   ```bash
   python cartao/gera.py
   python cartao/confere.py
   node cartao/confere_config.mjs
   node cartao/confere_frases.mjs
   ```

   `cartao/guara-card.js` é gerado: mude `modelo.js` ou `frases.txt`, e envie os dois.
3. Mudança de comportamento vem com um teste que falharia sem ela.

As mesmas conferências rodam sozinhas no GitHub, junto com os validadores do Home Assistant e do HACS.

## O que manter

- **Nada pessoal:** nem em testes, prints ou exemplos. Use nomes inventados e endereços de documentação, como
  `203.0.113.7` e `2001:db8::1`.
- **A lista do que pode é fechada:** o que `regras.py` não libera é recusado. Leia [Desenho](docs/desenho.md) antes de
  mexer nessa parte.
- **Sem dependências novas na TV box:** ela roda só com o Python e os pacotes do Debian.
- Textos e código em português; comentários explicam o porquê, não o que a linha faz.
