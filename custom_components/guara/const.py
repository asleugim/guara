"""Constantes da integração Guará."""

DOMAIN = "guara"
CAMINHO = "/api/guara/ws"

CONF_CHAVE = "chave"
CONF_CODIGO = "codigo"
CONF_INFO = "info"
CONF_APARELHOS = "aparelhos"
CONF_AVISAR = "avisar"
CONF_CIDADE = "cidade"
CONF_LEITURAS = "leituras"
CONF_CAIXA = "caixa"
CONF_SOM_DA_TV = "som_da_tv"
CONF_VOLUME = "volume"
CONF_FALAR = "falar"
CONF_OPENBOT = "openbot"
CONF_PERMITIR = "permitir"
CONF_MODOS = "modos"
CONF_TV = "tv"

ESPERA_PAREAR = 45
ESPERA_PROVA = 10
ESPERA_COMANDO = 10
ESPERA_PAGINA = 60
# A TV pode levar uns dez segundos para acordar pelo cabo HDMI.
ESPERA_TV = 30
# Silêncio máximo do modelo entre dois pedaços da resposta.
ESPERA_IA = 75
BATIMENTO = 20
MAX_MENSAGEM = 256 * 1024
# Conexões que ainda não provaram a chave. Limita quem tentar esgotar o Home Assistant.
MAX_SEM_PROVA = 8

MAX_TEXTO_TAREFA = 1000
# Idas e voltas ao modelo em uma mesma resposta.
MAX_VOLTAS = 6
# Ações por minuto. Pela TV são mais, porque cada toque no controle é uma pessoa pedindo.
RITMO_IA = 12
RITMO_TV = 90

COMANDOS = frozenset({"ia", "pagina", "tarefa", "cancelar", "modelo", "aviso", "tela", "tv"})

SEM_CONTATO = "sem_contato"
SITUACOES = ["aguardando", "trabalhando", "sem_chave", SEM_CONTATO]
FINS = ["pronta", "erro", "cancelada"]
