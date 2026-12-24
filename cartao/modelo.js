/* Card do Guará para o Home Assistant: o lobinho em pontos e a conversa com ele.
   Editar modelo.js e rodar gera.py; os desenhos e as reações vêm de lobo.py, o mesmo arquivo da TV. */
const D = /*DADOS*/ null;
const COR = Object.fromEntries(Object.entries(D.CORES).map(([k, v]) => [k, `rgb(${v})`]));
const Q = 5, CHAO = 6;
const soma = (r) => r.q.reduce((t, q) => t + q[0], 0);
const piso = (n, m) => ((n % m) + m) % m;

export function pontos(p) {
  const c = new Map(), pose = p.pose;
  const poe = (l, ox, oy, x0 = 0, x1 = 99) => l.forEach((s, y) => [...s].forEach((k, x) => { if (k !== "." && x >= x0 && x < x1) c.set(`${ox + x},${oy + y}`, k); }));
  if (pose === "em_pe") {
    poe(D.LOBO.slice(10, 13), p.cauda, 10, 18); poe(D.LOBO.slice(13, 15), 0, 13, 18);
    D.PERNAS.forEach(([a, b], n) => poe(D.LOBO.slice(20, 27), 0, p.passo === 1 + (n % 2) ? 19 : 20, a, b));
    poe(D.LOBO.slice(15, 20), 0, 15);
  } else if (pose === "sentado") {
    poe(D.SENTADO, 0, 19, 0, 20); poe(D.SENTADO, Math.max(0, p.cauda), 19, 20);
    if (p.pata) { for (const y of [24, 25, 26]) for (const x of [4, 5, 6]) c.delete(`${x},${y}`); poe(["MM.", "MMM"], 1, 22 - p.pata); }
  } else poe(D.DEITADO, 0, 17);
  const r = D.ROUPAS[p.roupa], hy = D.CABECA_Y[pose] + p.dy;
  if (p.dy < 0) poe(Array(-p.dy).fill("WWWWWW"), 5, hy + 15);
  if (pose !== "deitado" && r.corpo) poe(r.corpo[2], r.corpo[0], r.corpo[1] + D.CABECA_Y[pose]);
  const corte = p.orelha ? 2 : 0;
  poe(D.LOBO.slice(corte, 15), 0, hy + corte, 0, pose !== "em_pe" ? 18 : 16);
  [3, 9].forEach((bx, n) => {
    let tipo = p.olhos;
    if (tipo === "piscadela") tipo = n ? "fechado" : "normal";
    if (D.OLHOS[tipo]) return poe(D.OLHOS[tipo], bx, hy + 8);
    let [ox, oy] = p.olhar;
    if (tipo === "arregalado") { poe(["EEEE"], bx, hy + 7); ox = oy = 0; }
    if (tipo === "triste") { oy = 1; c.set(`${bx + (n ? 3 : 0)},${hy + 8}`, "O"); }
    for (let y = 0; y < 2; y++) for (let x = 0; x < 2; x++) c.set(`${bx + 1 + x + ox},${hy + 9 + y + (tipo === "meio" ? 0 : oy)}`, tipo === "erro" ? "R" : "N");
    if (tipo === "meio") poe(["OOOO", "OOOO"], bx, hy + 8);
  });
  if (p.boca) poe(D.BOCAS[p.boca], 6, hy + 15);
  if (r.cabeca) poe(r.cabeca[2], r.cabeca[0], r.cabeca[1] + hy);
  if (p.item) poe(D.SIMBOLOS[p.item], 5, 24);
  return [...c].map(([k, cor]) => { const [x, y] = k.split(",").map(Number); return [(p.vira ? 23 - x : x) + p.dx, y, cor]; });
}

function noAr(tipo, ms, topo) {
  const c = [];
  if (!tipo) return c;
  const poe = (ox, oy) => D.SIMBOLOS[tipo].forEach((s, y) => [...s].forEach((k, x) => { if (k !== ".") c.push([Math.round(ox) + x, Math.round(oy) + y, k]); }));
  if (tipo === "exclama" || tipo === "interroga") poe(16, topo + 1);
  else if (tipo === "ponto") for (let n = 0; n <= Math.floor(ms / 350) % 3; n++) poe(15 + 2 * n, topo + 3);
  else if (tipo === "gota") for (let n = 0; n < 8; n++) { const f = (ms / 600 + n * 0.37) % 1, l = n % 2 ? -1 : 1; poe((l < 0 ? 7 : 12) + l * (3 + 9 * f), topo + 6 + n - 6 * Math.sin(f * 3)); }
  else for (let n = 0; n < 3; n++) { const f = (ms / 2100 + n / 3) % 1; poe(15 + n * 2 + Math.sin(f * 6 + n), topo + 7 - 9 * f); }
  return c;
}

const mistura = (a, b, f) => { f = Math.min(1, Math.max(0, f)); return a.map((x, i) => Math.floor(x + (b[i] - x) * f + 0.5)); };
const acaso = (i) => piso(Math.sin(i * 127.1) * 43758.5453, 1);
export const faseDaLua = (s) => piso((s - 947182440) / 86400 / 29.530588853, 1);

