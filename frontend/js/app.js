/* ----- ícones e componentes ----- */
const ic = (p, s = 20) =>
  `<svg width="${s}" height="${s}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${p}</svg>`;
const I = {
  grid: '<path d="M4 4h6v6H4zM14 4h6v6h-6zM4 14h6v6H4zM14 14h6v6h-6z"/>',
  cam: '<path d="M3 7h12v10H3zM15 11l6-3v8l-6-3"/>',
  doc: '<path d="M6 3h9l4 4v14H6zM9 12h7M9 16h7"/>',
  sun: '<circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M2 12h2M20 12h2M5 5l1.5 1.5M17.5 17.5L19 19M5 19l1.5-1.5M17.5 6.5L19 5"/>',
  moon: '<path d="M20 14A8 8 0 0 1 10 4a8 8 0 1 0 10 10z"/>',
  user: '<circle cx="12" cy="8" r="4"/><path d="M4 21c0-4 4-6 8-6s8 2 8 6"/>',
  menu: '<path d="M4 6h16M4 12h16M4 18h16"/>',
  shield:
    '<path d="M12 2l8 3v6c0 5-3.5 9-8 11-4.5-2-8-6-8-11V5z"/><path d="M8 14a4 4 0 0 1 8 0M7 14h10M12 9.5V11"/>',
};
const epi = (n) =>
    `<span class="bd e" style="--c:${EPI[n] || "#71717a"}">${n}</span>`,
  st = (n) => `<span class="bd" style="--c:var(--${ST[n]})">${n}</span>`;
const err =
  '<p class="em">Não foi possível carregar os dados. Verifique a conexão com o servidor e tente novamente.</p>';
const tbl = (it) =>
  `<div class="tw"><table><thead><tr><th>ID</th><th>Data e hora</th><th>Setor / vídeo</th><th>EPI ausente</th><th>Tratativa</th><th>Origem</th></tr></thead><tbody>${it.map((o) => `<tr class="rw" data-go="ocorrencia-${o.id}"><td class="id">${o.id}</td><td class="nm">${fd(o.data)}</td><td>${o.setor} / ${o.video}</td><td>${epi(o.epi)}</td><td>${st(o.tratativa)}</td><td>Vídeo gravado</td></tr>`).join("") || '<tr><td colspan="6" class="em">Nenhuma ocorrência encontrada com esses filtros.</td></tr>'}</tbody></table></div>`;

/* ----- shell ----- */
const F0 = {
    de: "",
    ate: "",
    setor: "",
    epi: "",
    tratativa: "",
    pagina: 1,
    limite: 10,
  },
  state = { f: { ...F0 }, report: null };
let prevURL;
$("#app").innerHTML =
  `<aside class="sb" id="sb"><div class="logo"><div class="lg">${ic(I.shield, 26)}</div><div><b>EPI Monitor</b><small>Segurança do Trabalho</small></div></div><div class="cat">Operação</div><nav class="nav">${[
    ["visao-geral", "Visão geral", I.grid],
    ["monitoramento", "Monitoramento", I.cam],
    ["ocorrencias", "Ocorrências", I.doc],
  ]
    .map(([h, t, i]) => `<a href="#${h}" data-k="${h}">${ic(i)}${t}</a>`)
    .join(
      "",
    )}</nav><div class="me"><div class="av" title="Sem foto de perfil">${ic(I.user)}</div><div><b>Gerência</b><small>Unidade Industrial 01</small></div></div></aside><div class="mn"><header class="top"><button class="ib menu" id="mb" aria-label="Abrir menu">${ic(I.menu)}</button><span class="crumb" id="crumb"></span><span id="chip"></span><div class="rt"><button class="ib" id="th" aria-label="Alternar tema claro e escuro"></button><span class="pill">Dados simulados</span></div></header><main id="main"></main></div><div class="ov" id="ov"></div>`;
const M = $("#main"),
  root = document.documentElement;
try {
  const t = localStorage.getItem("epi-tema");
  if (t) root.dataset.theme = t;
} catch (e) {}
const isDark = () =>
  root.dataset.theme
    ? root.dataset.theme === "dark"
    : matchMedia("(prefers-color-scheme:dark)").matches;
