"""Pareamento e escolha dos aparelhos pela tela do Home Assistant."""

from __future__ import annotations

from typing import Any

from homeassistant.config_entries import (
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlow,
)
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.selector import (
    EntitySelector,
    EntitySelectorConfig,
    NumberSelector,
    NumberSelectorConfig,
    TextSelector,
)
import voluptuous as vol

from . import regras, sistemas, voz
from .conexao import central
from .const import (
    CONF_APARELHOS,
    CONF_AVISAR,
    CONF_CAIXA,
    CONF_CHAVE,
    CONF_CIDADE,
    CONF_CODIGO,
    CONF_FALAR,
    CONF_INFO,
    CONF_LEITURAS,
    CONF_MODOS,
    CONF_OPENBOT,
    CONF_PERMITIR,
    CONF_SOM_DA_TV,
    CONF_TV,
    CONF_VOLUME,
    DOMAIN,
)
from .leitura import Info, texto
from .protocolo import CodigoInvalido, chave_de


def _formulario(hass: HomeAssistant, atuais: dict[str, Any]) -> vol.Schema:
    """As listas oferecem só o que as regras deixam; o resto nem aparece."""
    possiveis, legiveis = regras.candidatos(hass), sistemas.candidatas(hass)

    def varios(campo: str, lista: list[str]) -> dict[vol.Optional, EntitySelector]:
        marcados = [e for e in atuais.get(campo, []) if e in lista]
        return {
            vol.Optional(campo, default=marcados): EntitySelector(
                EntitySelectorConfig(include_entities=lista, multiple=True)
            )
        }

    def um(campo: str, filtro: EntitySelectorConfig) -> dict[vol.Optional, EntitySelector]:
        sugerido = {"suggested_value": atuais.get(campo)}
        return {vol.Optional(campo, description=sugerido): EntitySelector(filtro)}

    return vol.Schema(
        {
            **varios(CONF_APARELHOS, possiveis),
            **varios(CONF_LEITURAS, legiveis),
            **um(CONF_CAIXA, EntitySelectorConfig(include_entities=voz.caixas(hass))),
            vol.Optional(
                CONF_VOLUME, default=atuais.get(CONF_VOLUME, voz.VOLUME_PADRAO)
            ): NumberSelector(
                NumberSelectorConfig(min=5, max=100, step=5, unit_of_measurement="%")
            ),
            **um(
                CONF_SOM_DA_TV,
                EntitySelectorConfig(domain="media_player", integration="music_assistant"),
            ),
            **um(CONF_TV, EntitySelectorConfig(domain="media_player", device_class="tv")),
            vol.Optional(
                CONF_CIDADE, description={"suggested_value": atuais.get(CONF_CIDADE)}
            ): TextSelector(),
            **um(CONF_AVISAR, EntitySelectorConfig(domain="notify", integration="mobile_app")),
        }
    )


def _escolha(hass: HomeAssistant, entrada: dict[str, Any]) -> dict[str, Any]:
    """O que vai para a configuração, conferido de novo."""
    escolha: dict[str, Any] = {
        CONF_APARELHOS: [e for e in entrada[CONF_APARELHOS] if regras.alcancavel(hass, e)]
    }
    if lidas := [e for e in entrada.get(CONF_LEITURAS, []) if sistemas.legivel(hass, e)]:
        escolha[CONF_LEITURAS] = lidas
    if (caixa := entrada.get(CONF_CAIXA)) in voz.caixas(hass):
        escolha |= {CONF_CAIXA: caixa, CONF_VOLUME: int(entrada[CONF_VOLUME])}
    if som := entrada.get(CONF_SOM_DA_TV):
        escolha[CONF_SOM_DA_TV] = som
    if tv := entrada.get(CONF_TV):
        escolha[CONF_TV] = tv
    if cidade := texto(entrada.get(CONF_CIDADE), 60).strip():
        escolha[CONF_CIDADE] = cidade
    if avisar := entrada.get(CONF_AVISAR):
        escolha[CONF_AVISAR] = avisar
    return escolha


class GuaraConfigFlow(ConfigFlow, domain=DOMAIN):
    """Pede o código que o Guará mostra na TV e, depois, os aparelhos."""

    VERSION = 1

    def __init__(self) -> None:
        self._dados: dict[str, Any] = {}

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> GuaraOptionsFlow:
        """Tela de ajustes."""
        return GuaraOptionsFlow()

    async def _pareia(
        self, passo: str, user_input: dict[str, Any] | None
    ) -> Info | ConfigFlowResult:
        """Confere o código e espera a TV box provar que é ela."""
        # Abre a porta já na primeira tela, para a TV box parar de receber "não encontrado".
        casa = central(self.hass)
        erros: dict[str, str] = {}
        if user_input is not None:
            try:
                chave = chave_de(user_input[CONF_CODIGO])
                info = await casa.espera_tv(chave)
            except CodigoInvalido:
                erros[CONF_CODIGO] = "codigo_invalido"
            except TimeoutError:
                erros["base"] = "tv_nao_apareceu"
            else:
                self._dados = {CONF_CHAVE: chave.hex(), CONF_INFO: info.guarda()}
                return info
        return self.async_show_form(
            step_id=passo, data_schema=vol.Schema({vol.Required(CONF_CODIGO): str}), errors=erros
        )

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Primeiro pareamento."""
        fim = await self._pareia("user", user_input)
        if not isinstance(fim, Info):
            return fim
        await self.async_set_unique_id(fim.guara)
        self._abort_if_unique_id_configured()
        return await self.async_step_aparelhos()

    async def async_step_aparelhos(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Quais aparelhos o Guará alcança."""
        if user_input is not None:
            opcoes = _escolha(self.hass, user_input) | {CONF_PERMITIR: True}
            return self.async_create_entry(title="Guará", data=self._dados, options=opcoes)
        return self.async_show_form(
            step_id="aparelhos",
            data_schema=_formulario(self.hass, {CONF_APARELHOS: regras.sugeridos(self.hass)}),
        )

    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Troca do código, sem perder os aparelhos escolhidos."""
        fim = await self._pareia("reconfigure", user_input)
        if not isinstance(fim, Info):
            return fim
        entrada = self._get_reconfigure_entry()
        await self.async_set_unique_id(fim.guara)
        self._abort_if_unique_id_mismatch(reason="outra_tv")
        return self.async_update_reload_and_abort(entrada, data=self._dados)


class GuaraOptionsFlow(OptionsFlow):
    """Muda os aparelhos e o celular avisado."""

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Mesma tela do pareamento, com a escolha atual."""
        atuais = self.config_entry.options
        if user_input is not None:
            # Os interruptores não aparecem nesta tela e precisam continuar como estão.
            ligados = {CONF_PERMITIR: atuais.get(CONF_PERMITIR) is True}
            ligados |= {c: atuais[c] for c in (CONF_FALAR, CONF_MODOS, CONF_OPENBOT) if c in atuais}
            return self.async_create_entry(data=_escolha(self.hass, user_input) | ligados)
        return self.async_show_form(
            step_id="init", data_schema=_formulario(self.hass, dict(atuais))
        )