/* Mesma conta de cenario(), em lobo.py; a comparação entre os dois está em cartao/confere.py. */
export function cenario(c, n, chao, agora, z, esq = 0) {
  const r = [], onde = { sol: null, lua: null, nuvens: [] }, fl = Math.floor, poe = (...a) => r.push(a), se = (a, b) => (a ? b : 0);
  const hz = n - chao, tempo = z.c, alt = z.alt, luz = Math.min(1, Math.max(0, (alt + 10) / 20)), meio = D.CEU[z.sobe ? "aurora" : "ocaso"];
  const chuva = tempo === "pouring" ? 2 : tempo.includes("rainy") ? 1 : 0, raio = tempo.includes("lightning"), vento = tempo.includes("windy"), pedra = ["hail", "snowy"].includes(tempo);
  const fechado = !!chuva || raio || ["cloudy", "fog", "hail", "snowy", "exceptional"].includes(tempo);
  let [alto, baixo] = [0, 1].map((i) => (alt < 0 ? mistura(D.CEU.noite[i], meio[i], (alt + 10) / 10) : mistura(meio[i], D.CEU.dia[i], alt / 10)));
  const cinza = mistura([16, 24, 28], [150, 165, 168], luz);
  if (fechado) { alto = mistura(alto, cinza, 0.8); baixo = mistura(baixo, cinza, 0.65); }
  if (raio && piso(agora, 9) < 0.15) alto = mistura(alto, [225, 232, 245], 0.45);
  for (let i = 0; i < 8; i++) { const a = fl((i * hz) / 8), b = fl(((i + 1) * hz) / 8); poe(0, a, c, b - a, mistura(alto, baixo, i / 7)); }
  const tique = fl(agora / 0.9);
  if (luz < 0.35 && !fechado) for (let i = 0; i < fl((c * hz) / (tempo === "partlycloudy" ? 150 : 80)); i++) if ((i + tique) % 9) poe(fl(acaso(i) * c), fl(acaso(i + 99) * (hz - 7)), 1, 1, mistura(alto, i % 4 ? [105, 130, 138] : [214, 222, 208], 1 - luz * 2.8));
  const lado = (q) => (z.sul ? 1 - q : q), fase = faseDaLua(agora), q = piso(z.hora - 6 - fase * 24, 24) / 12;
  if (q < 1 && luz < 0.8 && !chuva) {
    const x = 1 + esq + fl(lado(q) * (c - esq - 9)), y = 1 + fl((hz - 12) * (1 - Math.sin(Math.PI * q))), forca = (1 - luz) * (fechado ? 0.35 : 1), borda = Math.cos(2 * Math.PI * fase); onde.lua = [x, y];
    for (let j = 0; j < 7; j++) for (let i = 0; i < 7; i++) {
      if (D.LUA[j][i] === "." && !(j === 0 && i === 3)) continue;
      const u = ((i - 3) / 3.3) * (z.sul ? -1 : 1), limite = borda * Math.sqrt(1 - ((j - 3) / 3.3) ** 2), claro = fase < 0.5 ? u > limite : u < -limite;
      poe(x + i, y + j, 1, 1, mistura(alto, D.LUA[j][i] === "c" ? [204, 196, 168] : [238, 232, 206], claro ? forca : 0.07));
    }
  }
  if (z.p !== null && !fechado) {
    const x = 2 + esq + fl(lado(z.p) * (c - esq - 10)), y = 2 + fl((hz - 9) * (1 - Math.sin(Math.PI * z.p))), cor = mistura([240, 132, 70], [250, 214, 104], alt / 15); onde.sol = [x, y];
    D.SOL.forEach((l, j) => [...l].forEach((k, i) => { if (k === "X") poe(x + i, y + j, 1, 1, cor); }));
    if (piso(tique, 2)) for (const [i, j] of [[-2, 2], [7, 3], [2, -2], [3, 7]]) poe(x + i, y + j, 1, 1, cor);
  }
  const nuvem = mistura(mistura([38, 56, 66], [240, 243, 240], luz), cinza, se(fechado, 0.55));
  for (let i = 0; i < (fechado ? 7 : tempo === "partlycloudy" ? 3 : vento ? 2 : 0); i++) {
    const x = piso(fl(acaso(i + 7) * (c + 16) + agora / (vento ? 1 : 6)), c + 16) - 14, y = 1 + ((i * 4) % Math.max(5, hz - 16)), cor = mistura(nuvem, alto, 0.25 * (i % 2)); onde.nuvens.push([x, y]);
    poe(x + 2, y, 7, 1, cor); poe(x, y + 1, 12, 2, cor);
  }
  if (raio && piso(agora, 9) < 0.4) { const x = 3 + fl(acaso(fl(agora / 9)) * (c - 8)); for (const [i, j, h] of [[0, 5, 4], [-1, 8, 3], [0, 11, 2], [-1, 13, 4]]) poe(x + i, j, 1, h, [250, 240, 190]); }
  const seco = (z.sul ? [5, 6, 7, 8, 9] : [11, 12, 1, 2, 3]).includes(z.mes), [claro, escuro] = [0, 1].map((i) => mistura(D.MATO.noite[i], D.MATO[seco ? "seco" : "verde"][i], fechado ? luz * 0.8 : luz));
  for (let x = 0; x < c; x++) { const h = fl(3 + 2 * Math.sin(x * 0.13) + 1.5 * Math.sin(x * 0.37 + 1)); if (h > 0) poe(x, hz - h, 1, h, mistura(baixo, escuro, 0.6)); }
  poe(0, hz, c, chao, claro);
  for (let x = 0; x < c; x++) { const a = acaso(x + 31); if (a > 0.55) poe(x, hz - (a > 0.85 ? 2 : 1), 1, 2, claro); if (a < 0.3) poe(x, hz + 1 + fl(a * 3.3 * (chao - 1)), 1, 1, escuro); }
  if (tempo === "fog") for (let i = 0; i < fl(hz / 3); i++) poe(piso(fl(acaso(i + 60) * c + agora / 2), c + 20) - 20, 3 + i * 3, 20 + fl(acaso(i + 61) * 14), 1, mistura(baixo, [214, 220, 220], 0.2 + 0.25 * luz));
  if (chuva || pedra) { const gota = mistura([74, 112, 130], [222, 236, 240], luz); for (let i = 0; i < fl(c / 2) * Math.max(1, chuva); i++) poe(fl(acaso(i + 5) * c), piso(fl(acaso(i + 55) * n) + fl(agora / 0.11) * (chuva ? 3 : 1), n), 1, chuva ? 2 : 1, chuva ? gota : [236, 242, 244]); }
  if (vento) for (let i = 0; i < 4; i++) poe(piso(fl(acaso(i + 70) * c + agora * 9), c + 6) - 3, 8 + fl(acaso(i + 80) * (hz - 10) + 2 * Math.sin(agora * 3 + i)), 1, 1, mistura([90, 84, 50], [176, 150, 70], luz));
  const vagalumes = luz < 0.1 && !fechado && !vento;
  if (vagalumes) for (let i = 0; i < 4; i++) if (Math.sin(agora * 1.3 + i * 2) > 0.2) poe(fl(acaso(i + 40) * (c - 4) + 3 * Math.sin(agora * 0.3 + i)), hz - 2 - fl(acaso(i + 41) * 6), 1, 1, [206, 226, 96]);
  return [r, onde, chuva || pedra ? 0.11 : vento || raio ? 0.15 : vagalumes ? 0.45 : 0.9];
}

/* A conversa continua quando se troca de aba no painel, mas não fica gravada em lugar nenhum. */
const guardado = { mensagens: [], conversa: null, lado: "", assunto: "", vistas: [] };
const NOITE = (h) => h >= 23 || h < 6;
const BRINCADEIRAS = [["carinho", "mdi:hand-heart", "Fazer carinho"], ["fruta", "mdi:food-apple", "Dar uma fruta"], ["pata", "mdi:paw", "Pedir a pata"], ["aulido", "mdi:bullhorn-outline", "Pedir um aulido"],
  ["danca", "mdi:party-popper", "Dançar"], ["gira", "mdi:rotate-360", "Correr atrás do rabo"], ["sacode", "mdi:water", "Sacudir"], ["susto", "mdi:exclamation-thick", "Dar um susto"], ["amor", "mdi:heart", "Mandar um beijo"], ["roupa", "mdi:tshirt-crew", "Trocar a roupa"]];
export const FRASES = /*FRASES*/ [];
const LADO = { conferir_a_casa: "casa", autodiagnostico: "casa", ver_habitos: "casa", mostrar_guara_na_tv: "casa", ver_aparelhos: "casa", ver_sistemas: "casa", ver_tempo: "casa", controlar_aparelho: "casa", tocar_musica: "casa", ler_pagina: "internet", pedir_ao_openbot: "openbot", ver_pedido_do_openbot: "openbot", parar_openbot: "openbot", ver_o_dia: "casa", lembrar: "casa", buscar_na_memoria: "casa", esquecer: "casa" };
const ASSUNTO = { autodiagnostico: "guara", ver_habitos: "guara", mostrar_guara_na_tv: "guara", ver_aparelhos: "luzes", controlar_aparelho: "luzes", ver_sistemas: "servidores", ver_tempo: "tempo", tocar_musica: "musica", ler_pagina: "pagina", pedir_ao_openbot: "openbot", ver_pedido_do_openbot: "openbot", parar_openbot: "openbot", ver_o_dia: "memoria", lembrar: "memoria", buscar_na_memoria: "memoria", esquecer: "memoria" };
const DIAS = ["domingo", "segunda", "terca", "quarta", "quinta", "sexta", "sabado"];
const PARADO = new Set(["off", "standby", "unavailable", "unknown"]);
const QUANTAS = 3, TROCA = 30000;