const paintTheme = () => {
  $("#th").innerHTML = ic(isDark() ? I.sun : I.moon);
};
paintTheme();
$("#th").onclick = () => {
  root.dataset.theme = isDark() ? "light" : "dark";
  try {
    localStorage.setItem("epi-tema", root.dataset.theme);
  } catch (e) {}
  paintTheme();
};
const drawer = (o) => {
  $("#sb").classList.toggle("open", o);
  $("#ov").classList.toggle("open", o);
};
$("#mb").onclick = () => drawer(true);
$("#ov").onclick = () => drawer(false);
document.addEventListener("click", (e) => {
  const t = e.target.closest("[data-go],[data-setor],[data-p],[data-clear]");
  if (!t) return;
  if (t.dataset.setor !== undefined)
    state.f = { ...F0, setor: t.dataset.setor };
  if (t.dataset.clear !== undefined) {
    state.f = { ...F0 };
    return ocorr();
  }
  if (t.dataset.p) {
    state.f.pagina += +t.dataset.p;
    return load();
  }
  location.hash = t.dataset.go;
});
M.addEventListener("change", (e) => {
  const k = e.target.dataset.f;
  if (k) {
    state.f[k] = e.target.value;
    state.f.pagina = 1;
    load();
  }
});

/* ----- telas ----- */
async function visao() {
  const r = await api.resumo(),
    l = await api.lista({ ...F0, limite: 3 }),
    top = Math.ceil(Math.max(...r.semanas.map((s) => s.total)) / 5) * 5,
    mx = Math.max(...r.setores.map((s) => s.total));
  $("#chip").innerHTML = `<span class="pill y dt">${r.periodo}</span>`;
  M.innerHTML = `<div class="ph"><div><h1>Visão geral</h1><p class="sub">Ocorrências de EPI e acompanhamento das tratativas.</p></div><button class="b p" data-go="monitoramento">Analisar vídeo</button></div>
 <div class="g k3"><div class="c kp"><span>Ocorrências registradas</span><strong>${r.total}</strong><em style="color:var(--rev)">↑ ${r.variacao}% vs. ${r.comparativo}</em></div><div class="c kp"><span>Em revisão</span><strong>${r.em_revisao}</strong><em>Com análise iniciada</em></div><div class="c kp"><span>Resolvidas</span><strong>${r.resolvidas}</strong><em style="color:var(--ok)">${((r.resolvidas / r.total) * 100).toFixed(1).replace(".", ",")}% das registradas</em></div></div>
 <div class="g s75"><div class="c"><h2>Ocorrências do mês</h2><p class="sub">Total por faixa semanal</p><div class="bars">${r.semanas.map((s) => `<div class="col"><span class="v">${s.total}</span><div class="bar" style="height:${(s.total / top) * 85}%"></div></div>`).join("")}</div><div class="lbs">${r.semanas.map((s) => `<div><b>${s.rotulo}</b><small>${s.faixa}</small></div>`).join("")}</div></div>
 <div class="c"><h2>Ocorrências por setor</h2><p class="sub">Selecione um setor para ver as ocorrências dele</p><div style="margin-top:12px">${r.setores.map((s) => `<button class="sr" data-setor="${esc(s.nome)}" data-go="ocorrencias"><b>${s.nome}</b><div class="tr"><i style="width:${(s.total / mx) * 100}%"></i></div><span>${s.total}</span></button>`).join("")}</div></div></div>
 <div class="c"><div class="hd"><div><h2>Ocorrências recentes</h2><p class="sub">Por EPI ausente: ${r.epis.map((e) => e.nome + " " + e.total).join(" / ")}</p></div><button class="b" data-clear data-go="ocorrencias">Ver ocorrências</button></div>${tbl(l.itens)}</div>`;
}
function monit() {
  M.innerHTML = `<div class="ph"><div><h1>Monitoramento</h1><p class="sub">Envie uma gravação para inspecionar o uso de EPI em janelas de 10 segundos.</p></div></div>
 <div class="g s75"><div class="c"><h2>Nova análise de vídeo</h2><label class="drop" for="vf" style="margin-top:16px"><strong>Selecionar vídeo</strong><span>Escolha um arquivo de vídeo no seu dispositivo.</span><small>Você pode visualizar a gravação antes de iniciar a análise.</small></label><input id="vf" type="file" accept="video/*" hidden><div class="pv" id="pv"></div>
 <div class="fm"><label>Setor<select class="in" id="fs">${Object.keys(LOC)
   .map((s) => `<option>${s}</option>`)
   .join(
     "",
   )}</select></label><label>Local<select class="in" id="fl"></select></label></div>
 <button class="b p" id="go">Gerar relatório</button></div>
 <div><div class="c"><h2>Como a análise funciona</h2><ol class="st"><li>1. Envie uma gravação e informe o setor e o local.</li><li>2. A gravação é dividida em janelas de 10 s.</li><li>3. Consulte o relatório daquela gravação.</li></ol></div><div class="c" style="margin-top:24px;background:var(--hd)"><h2>Evolução proposta</h2><p class="sub" style="margin-top:8px">Uma câmera fixa poderá fornecer as imagens para a inspeção contínua na empresa.</p></div></div></div>`;
  const fs = $("#fs"),
    fl = $("#fl"),
    fill = () =>
      (fl.innerHTML = LOC[fs.value]
        .map((x) => `<option>${x}</option>`)
        .join(""));
  fs.onchange = fill;
  fill();
  $("#vf").onchange = (e) => {
    const f = e.target.files[0];
    if (!f) return;
    if (prevURL) URL.revokeObjectURL(prevURL);
    prevURL = URL.createObjectURL(f);
    $("#pv").innerHTML =
      `<video controls src="${prevURL}"></video><p>${esc(f.name)}</p>`;
  };
  $("#go").onclick = async (e) => {
    const b = e.target,
      d = new FormData(),
      f = $("#vf").files[0];
    if (f) d.append("video", f);
    d.append("setor", fs.value);
    d.append("local", fl.value);
    b.disabled = true;
    b.textContent = "Analisando…";
    try {
      state.report = await api.analisar(d);
      location.hash = "relatorio";
    } catch (x) {
      b.disabled = false;
      b.textContent = "Gerar relatório";
      alert("Não foi possível gerar o relatório. Tente novamente.");
    }
  };
}
function relat() {
  const r = state.report;
  if (!r) return (location.hash = "monitoramento");
  M.innerHTML = `<div class="ph"><div><h1>Relatório do vídeo</h1><p class="sub">Resultado da inspeção de uma gravação.</p></div><button class="b" data-go="monitoramento">Analisar outro vídeo</button></div>
 <div class="c" style="margin-bottom:24px"><h2>${esc(r.arquivo)}</h2><p class="sub" style="margin-top:6px">${esc(r.setor)} · ${esc(r.local)}</p></div>
 <div class="s3"><div class="c"><small>Janela de análise</small><strong>${r.janela_s} segundos</strong></div><div class="c"><small>Possíveis ocorrências</small><strong>${r.itens.length}</strong></div><div class="c"><small>Fonte</small><strong>Vídeo gravado</strong></div></div>
 <div class="c"><h2>Ocorrências da gravação</h2><div class="tw"><table><thead><tr><th>Instante no vídeo</th><th>EPI ausente</th><th>Janela analisada</th><th>Detalhes</th></tr></thead><tbody>${r.itens.map((o) => `<tr><td class="nm"><b>${mmss(o.instante)}</b></td><td>${epi(o.epi)}</td><td class="nm">${mmss(o.janela[0])}–${mmss(o.janela[1])}</td><td><button class="b" data-go="ocorrencia-${o.id}">Abrir detalhes</button></td></tr>`).join("") || '<tr><td colspan="4" class="em">Nenhuma falta de EPI identificada nesta gravação.</td></tr>'}</tbody></table></div></div>`;
}
function ocorr() {
  const f = state.f,
    o = (k, a, t) =>
      `<select class="in" data-f="${k}"><option value="">${t}</option>${a.map((x) => `<option${f[k] === x ? " selected" : ""}>${x}</option>`).join("")}</select>`,
    dt = (k) =>
      `<input class="in" type="date" data-f="${k}" value="${f[k]}" min="2026-11-01" max="2026-11-30">`;
  M.innerHTML = `<div class="ph"><div><h1>Ocorrências</h1><p class="sub">Consulte o histórico e abra uma ocorrência para revisar a evidência.</p></div></div>
 <div class="c" style="margin-bottom:24px"><h2>Filtros</h2><div class="fl"><label>De${dt("de")}</label><label>Até${dt("ate")}</label><label>Setor${o("setor", Object.keys(LOC), "Todos")}</label><label>EPI ausente${o("epi", Object.keys(EPI), "Todos")}</label><label>Tratativa${o("tratativa", Object.keys(ST), "Todas")}</label><button class="b" data-clear>Limpar filtros</button></div></div><div class="c" id="lst"></div>`;
  load();
}
async function load() {
  const L = $("#lst");
  if (!L) return;
  const f = state.f;
  L.innerHTML = '<p class="em">Carregando…</p>';
  try {
    const r = await api.lista(f),
      a = (f.pagina - 1) * f.limite,
      n = Math.ceil(r.total / f.limite);
    L.innerHTML = `<h2>${r.total} ${r.total === 1 ? "ocorrência" : "ocorrências"} no período</h2><p class="sub">Da mais recente para a mais antiga · fuso local da unidade UTC−03:00</p>${tbl(r.itens)}<div class="pg"><span class="sub">${r.total ? `Mostrando ${a + 1}–${a + r.itens.length} de ${r.total}` : ""}</span><div><button class="b" data-p="-1" ${f.pagina < 2 ? "disabled" : ""}>Anterior</button><button class="b" data-p="1" ${f.pagina >= n ? "disabled" : ""}>Próxima</button></div></div>`;
  } catch (e) {
    L.innerHTML = err;
  }
}
async function det(id) {
  const o = await api.ocorrencia(id);
  if (!o)
    return (M.innerHTML = `<div class="ph"><div><h1>Ocorrência não encontrada</h1><p class="sub">Confira o código ou volte ao histórico.</p></div><button class="b" data-go="ocorrencias">Voltar ao histórico</button></div>`);
  const h = +o.data.slice(11, 13) * 3600 + +o.data.slice(14, 16) * 60 + 16,
    hms = (s) =>
      p2((s / 3600) | 0) + ":" + p2(((s % 3600) / 60) | 0) + ":" + p2(s % 60);
  const tl = [
    [0, "Falta sinalizada no frame"],
    [7, "Ocorrência registrada"],
    [11, "Relatório disponível"],
  ].concat(
    o.tratativa === "Aberta" ? [] : [[372, "Revisão iniciada pela equipe"]],
  );
  const kv = [
    ["Setor", o.setor],
    ["Local", "Unidade 01 / " + o.local],
    ["Vídeo", o.video + " · " + o.arquivo],
    ["EPI obrigatório", o.epi],
    ["Confiança do modelo", o.confianca + "% · valor simulado"],
    ["Trecho no vídeo", mmss(o.janela[0]) + "–" + mmss(o.janela[1])],
  ];
  M.innerHTML = `<div class="ph"><div><h1>Ocorrência ${o.id}</h1><p class="sub">Possível ausência de ${o.epi.toLowerCase()} · ${o.setor} / ${o.local}.</p></div><button class="b" data-go="ocorrencias">Voltar ao histórico</button></div>
 <div class="g s75"><div class="c"><div class="hd"><h2>Evidência capturada</h2>${st(o.tratativa)}</div>
 <div class="vid"><span class="tag">Possível falta · ${o.epi}</span>${o.video_url ? `<video controls src="${esc(o.video_url)}"></video>` : `<div id="video-slot" data-ocorrencia="${o.id}">${ic(I.cam, 32)}<p>O vídeo desta ocorrência será exibido aqui quando o backend o enviar.</p></div>`}<span class="tc">${o.video} · ${o.setor} · ${mmss(o.instante)}</span></div>
 <p style="margin-top:16px"><b>Janela analisada ${mmss(o.janela[0])}–${mmss(o.janela[1])}</b></p><p class="sub">No vídeo ${mmss(o.instante)} · gravação informada em ${fd(o.data).slice(0, 10)}</p></div>
 <div class="c kv"><h2 style="margin-bottom:8px">Dados da ocorrência</h2>${kv.map(([k, v]) => `<div><small>${k}</small><b>${esc(v)}</b></div>`).join("")}</div></div>
 <div class="c"><h2>Linha do tempo</h2><div class="tl">${tl.map(([s, t]) => `<div><b>${hms(h + s)}</b><span>${t}</span></div>`).join("")}</div></div>`;
}

/* ----- roteador ----- */
const TT = {
  "visao-geral": "Inspeção de EPI",
  monitoramento: "Inspeção de EPI / Monitoramento",
  relatorio: "Monitoramento / Relatório",
  ocorrencias: "Inspeção de EPI / Ocorrências",
};
async function route() {
  const h = location.hash.slice(1) || "visao-geral",
    d = h.startsWith("ocorrencia-"),
    k = d ? "ocorrencias" : h === "relatorio" ? "monitoramento" : h;
  document
    .querySelectorAll(".nav a")
    .forEach((a) => a.classList.toggle("on", a.dataset.k === k));
  drawer(false);
  $("#chip").innerHTML = "";
  $("#crumb").textContent = d
    ? "Ocorrências / " + h.slice(11)
    : TT[h] || TT["visao-geral"];
  M.innerHTML = '<p class="em">Carregando…</p>';
  scrollTo(0, 0);
  try {
    d
      ? await det(h.slice(11))
      : h === "monitoramento"
        ? monit()
        : h === "relatorio"
          ? relat()
          : h === "ocorrencias"
            ? ocorr()
            : await visao();
  } catch (e) {
    M.innerHTML = err;
  }
}
addEventListener("hashchange", route);
route();
