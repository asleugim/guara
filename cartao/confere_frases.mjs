// Simula um ano de momentos e confere as sugestões: node cartao/confere_frases.mjs
// A regra daqui olha os estados da casa por conta própria, sem usar fatos(): um erro lá não passa despercebido.
import { FRASES, fatos, sugere, vale } from "./guara-card.js";
const S = (state, attributes = {}) => ({ state, attributes }), um = (l) => l[Math.floor(Math.random() * l.length)];
const tudo = ["guara", "aparelhos", "sistemas", "ambiente", "tempo", "musica", "pagina", "openbot", "memoria"], vistas = new Map(), erros = new Map(); let rodadas = 0, curtas = 0, venceram = 0;
const erra = (m) => erros.set(m, (erros.get(m) ?? 0) + 1);
const LUZES = { "light.a": ["Abajur", "sala"], "light.b": ["Lustre", "sala"], "light.c": ["Lâmpada Varanda", ""], "light.d": ["Luminária", "quarto"] };
const TVS = { "media_player.tv": "TV Quarto", "media_player.tv2": "TV Cozinha" };
const ARTIGO = { Abajur: "o", Lustre: "o", "Lâmpada Varanda": "a", Luminária: "a", "TV Quarto": "a", "TV Cozinha": "a" };
const areas = { sala: { name: "Sala de estar" }, quarto: { name: "Quarto" }, varanda: { name: "Varanda" } };