/* O que é verdade agora, em palavras que os blocos de frases.txt usam, e os nomes que entram nas frases. */
export function fatos(h, sabe, tempo, data) {
  const f = new Set(), v = {}, hora = data.getHours(), d = data.getDate(), mes = data.getMonth() + 1, dia = DIAS[data.getDay()], est = (e) => h.states[e], nome = (e) => est(e)?.attributes.friendly_name ?? "",
    area = (e) => { const r = h.entities?.[e], id = r?.area_id ?? h.devices?.[r?.device_id]?.area_id; return h.areas?.[id]?.name ?? ""; }, palavras = (x) => x.toLowerCase().split(/[^\p{L}\d]+/u).filter(Boolean);
  const se = (ok, ...n) => { if (ok) n.forEach((x) => f.add(x)); };
  se(hora < 5, "madrugada"); se(hora >= 5 && hora < 12, "manha"); se(hora >= 12 && hora < 18, "tarde"); se(hora >= 18, "noite"); se(hora >= 5 && hora < 9, "acordar"); se(hora >= 11 && hora < 14, "almoco");
  se(hora >= 17 && hora < 19, "entardecer"); se(hora >= 19 && hora < 22, "jantar"); se(hora >= 22 || hora < 2, "dormir"); se(hora >= 6 && hora < 18, "dia");
  f.add(dia); se(dia === "sabado" || dia === "domingo", "fds"); se(!f.has("fds"), "util");
  se(mes === 12 && d >= 10 && d <= 25, "natal"); se((mes === 12 && d >= 28) || (mes === 1 && d <= 2), "anonovo"); se(mes === 6, "junho"); se(mes === 12 && d >= 18 && d < 25, "natalperto"); se(mes === 12 && d >= 26, "viradaperto");
  const meio = (h.config?.latitude ?? -1) < 0 ? mes : ((mes + 5) % 12) + 1; se(meio === 12 || meio <= 3, "verao"); se(meio >= 6 && meio <= 8, "inverno"); se(Math.abs(faseDaLua(data.getTime() / 1000) - 0.5) < 0.04, "luacheia");
  const c = est(tempo)?.state ?? "", a = est(tempo)?.attributes ?? {};
  se(/rain|pour/.test(c), "chuva"); se(c.includes("lightning"), "raios"); se(c === "sunny", "sol"); se(c === "clear-night" || c === "sunny" || c === "partlycloudy", "limpo"); se(c.startsWith("windy"), "vento"); se(c === "fog", "neblina");
  se(a.temperature >= 29, "calor"); se(a.temperature <= 17, "frio"); se(a.humidity <= 35, "seco");
  const luzes = sabe.aparelhos.filter((e) => e.startsWith("light.") && est(e)), acesas = luzes.filter((e) => est(e).state === "on"), apagadas = luzes.filter((e) => est(e).state === "off");
  se(acesas.length, "acesas"); se(acesas.length > 1, "duasacesas"); se(apagadas.length, "apagadas");
  for (const [l, qual] of [[acesas, "on"], [apagadas, "off"]]) for (const e of l) for (const x of [...palavras(nome(e)), ...palavras(area(e))]) f.add(`${qual}:${x}`);
  // Sem brilho informado, a lâmpada só liga e desliga: não entra nas frases de porcentagem.
  const brilho = (e) => est(e).attributes.brightness; v.luz = acesas.map(nome); v.apagada = apagadas.map(nome); v.luzforte = acesas.filter((e) => brilho(e) > 102).map(nome); v.luzfraca = acesas.filter((e) => brilho(e) < 204).map(nome);
  const tvs = sabe.aparelhos.filter((e) => e.startsWith("media_player.") && est(e) && est(e).state !== "unavailable" && (est(e).attributes.device_class === "tv" || /\bTV\b/.test(nome(e)))), ligadas = tvs.filter((e) => !PARADO.has(est(e).state)), paradas = tvs.filter((e) => PARADO.has(est(e).state));
  se(ligadas.length, "tvligada"); se(paradas.length, "tvdesligada"); v.tv = ligadas.map(nome); v.tvoff = paradas.map(nome);
  const volume = (e) => est(e)?.attributes.volume_level; v.tvcomvolume = ligadas.filter((e) => volume(e) >= 0).map(nome); v.tvalta = ligadas.filter((e) => volume(e) > 0.12 && !est(e).attributes.is_volume_muted).map(nome);
  se(OCUPADO.has(sabe.openbot), "openbotocupado"); se(sabe.openbot === "pronta", "openbotpronto");
  const som = est(sabe.caixa)?.state; f.add(som === "playing" || som === "buffering" ? "tocando" : som === "paused" ? "pausado" : "parado"); se(volume(sabe.caixa) > 0.25, "somalto"); se(volume(sabe.caixa) < 0.8, "sombaixo"); se(acesas.length || ligadas.length || f.has("tocando"), "algoligado");
  const ruins = [], aparelho = (e) => h.entities?.[e]?.device_id;
  // Quem mede umidade mede o ambiente; a temperatura de um modem ou de um processador não conta.
  const ambiente = new Set(sabe.leituras.filter((e) => est(e)?.attributes.device_class === "humidity").map(aparelho).filter(Boolean));
  for (const e of sabe.leituras) {
    const s = est(e), n = parseFloat(s?.state), k = s?.attributes.device_class, u = s?.attributes.unit_of_measurement; if (!s) continue;
    if (((k === "running" || k === "connectivity") && s.state === "off") || (k === "problem" && s.state === "on")) ruins.push(e);
    se(u === "%" && /disk|disco/.test(e) && !/free|livre/.test(e) && n >= 88, "discocheio"); se(k === "temperature" && n >= 80, "cpuquente");
    if ((k === "humidity" || k === "temperature") && ambiente.has(aparelho(e)) && Number.isFinite(n) && area(e)) {
      const lugar = area(e).toLowerCase(), fora = /varanda|sacada|quintal|jardim|terraço|garagem|extern/.test(lugar); v.onde = [...new Set([...(v.onde ?? []), `${/^\S*a\b/.test(lugar) ? "na" : "no"} ${lugar}`])];
      // O que se mede na varanda é o tempo lá fora, não a casa.
      if (!fora) { f.add("dentro"); if (k === "humidity") { se(n < 40, "casaseca"); se(n > 70, "casaumida"); } else se(n >= 28, "casaquente"); }
    }
  }
  se(ruins.length, "problema"); v.problema = ruins.map((e) => nome(e).replace(/ ?\bstatus\b/i, "").trim());
  return [f, v];
}
const serve = (b, f, sabe, lado) => {
  // Casa, internet e OpenBot não se misturam na mesma conversa.
  const dono = b.t === "pagina" ? "internet" : b.s.includes("openbot") ? "openbot" : b.s.length ? "casa" : "";
  if (!b.s.every((x) => sabe.sabe.includes(x)) || (lado && dono && dono !== lado)) return false;
  return b.q.every((q) => q.split("|").some((x) => (x[0] === "!" ? !f.has(x.slice(1)) : f.has(x))));
};
/* "Luz da sala" vira "a luz da sala". Um nome que começa por outra palavra fica como está: não dá para adivinhar se é "o" ou "a". */
const ARTIGOS = new Map(Object.entries({
  a: "luz lâmpada lampada luminária luminaria lanterna arandela fita tv televisão televisao", as: "luzes lâmpadas lampadas luminárias luminarias arandelas fitas tvs",
  o: "abajur lustre pendente plafon spot refletor projetor led", os: "abajures lustres pendentes plafons spots refletores leds",
}).flatMap(([artigo, nomes]) => nomes.split(" ").map((x) => [x, artigo])));
export const comArtigo = (n) => { const p = n.split(" ")[0], artigo = ARTIGOS.get(p.toLowerCase()); return artigo ? `${artigo} ${p === p.toUpperCase() ? n : n[0].toLowerCase() + n.slice(1)}` : n; };
const escreve = (molde, v) => { const n = molde.match(/\{(\w+)\}/)?.[1]; return n ? (v[n] ?? []).filter(Boolean).map((x) => molde.replace(`{${n}}`, () => comArtigo(x)).replace(/\bde (?=[ao]s? )/, "d")) : [molde]; };
/* Uma sugestão já na tela ainda faz sentido? A luz pode ter sido apagada nesse meio-tempo. */
export function vale(x, blocos, [f, v], sabe, lado = "") { return blocos.some((b) => b.f.includes(x.molde) && serve(b, f, sabe, lado) && escreve(x.molde, v).includes(x.texto)); }
/* As frases que cabem agora, da mais relevante para a menos: quanto mais específico o momento, mais pontos.
   As recentes descem, as que a pessoa costuma usar nesse horário sobem, e entra no máximo uma por assunto. */
