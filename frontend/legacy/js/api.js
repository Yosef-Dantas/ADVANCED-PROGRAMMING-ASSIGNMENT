/* ===== Integração com o backend =====
 Para conectar: defina MOCK=false e ajuste API. Contratos esperados:
 GET  /resumo -> {periodo,total,em_revisao,resolvidas,variacao,comparativo,
                  semanas:[{rotulo,faixa,total}],setores:[{nome,total}],epis:[{nome,total}]}
 GET  /ocorrencias?de&ate&setor&epi&tratativa&pagina&limite -> {total,itens:[Ocorrencia]}
 GET  /ocorrencias/:id -> Ocorrencia
 POST /analises (multipart: video, setor, local) -> {arquivo,setor,local,janela_s,itens:[Ocorrencia]}
 Ocorrencia: {id,data:"2026-11-26T09:42",setor,video,epi,tratativa,local,arquivo,
              instante(s),janela:[ini,fim](s),confianca,video_url?}
 Se video_url vier preenchido, o vídeo aparece no player da ocorrência. */
const API = "/api",
  MOCK = true;
const $ = (s) => document.querySelector(s),
  esc = (s) =>
    String(s).replace(
      /[&<>"]/g,
      (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c],
    );
const p2 = (n) => String(n).padStart(2, "0"),
  mmss = (s) => p2((s / 60) | 0) + ":" + p2(s % 60),
  fd = (d) =>
    d.slice(8, 10) +
    "/" +
    d.slice(5, 7) +
    "/" +
    d.slice(0, 4) +
    " · " +
    d.slice(11, 16);
const EPI = {
    Capacete: "#f59e0b",
    Colete: "#10b981",
    Óculos: "#0ea5e9",
    Luvas: "#8b5cf6",
  },
  ST = { Aberta: "open", "Em revisão": "rev", Resolvida: "ok" };
const LOC = {
  Produção: ["Linha de montagem", "Linha de embalagem", "Área de soldagem"],
  Manutenção: ["Oficina mecânica", "Oficina elétrica"],
  Expedição: ["Doca de carregamento", "Área de conferência"],
  Almoxarifado: ["Corredor de estoque", "Área de recebimento"],
  Qualidade: ["Laboratório", "Inspeção final"],
  Logística: ["Pátio interno", "Área de paletização"],
  "Pátio externo": ["Portaria", "Estacionamento de cargas"],
};
const VID = {
  Produção: "VID-01",
  Manutenção: "VID-02",
  Expedição: "VID-03",
  Almoxarifado: "VID-04",
  Qualidade: "VID-05",
  Logística: "VID-06",
  "Pátio externo": "VID-07",
};

/* ----- dados simulados (substituídos pelo backend quando MOCK=false) ----- */
let seed = 7;
const rnd = () => (seed = (seed * 16807) % 2147483647) / 2147483647;
const mix = (a) => {
    for (let i = a.length - 1; i > 0; i--) {
      const j = (rnd() * (i + 1)) | 0;
      [a[i], a[j]] = [a[j], a[i]];
    }
    return a;
  },
  rep = (o) => Object.entries(o).flatMap(([k, n]) => Array(n).fill(k));
const S = mix(
    rep({ Produção: 19, Manutenção: 14, Expedição: 9, Almoxarifado: 6 }),
  ),
  E = mix(rep({ Capacete: 23, Colete: 15, Óculos: 10 })),
  T = mix(rep({ Resolvida: 31, "Em revisão": 11, Aberta: 6 }));
const W = [
    [1, 7, 8],
    [8, 14, 11],
    [15, 21, 13],
    [22, 26, 16],
  ],
  extra = [];
const D = W.flatMap(([a, b, n]) =>
  Array.from({ length: n }, () => [
    a + ((rnd() * (b - a + 1)) | 0),
    7 + ((rnd() * 11) | 0),
    (rnd() * 60) | 0,
  ]),
).sort((x, y) => x[0] - y[0] || x[1] - y[1] || x[2] - y[2]);
const db = D.map((d, i) => {
  const s = S[i],
    n = 10 + ((rnd() * 110) | 0),
    a = n - (n % 10);
  return {
    id: "EPI-" + String(i + 1).padStart(3, "0"),
    data: `2026-11-${p2(d[0])}T${p2(d[1])}:${p2(d[2])}`,
    setor: s,
    video: VID[s],
    epi: E[i],
    tratativa: T[i],
    local: LOC[s][0],
    arquivo:
      s
        .normalize("NFD")
        .replace(/[\u0300-\u036f]/g, "")
        .toLowerCase()
        .replace(/\W/g, "") + ".mp4",
    instante: n,
    janela: [a, a + 10],
    confianca: 88 + ((rnd() * 10) | 0),
  };
});
const cnt = (k) =>
  Object.entries(db.reduce((m, o) => ((m[o[k]] = (m[o[k]] || 0) + 1), m), {}))
    .map(([nome, total]) => ({ nome, total }))
    .sort((a, b) => b.total - a.total);
async function call(path, mock, opt) {
  if (MOCK) return mock();
  const r = await fetch(API + path, opt);
  if (!r.ok) throw new Error("HTTP " + r.status);
  return r.json();
}
const api = {
  resumo: () =>
    call("/resumo", () => ({
      periodo: "01–26 NOV 2026",
      total: db.length,
      em_revisao: db.filter((o) => o.tratativa === "Em revisão").length,
      resolvidas: db.filter((o) => o.tratativa === "Resolvida").length,
      variacao: 20,
      comparativo: "01–26 out.",
      semanas: W.map(([a, b], i) => ({
        rotulo: "Semana " + (i + 1),
        faixa: p2(a) + "–" + p2(b),
        total: db.filter(
          (o) => +o.data.slice(8, 10) >= a && +o.data.slice(8, 10) <= b,
        ).length,
      })),
      setores: cnt("setor"),
      epis: cnt("epi"),
    })),
  lista: (f) =>
    call("/ocorrencias?" + new URLSearchParams(f), () => {
      const r = db
        .filter(
          (o) =>
            (!f.de || o.data.slice(0, 10) >= f.de) &&
            (!f.ate || o.data.slice(0, 10) <= f.ate) &&
            (!f.setor || o.setor === f.setor) &&
            (!f.epi || o.epi === f.epi) &&
            (!f.tratativa || o.tratativa === f.tratativa),
        )
        .reverse();
      return {
        total: r.length,
        itens: r.slice((f.pagina - 1) * f.limite, f.pagina * f.limite),
      };
    }),
  ocorrencia: (id) =>
    call("/ocorrencias/" + id, () => db.concat(extra).find((o) => o.id === id)),
  analisar: (fd) =>
    call(
      "/analises",
      () => {
        const s = fd.get("setor"),
          l = fd.get("local"),
          n = fd.get("video")?.name || "gravacao-exemplo.mp4";
        const itens = [
          ["Capacete", 16],
          ["Colete", 37],
        ].map(([e, n2]) => {
          const a = n2 - (n2 % 10),
            o = {
              id: "EPI-" + String(49 + extra.length).padStart(3, "0"),
              data: new Date().toISOString().slice(0, 16),
              setor: s,
              video: VID[s],
              epi: e,
              tratativa: "Aberta",
              local: l,
              arquivo: n,
              instante: n2,
              janela: [a, a + 10],
              confianca: 92,
            };
          extra.push(o);
          return o;
        });
        return { arquivo: n, setor: s, local: l, janela_s: 10, itens };
      },
      { method: "POST", body: fd },
    ),
};