function casa(data, onde) {
  const som = um(["idle", "playing", "paused"]), tempo = um(["sunny", "clear-night", "partlycloudy", "cloudy", "rainy", "pouring", "lightning-rainy", "fog", "windy", "unavailable"]), states = {
    "w.x": S(tempo, tempo === "unavailable" ? {} : { temperature: um([12, 22, 33]), humidity: um([20, 60]) }), "media_player.sala": S(som, { friendly_name: "Sala de estar", volume_level: um([0.1, 0.5, 1]) }),
    "binary_sensor.x_status": S(um(["on", "on", "off"]), { device_class: "running", friendly_name: "Backup Status" }), "sensor.disk_usage": S(um(["40", "92"]), { unit_of_measurement: "%" }), "sensor.modem": S(um(["48", "85"]), { device_class: "temperature" }),
    "sensor.umid": S(um(["30", "50", "80"]), { device_class: "humidity" }), "sensor.temp": S(um(["22", "30"]), { device_class: "temperature" }) };
  for (const [e, [n]] of Object.entries(LUZES)) { const s = um(["on", "off", "off", "unavailable"]); states[e] = S(s, { friendly_name: n, brightness: s === "on" ? um([26, 128, 255, undefined]) : undefined }); }
  for (const [e, n] of Object.entries(TVS)) { const s = um(["on", "off", "unavailable"]); states[e] = S(s, { friendly_name: n, device_class: "tv", volume_level: s === "on" ? um([undefined, 0.06, 0.4]) : undefined, is_volume_muted: s === "on" && um([true, false]) }); }
  const entities = { "sensor.umid": { device_id: "termo" }, "sensor.temp": { device_id: "termo" }, "sensor.modem": { device_id: "modem" }, ...Object.fromEntries(Object.entries(LUZES).map(([e, [, a]]) => [e, { area_id: a || null }])) };
  return { states, entities, areas, devices: { termo: { area_id: onde }, modem: { area_id: "sala" } }, config: { latitude: -20 } };
}
const luzesDe = (h, x) => Object.entries(LUZES).filter(([, [n, a]]) => (n + " " + a).toLowerCase().includes(x)).map(([e]) => h.states[e]);
const acesa = (l) => l.some((s) => s.state === "on"), acha = (h, nome) => Object.values(h.states).find((s) => s.attributes.friendly_name === nome);
function confere(t, h, data, onde, sabe) {
  const luzes = Object.keys(LUZES).map((e) => h.states[e]), on = luzes.filter((s) => s.state === "on"), tvs = Object.keys(TVS).map((e) => h.states[e]), som = h.states["media_player.sala"], hora = data.getHours(), mes = data.getMonth() + 1, dia = data.getDate(), semana = data.getDay(), chove = /rain|pour/.test(h.states["w.x"].state);
  const todos = [...luzes, ...tvs].map((s) => s.attributes.friendly_name).filter((n) => t.toLowerCase().includes(n.toLowerCase())), alvo = todos.length ? acha(h, todos[0]) : null, lugar = ["sala", "varanda", "luminária"].find((x) => new RegExp(`\\b${x}\\b`, "i").test(t));
  const musica = /música|^Toque|^Troque|tocar/.test(t);
  if (/undefined|\{|\}/.test(t)) return false;
  if (todos.some((n) => !new RegExp(`(^|\\s)[dn]?${ARTIGO[n]} ${n}`, "i").test(t)) || /\bde [ao]s? /.test(t)) return false;
  if (/uiv|praia|\bmar\b/i.test(t)) return false;
  if (/^(Apague|Desligue)|, (apague|desligue)/.test(t) && !(on.length || tvs.some((s) => s.state === "on") || som.state === "playing")) return false;
  if (/apague|desligue|diminua|deixe .* (em|no|com)|abaixe o volume/i.test(t) && alvo && !/^Ligue|: ligue/.test(t) && alvo.state !== "on") return false;
  if (/(apague|baixe) (todas )?as luzes/i.test(t) && !on.length) return false;
  if (/^Apague a varanda/.test(t) && !acesa(luzesDe(h, "varanda"))) return false;
  if (/\b(acenda|ligue)\b/i.test(t) && (alvo ? alvo.state !== "off" : lugar && acesa(luzesDe(h, lugar)))) return false;
  if (/^(Acenda|Deixe|Está escurecendo|Cheguei|Vou receber)/i.test(t) && lugar && !luzesDe(h, lugar).some((s) => s.state !== "unavailable")) return false;
  if (/30%$/.test(t) && alvo && !(alvo.attributes.brightness > 77)) return false;
  if (/100%$/.test(t) && alvo && !(alvo.attributes.brightness < 255)) return false;
  if (/volume 10$|Abaixe o volume|no mudo/.test(t) && !(alvo.attributes.volume_level > 0.1 && !alvo.attributes.is_volume_muted)) return false;
  if (/música para 20%|Baixe a música/.test(t) && !(som.attributes.volume_level > 0.2)) return false;
  if (/^(Próxima|Pause|Pare a|Volte para|Troque|Aumente|Abaixe a|Baixe a m)/.test(t) && som.state !== "playing") return false;
  if (/^Toque /.test(t) && som.state !== "idle") return false; if (/^Continue|parou\.?$/.test(t) && som.state !== "paused") return false;
  if (/no Natal\?/.test(t) && !(mes === 12 && dia >= 18 && dia < 25)) return false; if (/Natal/.test(t) && mes !== 12) return false; if (/virada/.test(t) && !(mes === 12 && dia >= 26)) return false;
  if (/verão/.test(t) && mes > 3 && mes < 12) return false; if (/cedo faz frio/.test(t) && (mes < 6 || mes > 8)) return false; if (/^Bom dia|^Acordei/.test(t) && !(hora >= 5 && hora < 9)) return false;
  if (/no sábado/.test(t) && semana !== 4 && semana !== 5) return false; if (/parque hoje|pôr do sol|^Vai chover hoje|guarda-chuva/.test(t) && chove) return false; if (/horas vai chover|\ba chuva (vai|para)\b|com (essa|a) chuva/.test(t) && !chove) return false;
  if (/aqui em casa\?$|^A casa está|aqui dentro|dentro ou/.test(t) && onde === "varanda") return false; if (/graus faz n[ao] /.test(t) && !t.toLowerCase().includes(areas[onde].name.toLowerCase())) return false;
  if (!musica && /luz(es)?\b|\bTV\b(?! box)/.test(t) && !/pôr/.test(t) && !sabe.includes("aparelhos")) return false; if (/disco/.test(t) && !sabe.includes("sistemas")) return false; if (musica && !/^Resuma/.test(t) && !sabe.includes("musica")) return false;
  return true;
}
for (let i = 0; i < 30000; i++) {
  const data = new Date(2026, 0, 1, 0, Math.floor(Math.random() * 525600)), onde = um(["varanda", "sala"]), h = casa(data, onde), lado = um(["", "", "casa", "internet", "openbot"]);
  const sabe = { sabe: Math.random() < 0.6 ? tudo : tudo.filter(() => Math.random() < 0.5), aparelhos: [...Object.keys(LUZES), ...Object.keys(TVS), "media_player.sala"], leituras: ["binary_sensor.x_status", "sensor.disk_usage", "sensor.modem", "sensor.umid", "sensor.temp", "sensor.sumiu"], caixa: "media_player.sala", openbot: um(["livre", "trabalhando", "esperando_voce", "pronta", "erro", "cancelada"]) };
  let antes = [];
  for (let k = 0; k < 2; k++) {
    const l = sugere(FRASES, fatos(h, sabe, "w.x", data), sabe, { lado, vistas: antes }); rodadas++; if (l.length < 3) { curtas++; if ((lado === "" || lado === "casa") && sabe.sabe.filter((x) => x !== "openbot" && x !== "memoria").length > 2) erra(`só ${l.length}`); }
    if (new Set(l.map((x) => x.tema)).size !== l.length) erra("assunto repetido");
    for (const x of l) { vistas.set(x.molde, (vistas.get(x.molde) ?? 0) + 1); if (x.tema === "memoria" && (!sabe.sabe.includes("memoria") || lado === "internet" || lado === "openbot")) erra("memória fora de hora"); if (x.tema === "pagina" && lado === "casa") erra("página na conversa da casa"); const bot = /OpenBot/.test(x.texto); if (bot !== (x.tema === "openbot") || (bot && (lado === "casa" || lado === "internet" || !sabe.sabe.includes("openbot")))) erra("OpenBot fora de hora: " + x.texto); if (/já terminou|está o pedido/.test(x.texto) && !["trabalhando", "esperando_voce"].includes(sabe.openbot)) erra("sem pedido em andamento"); if (/OpenBot respondeu/.test(x.texto) && sabe.openbot !== "pronta") erra("sem resposta"); if (lado === "openbot" && ["luzes", "musica", "tempo", "servidores"].includes(x.tema)) erra("casa na conversa do OpenBot: " + x.texto); if (!confere(x.texto, h, data, onde, sabe.sabe)) erra(x.texto); if (!vale(x, FRASES, fatos(h, sabe, "w.x", data), sabe, lado)) erra("vale() recusou: " + x.texto); }
    // A casa muda com as sugestões na tela: as que sobram também precisam servir.
    const depois = casa(data, onde), f = fatos(depois, sabe, "w.x", data); for (const x of l) if (vale(x, FRASES, f, sabe, lado)) { if (!confere(x.texto, depois, data, onde, sabe.sabe)) erra("ficou na tela: " + x.texto); } else venceram++;
    antes = l.map((x) => x.molde);
  }
}
const nunca = FRASES.flatMap((b) => b.f).filter((x) => !vistas.has(x));
console.log({ frases: FRASES.flatMap((b) => b.f).length, rodadas, nuncaAparecem: nunca, erradas: [...erros].slice(0, 25), menosDeTres: curtas, sairamDaTela: venceram });
if (nunca.length || erros.size) process.exit(1);