export function sugere(blocos, [f, v], sabe, { lado = "", assunto = "", vistas = [], usos = {}, quantas = QUANTAS, sorte = Math.random } = {}) {
  const periodo = ["madrugada", "manha", "tarde", "noite"].find((x) => f.has(x)), l = [];
  for (const b of blocos) {
    if (!serve(b, f, sabe, lado)) continue;
    for (const molde of b.f) {
      const textos = escreve(molde, v); if (!textos.length) continue;
      const texto = textos[Math.floor(Math.random() * textos.length)], ha = vistas.lastIndexOf(molde), pontos = b.p + b.q.length + (b.t === assunto ? 2 : 0) + Math.min(3, usos[molde]?.[periodo] ?? 0) + 3 * sorte() - (ha < 0 ? 0 : Math.max(0, 9 - (vistas.length - ha) / 5));
      l.push({ molde, texto, tema: b.t, pontos });
    }
  }
  l.sort((x, y) => y.pontos - x.pontos); const sai = [];
  for (const x of l) if (sai.length < quantas && !sai.some((y) => y.tema === x.tema)) sai.push(x);
  return sai;
}
/* Fica só neste navegador: quantas vezes cada sugestão foi tocada em cada parte do dia. Nada do que se escreve. */
const USOS = "guara-sugestoes", leUsos = () => { try { return JSON.parse(localStorage.getItem(USOS)) ?? {}; } catch { return {}; } };
const FERRAMENTAS = { conferir_a_casa: "Conferindo a casa", autodiagnostico: "Conferindo a mim mesmo", ver_habitos: "Vendo os seus horários", mostrar_guara_na_tv: "Ligando a TV", ver_aparelhos: "Olhando a casa", ver_sistemas: "Lendo os sensores", ver_tempo: "Olhando o céu", controlar_aparelho: "Mexendo no aparelho", tocar_musica: "Procurando a música", ler_pagina: "Lendo a página", pedir_ao_openbot: "Chamando o OpenBot", ver_pedido_do_openbot: "Vendo o pedido", parar_openbot: "Parando o OpenBot", ver_o_dia: "Vendo o histórico", lembrar: "Guardando", buscar_na_memoria: "Lembrando", esquecer: "Esquecendo" };
/* Qual resposta do OpenBot este navegador já mostrou, para ela aparecer uma vez só. */
const VISTO = "guara-openbot", leVisto = () => { try { return localStorage.getItem(VISTO); } catch { return null; } }, OCUPADO = new Set(["trabalhando", "esperando_voce"]);

const ESTILO = `
:host { display: block; container-type: inline-size; }
ha-card { overflow: hidden; display: grid; grid-template-columns: 1fr; }
.cena { position: relative; height: 180px; }
canvas { display: block; width: 100%; height: 100%; image-rendering: pixelated; cursor: pointer; touch-action: pan-y; -webkit-tap-highlight-color: transparent; }
canvas:focus-visible, button:focus-visible, input:focus-visible { outline: 2px solid var(--primary-color); outline-offset: -2px; }
.lado { display: flex; flex-direction: column; min-width: 0; padding: 14px 16px 16px; gap: 12px; }
.topo { display: flex; flex-wrap: wrap; align-items: center; gap: 4px; }
.acoes { display: flex; gap: 4px; margin-left: auto; }
.nome { flex: 1 1 100px; min-width: 0; }
h2 { margin: 0; font-size: 18px; line-height: 1.25; font-weight: 500; color: var(--primary-text-color); }
.estado { font-size: 13px; line-height: 1.4; color: var(--secondary-text-color); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
button { font: inherit; color: inherit; background: none; border: 0; padding: 0; cursor: pointer; -webkit-tap-highlight-color: transparent; }
.icone { width: 44px; height: 44px; border-radius: 12px; display: grid; place-items: center; color: var(--secondary-text-color); --mdc-icon-size: 22px; flex: none; }
.icone:hover, .icone[aria-expanded=true], .icone[aria-pressed=true] { background: var(--divider-color); color: var(--primary-text-color); }
.brincar { display: grid; grid-template-columns: repeat(5, 1fr); gap: 4px; justify-items: center; }
.falas { display: flex; flex-direction: column; gap: 8px; max-height: 260px; overflow-y: auto; overscroll-behavior: contain; scrollbar-width: thin; }
.fala { max-width: 88%; padding: 9px 13px; border-radius: 14px; font-size: 15px; line-height: 1.45; white-space: pre-wrap; overflow-wrap: anywhere; color: var(--primary-text-color); background: var(--divider-color); align-self: flex-start; }
.fala.eu { align-self: flex-end; background: color-mix(in srgb, var(--primary-color) 26%, transparent); }
.de { font-size: 12px; line-height: 1.35; margin-bottom: 4px; color: var(--secondary-text-color); display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical; overflow: hidden; white-space: normal; }
.fora { display: flex; align-items: center; gap: 8px; min-height: 44px; padding-left: 13px; border-radius: 12px; border: 1px solid var(--divider-color); font-size: 14px; line-height: 1.35; color: var(--primary-text-color); }
.fora span { flex: 1; min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.nota { display: grid; gap: 4px; padding: 11px 13px 7px; border-radius: 12px; border: 1px solid var(--divider-color); font-size: 14px; line-height: 1.4; color: var(--primary-text-color); }
.nota div { display: flex; flex-wrap: wrap; gap: 0 20px; }
.nota button { min-height: 44px; font-weight: 500; color: var(--primary-color); }
.nota button + button { font-weight: 400; color: var(--secondary-text-color); }
.nota button:disabled { opacity: .5; cursor: default; }
.fala.erro { box-shadow: inset 0 0 0 1px var(--error-color); }
.pedidos { display: grid; gap: 8px; justify-items: start; min-height: 148px; align-content: start; }
.pedidos button { height: 44px; max-width: 100%; padding: 0 14px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; animation: chega .35s ease-out; border-radius: 12px; font-size: 14px; border: 1px solid var(--divider-color); }
.pedidos button:disabled { opacity: .45; cursor: default; }
.pedidos button:hover:enabled { background: var(--divider-color); }
form { display: flex; gap: 8px; margin-top: auto; }
input { flex: 1; min-width: 0; height: 46px; box-sizing: border-box; padding: 0 14px; border-radius: 12px; border: 1px solid var(--divider-color); background: transparent; color: var(--primary-text-color); font: inherit; font-size: 16px; }
input::placeholder { color: var(--secondary-text-color); opacity: 1; }
.envia { width: 46px; height: 46px; border-radius: 12px; display: grid; place-items: center; background: var(--primary-color); color: var(--card-background-color); flex: none; }
.envia:disabled, input:disabled { opacity: .5; cursor: default; }
@keyframes chega { from { opacity: 0; transform: translateY(4px); } }
@media (prefers-reduced-motion: reduce) { .pedidos button { animation: none; } }
[hidden] { display: none !important; }
@container (min-width: 640px) {
  ha-card { grid-template-columns: minmax(280px, 38%) 1fr; }
  .cena { height: 100%; min-height: 250px; }
  .falas { max-height: 300px; }
}`;

const PADRAO = { situacao: "sensor.guara_situacao", tarefa: "sensor.guara_tarefa_atual", permitir: "switch.guara_permitir_controle", cancelar: "button.guara_cancelar_tarefa", voz: "switch.guara_responder_em_voz", modos: "switch.guara_modos_automaticos", openbot: "sensor.guara_openbot", parar: "button.guara_parar_o_openbot", problema: "binary_sensor.guara_problema" };
const CHAVES = { situacao: "sensor.situacao", tarefa: "sensor.tarefa", permitir: "switch.permitir", cancelar: "button.cancelar", voz: "switch.voz", modos: "switch.modos", openbot: "sensor.openbot", parar: "button.parar_openbot", problema: "binary_sensor.problema", conversa: "conversation.conversa" };
/* O nome das entidades muda com o idioma da casa; a chave de tradução, não. O que vier escrito no card vale mais. */
export function configura(h, dado) {
  const meus = {}, c = { ...PADRAO }; for (const [e, r] of Object.entries(h?.entities ?? {})) if (r.platform === "guara") meus[`${e.split(".")[0]}.${r.translation_key}`] = e;
  for (const [k, chave] of Object.entries(CHAVES)) if (meus[chave]) c[k] = meus[chave];
  c.tempo = Object.keys(h?.states ?? {}).find((e) => e.startsWith("weather.")); return { ...c, ...dado };
}
/* O assistente do Assist que usa o Guará; undefined se ninguém criou. */
export const assistente = (lista, c) => c.pipeline_id ?? lista.find((p) => p.conversation_engine === c.conversa)?.id;

