// Confere se o card acha sozinho as entidades e o assistente: node cartao/confere_config.mjs
import assert from "node:assert/strict";
import { assistente, comArtigo, configura } from "./guara-card.js";

// Em um Home Assistant em outro idioma, os nomes das entidades mudam; a chave de tradução não.
const h = {
  entities: {
    "sensor.wolf_status": { platform: "guara", translation_key: "situacao" },
    "switch.wolf_openbot": { platform: "guara", translation_key: "openbot" },
    "sensor.wolf_openbot": { platform: "guara", translation_key: "openbot" },
    "conversation.wolf": { platform: "guara", translation_key: "conversa" },
    "sensor.outro": { platform: "outra", translation_key: "tarefa" },
  },
  states: { "weather.forecast_home": {}, "weather.outro": {} },
};
const c = configura(h, {});
assert.equal(c.situacao, "sensor.wolf_status");
assert.equal(c.openbot, "sensor.wolf_openbot");
assert.equal(c.tarefa, "sensor.guara_tarefa_atual");
assert.equal(c.tempo, "weather.forecast_home");
assert.equal(configura(h, { situacao: "sensor.minha", tempo: "weather.outro" }).situacao, "sensor.minha");
assert.equal(configura(h, { tempo: "weather.outro" }).tempo, "weather.outro");
assert.equal(configura({ states: {} }, {}).situacao, "sensor.guara_situacao");

const lista = [{ id: "1", conversation_engine: "conversation.home_assistant" }, { id: "2", conversation_engine: "conversation.wolf" }];
assert.equal(assistente(lista, c), "2");
assert.equal(assistente(lista.slice(0, 1), c), undefined);
assert.equal(assistente(lista, { ...c, pipeline_id: "9" }), "9");

for (const [nome, certo] of [["Luz da sala", "a luz da sala"], ["Abajur", "o abajur"], ["TV Quarto", "a TV Quarto"], ["LED da mesa", "o LED da mesa"], ["Luzes do jardim", "as luzes do jardim"], ["Varanda", "Varanda"], ["constructor", "constructor"]])
  assert.equal(comArtigo(nome), certo);
console.log("configuração do card: certo");