class GuaraCard extends (globalThis.HTMLElement ?? class {}) {
  setConfig(config) {
    this._dado = config; this._cfg = configura(this._hass, config);
    if (!this._pronto) this._monta();
  }
  static getStubConfig() { return {}; }
  getCardSize() { return 6; }
  getGridOptions() { return { columns: "full", rows: "auto", min_columns: 6 }; }

  set hass(h) {
    const antes = this._hass; this._hass = h; if (h.entities !== antes?.entities || !this._cfg.tempo) this._cfg = configura(h, this._dado);
    const c = this._cfg;
    if (this._pronto && antes) { const s = this._oQueSabe(); if ([...s.aparelhos, ...s.leituras, s.caixa, c.tempo].some((e) => antes.states[e] !== h.states[e])) this._revisa(); }
    if (this._pronto && antes?.states[c.openbot] !== h.states[c.openbot]) this._veOpenBot();
    if (!this._pronto || (antes && [c.situacao, c.tarefa, c.permitir, c.voz, c.modos, c.tempo, c.openbot, c.problema, "sun.sun"].every((e) => antes.states[e] === h.states[e]))) return;
    const sit = h.states[c.situacao]?.state ?? "sem_contato", era = this._sit;
    this._sit = sit === "unavailable" || sit === "unknown" ? "sem_contato" : sit;
    if (era && era !== this._sit) {
      if (era === "trabalhando") this._reage("danca");
      else if (this._sit === "sem_contato") this._reage("triste");
      else if (era === "sem_contato") this._reage("estrelas");
      else if (this._sit === "trabalhando") this._reage("curioso");
    }
    this._feito = null; this._mostraEstado();
    // Com o plugin recém-ligado ou outra permissão, mudam as perguntas que ele sabe responder.
    const sabe = JSON.stringify([this._oQueSabe().sabe, this._sit === "sem_contato"]); if (sabe !== this._sabia) { this._sabia = sabe; this._troca(); }
  }
  _oQueSabe() {
    const h = this._hass, a = h.states[this._cfg.situacao]?.attributes ?? {};
    return { sabe: a.sabe ?? (h.states[this._cfg.permitir]?.state === "on" ? ["aparelhos"] : []), aparelhos: a.aparelhos ?? [], leituras: a.leituras ?? [], caixa: a.caixa, openbot: h.states[this._cfg.openbot]?.state };
  }
  /* A resposta chega minutos depois do pedido: entra na conversa quando fica pronta, mesmo com o card aberto só mais tarde. */
  _veOpenBot() {
    const s = this._hass.states[this._cfg.openbot], a = s?.attributes ?? {}; if (!s || s.state === "unavailable" || s.state === "unknown" || !a.quando || OCUPADO.has(s.state) || Date.now() - Date.parse(a.quando) > 864e5) return;
    if (leVisto() === a.quando || guardado.openbot === a.quando) return;
    guardado.openbot = a.quando; try { localStorage.setItem(VISTO, a.quando); } catch { /* sem espaço: pode repetir ao reabrir */ }
    const bom = s.state === "pronta", fim = bom ? a.resposta || "Terminei, mas não veio texto na resposta." : s.state === "cancelada" ? "O pedido foi parado." : a.resposta || "Não deu certo. Confira no OpenBot.";
    guardado.mensagens.push({ titulo: `OpenBot · ${a.pedido}`, texto: fim, erro: s.state === "erro" }); guardado.mensagens = guardado.mensagens.slice(-40);
    if (!this._ocupado) this._reage(bom ? "danca" : "orelha"); this._pinta();
  }
  _fatos() { const sabe = this._oQueSabe(); return [fatos(this._hass, sabe, this._cfg.tempo, new Date()), sabe]; }
  _botao(x) {
    const b = this._el("button", { type: "button", title: x.texto, disabled: this._envia.disabled, onclick: () => { const [f, sabe] = this._fatos(); if (!vale(x, FRASES, f, sabe, guardado.lado)) return this._revisa(true); this._conta(x.molde); this._pergunta(x.texto); } }, x.texto);
    b._x = x; return b;
  }
  _troca(sozinha) {
    if (!this._hass) return;
    if (sozinha && (!this._naTela || document.hidden || this._ocupado || this._campo.value || this._pedidos.matches(":hover, :focus-within") || Date.now() - (this._mexendo ?? 0) < 5000)) return this._revisa();
    const [f, sabe] = this._fatos(), escolha = sugere(FRASES, f, sabe, { ...guardado, usos: leUsos() });
    guardado.vistas = [...guardado.vistas, ...escolha.map((x) => x.molde)].slice(-60);
    this._pedidos.replaceChildren(...escolha.map((x) => this._botao(x)));
  }
  /* Tira na hora a sugestão que a casa já tornou inútil. Com o dedo ou o mouse em cima, só a desliga: trocar o texto ali faria tocar em outra. */
  _revisa(jaTocou) {
    if (!this._hass) return;
    const [f, sabe] = this._fatos(), velhas = [...this._pedidos.children].filter((b) => !vale(b._x, FRASES, f, sabe, guardado.lado)); if (!velhas.length) return;
    if (!jaTocou && ((matchMedia("(hover: hover)").matches && this._pedidos.matches(":hover")) || Date.now() - (this._mexendo ?? 0) < 1500)) { for (const b of velhas) { b._velha = true; b.disabled = true; } clearTimeout(this._depois); this._depois = setTimeout(() => this._revisa(), 1600); return; }
    const ficam = new Set([...this._pedidos.children].filter((b) => !velhas.includes(b)).map((b) => b._x.tema)), novas = sugere(FRASES, f, sabe, { ...guardado, usos: leUsos(), quantas: 20 }).filter((x) => !ficam.has(x.tema));
    for (const b of velhas) { const x = novas.shift(); if (!x) { b.remove(); continue; } guardado.vistas = [...guardado.vistas, x.molde].slice(-60); b.replaceWith(this._botao(x)); }
  }
  _conta(molde) {
    const usos = leUsos(), h = new Date().getHours(), p = h < 5 ? "madrugada" : h < 12 ? "manha" : h < 18 ? "tarde" : "noite";
    (usos[molde] ??= {})[p] = (usos[molde][p] ?? 0) + 1; try { localStorage.setItem(USOS, JSON.stringify(usos)); } catch { /* sem espaço ou bloqueado: só não aprende */ }
  }

  _monta() {
    this._pronto = true;
    const raiz = this.attachShadow({ mode: "open" }), el = (t, a = {}, ...f) => { const e = document.createElement(t); for (const [k, v] of Object.entries(a)) k.startsWith("on") ? e.addEventListener(k.slice(2), v) : k in e && k !== "ariaLabel" ? (e[k] = v) : e.setAttribute(k, v); e.append(...f); return e; };
    const icone = (n) => { const i = el("ha-icon"); i.setAttribute("icon", n); return i; };
    const botao = (n, nome, faz) => { const b = el("button", { className: "icone", type: "button", title: nome, onclick: faz }, icone(n)); b.setAttribute("aria-label", nome); return b; };
    this._el = el;
    this._tela = el("canvas", { tabIndex: 0, onpointermove: (e) => this._mexe(e), onpointerleave: () => { this._olho = null; }, onclick: (e) => this._toque(e), onkeydown: (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); this._reage("carinho"); } } });
    this._tela.setAttribute("role", "button"); this._tela.setAttribute("aria-label", "Lobo-guará em pontos. Toque para fazer carinho.");
    this._estado = el("div", { className: "estado" }); this._estado.setAttribute("role", "status");
    this._abrir = botao("mdi:gamepad-variant-outline", "Brincar com o Guará", () => { this._brincar.hidden = !this._brincar.hidden; this._abrir.setAttribute("aria-expanded", String(!this._brincar.hidden)); });
    this._abrir.setAttribute("aria-expanded", "false");
    this._cancela = botao("mdi:stop-circle-outline", "Cancelar a tarefa", () => this._hass.callService("button", "press", { entity_id: this._cfg.cancelar }).catch(() => this._reage("triste")));
    this._nova = botao("mdi:message-plus-outline", "Começar outra conversa", () => { Object.assign(guardado, { mensagens: [], conversa: null, lado: "", assunto: "" }); this._pinta(); this._troca(); this._campo.focus(); });
    this._voz = botao("mdi:volume-off", "Responder em voz", () => {
      const liga = this._hass.states[this._cfg.voz]?.state !== "on";
      this._hass.callService("switch", liga ? "turn_on" : "turn_off", { entity_id: this._cfg.voz }).then(() => this._reage(liga ? "aulido" : "orelha"), () => this._reage("triste"));
    });
    this._modos = botao("mdi:theme-light-dark", "Modos automáticos: noturno e cinema", () => this._hass.callService("switch", "toggle", { entity_id: this._cfg.modos }).catch(() => this._reage("triste")));
    this._brincar = el("div", { className: "brincar", hidden: true }, ...BRINCADEIRAS.map(([r, i, n]) => botao(i, n, () => (r === "roupa" ? this._trocaRoupa() : this._reage(r)))));
    this._foraTexto = el("span"); this._fora = el("div", { className: "fora", hidden: true }, icone("mdi:robot-outline"), this._foraTexto, botao("mdi:stop-circle-outline", "Parar o OpenBot", () => this._hass.callService("button", "press", { entity_id: this._cfg.parar }).catch(() => this._reage("triste"))));
    this._fora.setAttribute("role", "status");
    this._defeitoTexto = el("span"); this._defeito = el("div", { className: "nota", hidden: true }, this._defeitoTexto); this._defeito.setAttribute("role", "status");
    this._ideiaTexto = el("span"); this._ideiaSim = el("button", { type: "button", onclick: () => this._responde(true) }, "Criar automação"); this._ideiaNao = el("button", { type: "button", onclick: () => this._responde(false) }, "Agora não");
    this._ideia = el("div", { className: "nota", hidden: true }, this._ideiaTexto, el("div", {}, this._ideiaSim, this._ideiaNao));
    this._falas = el("div", { className: "falas" }); this._falas.setAttribute("aria-live", "polite");
    this._pedidos = el("div", { className: "pedidos", onpointerdown: () => { this._mexendo = Date.now(); } });
    this._campo = el("input", { type: "text", maxLength: 1000, autocomplete: "off", placeholder: "Fale com o Guará", onkeydown: (e) => e.stopPropagation() });
    this._campo.setAttribute("aria-label", "Mensagem para o Guará"); this._campo.setAttribute("enterkeyhint", "send");
    this._envia = el("button", { className: "envia", type: "submit" }, icone("mdi:arrow-up")); this._envia.setAttribute("aria-label", "Enviar");
    const form = el("form", { onsubmit: (e) => { e.preventDefault(); this._pergunta(this._campo.value); } }, this._campo, this._envia);
    raiz.append(el("style", {}, ESTILO), el("ha-card", {}, el("div", { className: "cena" }, this._tela),
      el("div", { className: "lado" }, el("div", { className: "topo" }, el("div", { className: "nome" }, el("h2", {}, "Guará"), this._estado), el("div", { className: "acoes" }, this._cancela, this._voz, this._modos, this._abrir, botao("mdi:shield-home-outline", "Permissão para controlar a casa", () => this._detalhe()), this._nova)), this._brincar, this._defeito, this._falas, this._fora, this._ideia, this._pedidos, form)));
    this._x = null; this._reacao = null; this._mexeu = Date.now(); this._proxima = Date.now() + 9000; this._calmo = matchMedia("(prefers-reduced-motion: reduce)");
    this._pinta();
  }

  connectedCallback() {
    this._vis = new IntersectionObserver(([e]) => { this._naTela = e.isIntersecting; this._agenda(0); }); this._vis.observe(this);
    this._tam = new ResizeObserver(() => { this._feito = null; this._agenda(0); }); this._tam.observe(this._tela);
    this._volta = () => this._agenda(0); document.addEventListener("visibilitychange", this._volta);
    this._gira = setInterval(() => this._troca(true), TROCA);
  }
  disconnectedCallback() { this._vis?.disconnect(); this._tam?.disconnect(); document.removeEventListener("visibilitychange", this._volta); clearTimeout(this._relogio); clearInterval(this._gira); clearTimeout(this._depois); this._naTela = false; }

  /* --- conversa --- */
  _mostraEstado() {
    const h = this._hass, c = this._cfg; if (!h) return;
    const tarefa = h.states[c.tarefa]?.state, fora = this._sit === "sem_contato", chave = this._sit === "sem_chave";
    this._estado.textContent = this._fazendo || (fora ? "Sem contato com a TV box" : chave ? "Falta a chave do modelo na TV box" : this._sit === "trabalhando" ? `Trabalhando: ${tarefa && tarefa !== "unknown" ? tarefa : "tarefa em andamento"}`
      : h.states[c.permitir]?.state === "off" ? "Pronto, sem permissão para controlar a casa" : ({ noturno: "Pronto, falando baixo", cinema: "Pronto, sem interromper a TV" })[h.states[c.situacao]?.attributes.modo] ?? "Pronto");
    const modos = h.states[c.modos]?.state, modo = h.states[c.situacao]?.attributes.modo; this._modos.hidden = modos !== "on" && modos !== "off"; this._modos.setAttribute("aria-pressed", String(modos === "on")); this._modos.firstChild.setAttribute("icon", modo === "cinema" ? "mdi:movie-open-outline" : modo === "noturno" ? "mdi:weather-night" : "mdi:theme-light-dark");
    this._cancela.hidden = this._sit !== "trabalhando"; this._nova.hidden = !guardado.mensagens.length || !!this._ocupado;
    const o = h.states[c.openbot]; this._fora.hidden = !OCUPADO.has(o?.state); this._foraTexto.textContent = o?.state === "esperando_voce" ? "O OpenBot precisa de você. Abra o OpenBot." : `OpenBot trabalhando: ${o?.attributes.pedido ?? ""}`; this._foraTexto.title = o?.attributes.pedido ?? "";
    const p = h.states[c.problema], quais = p?.state === "on" ? p.attributes.problemas ?? [] : []; this._defeito.hidden = !quais.length; this._defeitoTexto.textContent = quais.join(" ");
    // Só o administrador pode criar automações no Home Assistant.
    const ideia = h.states[c.situacao]?.attributes.sugestao; this._ideia.hidden = !ideia || !h.user?.is_admin || !!this._ocupado; this._ideiaTexto.textContent = ideia ? `${ideia.texto} Quer que isso aconteça sozinho?` : "";
    const voz = h.states[c.voz]?.state; this._voz.hidden = voz !== "on" && voz !== "off"; this._voz.setAttribute("aria-pressed", String(voz === "on")); this._voz.firstChild.setAttribute("icon", voz === "on" ? "mdi:volume-high" : "mdi:volume-off");
    this._campo.disabled = fora || chave; this._envia.disabled = fora || chave || !!this._ocupado;
    for (const b of this._pedidos.children) b.disabled = this._envia.disabled || !!b._velha;
  }
  _pinta() {
    const h = new Date().getHours(), oi = h < 5 || h >= 18 ? "Boa noite!" : h < 12 ? "Bom dia!" : "Boa tarde!";
    const lista = guardado.mensagens.length ? guardado.mensagens : [{ texto: `${oi} Em que posso ajudar?` }];
    this._falas.replaceChildren(...lista.filter((m) => m.texto).map((m) => { const e = document.createElement("div"); e.className = `fala${m.eu ? " eu" : ""}${m.erro ? " erro" : ""}`; e.textContent = m.texto; if (m.titulo) { const t = document.createElement("div"); t.className = "de"; t.textContent = m.titulo; e.prepend(t); } return e; }));
    this._falas.scrollTop = this._falas.scrollHeight; this._pedidos.hidden = !!this._ocupado; this._mostraEstado();
  }
  async _pergunta(texto) {
    texto = texto.trim(); if (!texto || this._ocupado || this._envia.disabled) return;
    const resposta = { texto: "" }; guardado.mensagens.push({ eu: true, texto }, resposta); guardado.mensagens = guardado.mensagens.slice(-40);
    this._campo.value = ""; this._ocupado = "pensando"; this._reacao = null; this._mexeu = Date.now(); this._fazendo = "Pensando"; this._pinta(); this._agenda(0);
    let usou = "", fim = null, solta = null;
    const acabou = new Promise((ok) => { fim = ok; });
    const falha = (motivo) => { resposta.texto = motivo; resposta.erro = true; };
    const trata = (ev) => {
      const d = ev.data ?? {};
      if (ev.type === "intent-progress" && d.chat_log_delta) {
        const p = d.chat_log_delta;
        if (p.tool_calls?.length) { usou = p.tool_calls.at(-1).tool_name; guardado.lado = LADO[usou] ?? guardado.lado; guardado.assunto = ASSUNTO[usou] ?? guardado.assunto; this._fazendo = FERRAMENTAS[usou] ?? "Pensando"; this._ocupado = "pesquisando"; }
        else if (p.role === "assistant") { if (resposta.texto) resposta.texto += "\n"; this._ocupado = "pensando"; }
        if (typeof p.content === "string" && p.role !== "tool_result" && p.content) { resposta.texto += p.content; this._ocupado = "respondendo"; this._fazendo = "Respondendo"; }
        this._pinta();
      } else if (ev.type === "intent-end") {
        const r = d.intent_output ?? {}; guardado.conversa = r.conversation_id ?? guardado.conversa;
        const fala = r.response?.speech?.plain?.speech?.trim(); if (fala) resposta.texto = fala;
        if (r.response?.response_type === "error") resposta.erro = true;
      } else if (ev.type === "error") { falha(d.message || "Não consegui responder."); fim(); } else if (ev.type === "run-end") fim();
    };
    try {
      const c = this._cfg, qual = assistente(c.pipeline_id ? [] : (await this._hass.callWS({ type: "assist_pipeline/pipeline/list" })).pipelines, c);
      if (!qual) { falha("Falta um assistente com o Guará: crie em Configurações, Assistentes de voz."); fim(); }
      else solta = await this._hass.connection.subscribeMessage(trata, { type: "assist_pipeline/run", start_stage: "intent", end_stage: "intent", input: { text: texto }, pipeline: qual, conversation_id: guardado.conversa }, { resubscribe: false });
      await Promise.race([acabou, new Promise((ok) => setTimeout(ok, 180000))]);
      if (!resposta.texto) falha("O Guará não respondeu. Tente de novo.");
    } catch (e) { falha("Não consegui falar com o Home Assistant. Tente de novo."); }
    try { await solta?.(); } catch { /* a conexão pode já ter acabado */ }
    this._ocupado = this._fazendo = null;
    this._reage(resposta.erro ? "triste" : usou === "tocar_musica" ? "danca" : usou === "controlar_aparelho" ? "piscadela" : "lambida"); this._pinta(); this._troca();
  }
  /* A automação nasce com a permissão de quem tocou, pelo mesmo caminho do editor do Home Assistant. */
  async _responde(criar) {
    const h = this._hass, ideia = h.states[this._cfg.situacao]?.attributes.sugestao; if (!ideia) return;
    this._ideiaSim.disabled = this._ideiaNao.disabled = true;
    try {
      if (criar) await h.callApi("POST", `config/automation/config/${Date.now()}`, ideia.automacao);
      await h.callService("guara", "responder_sugestao", { chave: ideia.chave });
      if (criar) { guardado.mensagens.push({ texto: `Criei a automação "${ideia.automacao.alias}". Para mudar ou apagar, abra Configurações, Automações e cenas.` }); this._reage("danca"); }
    } catch (e) { guardado.mensagens.push({ texto: "Não consegui criar a automação. Tente de novo.", erro: true }); this._reage("triste"); }
    this._ideiaSim.disabled = this._ideiaNao.disabled = false; this._pinta();
  }
  _detalhe() { this.dispatchEvent(new CustomEvent("hass-more-info", { bubbles: true, composed: true, detail: { entityId: this._cfg.permitir } })); }

  /* --- lobinho --- */
  _reage(nome) { this._reacao = nome; this._desde = Date.now(); this._mexeu = Date.now(); this._agenda(0); }
  _trocaRoupa() { const l = Object.keys(D.ROUPAS); this._roupa = l[(l.indexOf(this._vestida) + 1) % l.length]; this._reage("piscadela"); }
  _celula(e) { const r = this._tela.getBoundingClientRect(); return [Math.floor((e.clientX - r.left) / Q), Math.floor((e.clientY - r.top) / Q)]; }
  _noLobo([x, y]) { return x >= this._x - 1 && x <= this._x + 21 && y >= this._topo - 1 && y <= this._topo + 27; }
  _mexe(e) {
    const c = this._celula(e); this._olho = c;
    // Passar o dedo ou o mouse para lá e para cá sobre ele também é carinho.
    if (this._noLobo(c)) { this._afago = (this._afago ?? 0) + Math.abs(c[0] - (this._ultimo?.[0] ?? c[0])); if (this._afago > 40 && !this._reacao) { this._afago = 0; this._reage("carinho"); } } else this._afago = 0;
    this._ultimo = c; this._agenda(40);
  }
  _toque(e) {
    const c = this._celula(e); this.dispatchEvent(new CustomEvent("haptic", { bubbles: true, composed: true, detail: "light" })); this._mexeu = Date.now();
    if (this._sit === "sem_contato") return;
    if (this._noLobo(c)) return this._reage(["carinho", "carinho", "lambida", "amor", "pata"][Math.floor(Math.random() * 5)]);
    if (this._ocupado) return;
    // O céu também responde: ele olha curioso para a lua, põe óculos para o sol e a nuvem tocada chove um pouco.
    const perto = (o, w, h) => o && c[0] >= o[0] - 2 && c[0] <= o[0] + w + 1 && c[1] >= o[1] - 2 && c[1] <= o[1] + h + 1, { sol, lua, nuvens = [] } = this._onde ?? {};
    if (perto(lua, 7, 7)) return this._reage("curioso");
    if (perto(sol, 6, 6)) { this._roupa = "oculos"; return this._reage("estrelas"); }
    if (nuvens.some((o) => perto(o, 12, 3))) { this._chuvinha = Date.now() + 7000; return this._reage("sacode"); }
    // No chão ou no resto do céu: cai uma fruta ali, e ele vai buscar.
    this._fruta = { x: Math.max(1, Math.min(this._cols - 5, c[0])), y: Math.min(c[1], this._linhas - CHAO) }; this._reacao = null; this._agenda(0);
  }
  _agenda(ms) { clearTimeout(this._relogio); if (this._naTela && !document.hidden) this._relogio = setTimeout(() => this._quadro(), ms); }

  _situa(agora) {
    const t = Math.floor(agora / 500), hora = new Date(agora).getHours(), tempo = this._z.c, mes = new Date(agora).getMonth(), dia = new Date(agora).getDate();
    const auto = NOITE(hora) ? "touca" : /rain|pour/.test(tempo) ? "capa" : mes === 11 || (mes === 0 && dia <= 6) ? "natal" : mes === 5 ? "palha" : mes === 8 && dia >= 22 ? "flor" : "natural";
    const p = { ...D.BASE, roupa: this._roupa ?? auto }; this._vestida = p.roupa;
    if (this._sit === "sem_contato") return [Object.assign(p, { pose: "deitado", olhos: "fechado", solta: "z" }), agora % 1e6, 300];
    if (this._reacao) {
      let r = D.REACOES[this._reacao], ms = agora - this._desde;
      if (ms >= soma(r) * r.vezes) { this._reacao = r.depois ?? null; this._desde = agora; this._proxima = agora + 12000 + Math.random() * 20000; ms = 0; r = D.REACOES[this._reacao]; }
      if (r) { p.solta = r.solta ?? ""; let resto = ms % soma(r); for (const [dura, muda] of r.q) { if (resto < dura) { Object.assign(p, muda); break; } resto -= dura; } return [p, ms, this._calmo.matches ? 200 : 70]; }
    }
    if (this._fruta) return this._busca(p, agora);
    let espera = 250; const faz = this._ocupado ?? (this._sit === "trabalhando" ? "escrevendo" : this._sit === "sem_chave" ? "erro" : "");
    if (faz === "pensando") Object.assign(p, { pose: "sentado", solta: "ponto", olhar: [[-1, -1], [0, -1], [1, -1], [0, -1]][Math.floor(t / 3) % 4] });
    else if (faz === "pesquisando") Object.assign(p, { olhar: [[-1, 1], [0, 1], [1, 1], [0, 1]][t % 4], passo: 1 + (t % 2), vira: Math.floor(t / 6) % 2 });
    else if (faz === "respondendo") { Object.assign(p, { boca: ["aberta", "", "mastiga", ""][Math.floor(agora / 170) % 4], cauda: Math.floor(t / 2) % 2, olhar: [1, 0] }); espera = 120; }
    else if (faz === "escrevendo") Object.assign(p, { pose: "sentado", pata: 1 + (t % 2), olhar: [1, t % 2] });
    else if (faz === "erro") Object.assign(p, { pose: "sentado", olhos: "triste", orelha: 1 });
    else if (NOITE(hora) && agora - this._mexeu > 60000 && !this._campo.matches(":focus")) return [Object.assign(p, { pose: "deitado", olhos: "fechado", solta: "z", dy: Math.floor(t / 4) % 2 }), agora % 1e6, 300];
    else {
      if (agora > this._proxima && !this._calmo.matches) { this._reacao = this._mania(tempo, NOITE(hora) || this._z.alt < -6); this._desde = agora; }
      p.cauda = [0, 0, 0, 1][Math.floor(t / 2) % 4];
      if (this._olho) { const [x, y] = this._olho, dx = x - this._x - 8, dy = y - this._topo - 10; p.olhar = [Math.abs(dx) < 4 ? 0 : Math.sign(dx), Math.abs(dy) < 4 ? 0 : Math.sign(dy)]; p.vira = dx > 26 ? 1 : 0; if (p.vira) p.olhar[0] *= -1; }
      else if (this._campo.matches(":focus")) p.olhar = [1, 1];
      else p.olhar = [[0, 0], [0, 0], [1, 0], [0, 0], [-1, 0], [0, 0]][Math.floor(t / 8) % 6];
    }
    if (agora % 5300 < 180 && p.olhos === "normal") { p.olhos = "fechado"; espera = 120; }
    return [p, agora % 1e6, espera];
  }
  _mania(tempo, noite) {
    const l = [...D.OCIOSO, ...Array(noite ? 2 : 0).fill("aulido"), ...Array(tempo.includes("lightning") ? 4 : 0).fill("susto")];
    return l[Math.floor(Math.random() * l.length)];
  }
  _busca(p, agora) {
    const f = this._fruta, chao = this._linhas - CHAO; f.vel = (f.vel ?? 0) + 0.35; f.y = Math.min(chao, f.y + f.vel);
    // A boca fica à esquerda do corpo, ou à direita quando ele está virado.
    const direita = f.x > this._x + 12, alvo = Math.max(1, Math.min(this._cols - 25, direita ? f.x - 15 : f.x - 5)), falta = alvo - this._x;
    if (Math.abs(falta) >= 1) { if (f.y >= chao - 8) this._x += Math.sign(falta); Object.assign(p, { passo: 1 + (Math.floor(agora / 140) % 2), vira: direita ? 1 : 0, cauda: 1, olhar: [-1, 1] }); return [p, 0, 70]; }
    if (f.y < chao) return [Object.assign(p, { vira: direita ? 1 : 0, olhar: [-1, 1] }), 0, 70];
    this._fruta = null; this._reage("fruta"); return [Object.assign(p, { pose: "deitado", olhos: "feliz", item: "fruta" }), 0, 70];
  }

  _ceuDeAgora(agora) {
    const s = this._hass?.states ?? {}, sol = s["sun.sun"], a = sol?.attributes ?? {}, d = new Date(agora), nasce = Date.parse(a.next_rising) - 864e5, poe = Date.parse(a.next_setting);
    const p = sol?.state === "above_horizon" && poe > nasce ? Math.min(1, Math.max(0, (agora - nasce) / (poe - nasce))) : null;
    return { c: agora < (this._chuvinha ?? 0) ? "rainy" : s[this._cfg.tempo]?.state ?? "", alt: a.elevation ?? 20, p, sobe: a.rising === true, sul: (this._hass?.config?.latitude ?? -1) < 0, hora: d.getHours() + d.getMinutes() / 60, mes: d.getMonth() + 1 };
  }
  _quadro() {
    const tela = this._tela, larg = tela.clientWidth, alt = tela.clientHeight; if (!larg || !alt) return this._agenda(500);
    const esc = Math.min(3, Math.ceil(devicePixelRatio || 1)), agora = Date.now(); this._cols = Math.ceil(larg / Q); this._linhas = Math.ceil(alt / Q); this._topo = this._linhas - 30;
    const centro = Math.floor((this._cols - 24) / 2); if (this._x === null || this._x > this._cols - 25) this._x = centro;
    const calmo = this._calmo.matches, z = this._ceuDeAgora(agora); this._z = z;
    const [p, ms, espera] = this._situa(agora), ritmo = calmo ? 60 : this._ritmo ?? 0.9;
    const chave = JSON.stringify([p, p.solta && Math.floor(ms / 110), this._x, this._fruta && Math.floor(this._fruta.y), larg, alt, Math.floor(agora / 1000 / ritmo), z.c, Math.round(z.alt)]);
    if (chave !== this._feito) {
      this._feito = chave; if (tela.width !== larg * esc || tela.height !== alt * esc) { tela.width = larg * esc; tela.height = alt * esc; }
      const g = tela.getContext("2d"), q = Q * esc, b = (x, y, w, h, cor) => { g.fillStyle = cor; g.fillRect(x * q, y * q, w * q, h * q); };
      const [cena, onde, passo] = cenario(this._cols, this._linhas, CHAO, calmo ? Math.floor(agora / 6e4) * 60 : agora / 1000, z); this._onde = onde; this._ritmo = passo;
      for (const [x, y, w, h, cor] of cena) b(x, y, w, h, `rgb(${cor})`);
      if (this._fruta) D.SIMBOLOS.fruta.forEach((l, y) => [...l].forEach((k, x) => { if (k !== ".") b(Math.round(this._fruta.x) + x, Math.floor(this._fruta.y) + y, 1, 1, COR[k]); }));
      for (const [x, y, k] of [...noAr(p.solta, ms, D.CABECA_Y[p.pose]), ...pontos(p)]) b(this._x + x, this._topo + y, 1, 1, COR[k]);
    }
    this._agenda(calmo ? Math.max(espera, 300) : Math.min(espera, (this._ritmo ?? 0.9) * 1000));
  }
}
if (globalThis.customElements && !customElements.get("guara-card")) {
  customElements.define("guara-card", GuaraCard);
  (window.customCards ??= []).push({ type: "guara-card", name: "Guará", description: "O lobinho e a conversa com ele." });
}
