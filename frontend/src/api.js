const TOKEN = "vigia-token";
const API = (import.meta.env.VITE_API_URL || "/api").replace(/\/$/, "");

export const sessao = {
  token: () => sessionStorage.getItem(TOKEN) || "",
  salvar: (token) => token ? sessionStorage.setItem(TOKEN, token) : sessionStorage.removeItem(TOKEN),
};

async function respostaErro(response) {
  const padrao = response.status >= 500
    ? "O serviço da aplicação apresentou uma falha interna."
    : `A solicitação não foi concluída (código ${response.status}).`;
  try {
    const texto = await response.text();
    if (!texto) return padrao;
    const body = JSON.parse(texto);
    const detail = body.erro || body.detail;
    return (Array.isArray(detail) ? detail.map((item) => item.msg).join("; ") : detail) || padrao;
  } catch (_) {
    return padrao;
  }
}

export async function request(path, options = {}) {
  const headers = new Headers(options.headers || {});
  const token = sessao.token();
  if (token) headers.set("Authorization", `Bearer ${token}`);
  if (options.body && !(options.body instanceof FormData) && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }
  let response;
  try {
    response = await fetch(API + path, { ...options, headers });
  } catch (_) {
    throw new Error("O serviço da aplicação está indisponível. Verifique se o backend está em execução.");
  }
  if (!response.ok) {
    const mensagem = (await respostaErro(response)) || `Erro ${response.status}`;
    if ((response.status === 401 || response.status === 403) && token) {
      sessao.salvar("");
      window.dispatchEvent(new CustomEvent("vigia:sessao-expirada", { detail: mensagem }));
    }
    throw new Error(mensagem);
  }
  return response.status === 204 ? null : response.json();
}

const json = (method, body) => ({ method, body: JSON.stringify(body) });

export const api = {
  configuracao: () => request("/autenticacao/configuracao"),
  configurar: (dados) => request("/autenticacao/configuracao-inicial", json("POST", dados)),
  loginSenha: (dados) => request("/autenticacao/senha", json("POST", dados)),
  async loginFacial(foto) {
    const body = new FormData(); body.append("foto", foto);
    return request("/autenticacao/facial", { method: "POST", body });
  },
  eu: () => request("/autenticacao/eu"),
  sair: () => request("/autenticacao/sair", { method: "POST" }),
  trabalhadores: (query = "") => request(`/trabalhadores${query}`),
  trabalhador: (id) => request(`/trabalhadores/${id}`),
  cadastrarTrabalhador: (body) => request("/trabalhadores", { method: "POST", body }),
  atualizarTrabalhador: (id, dados) => request(`/trabalhadores/${id}`, json("PATCH", dados)),
  trocarFotos: (id, body) => request(`/trabalhadores/${id}/fotos`, { method: "PUT", body }),
  excluirTrabalhador: (id) => request(`/trabalhadores/${id}`, { method: "DELETE" }),
  indicadores: (query = "") => request(`/indicadores${query}`),
  analises: (query = "?pagina=1&limite=50") => request(`/analises${query}`),
  analise: (id) => request(`/analises/${id}`),
  async enviarAnalise(video, dados) {
    const query = new URLSearchParams({ nome: dados.nome, arquivo: video.name, setor: dados.setor, local: dados.local });
    if (dados.gravado_em) query.set("gravado_em", dados.gravado_em);
    if (dados.gravado_hora) query.set("gravado_hora", dados.gravado_hora);
    const tipos = { mp4: "video/mp4", mkv: "video/x-matroska", mov: "video/quicktime", avi: "video/x-msvideo", webm: "video/webm" };
    const tipo = tipos[video.name.split(".").pop().toLowerCase()] || video.type;
    return request(`/analises?${query}`, { method: "POST", headers: { "Content-Type": tipo }, body: video });
  },
  atualizarAnalise: (id, dados) => request(`/analises/${id}`, json("PATCH", dados)),
  excluirAnalise: (id) => request(`/analises/${id}`, { method: "DELETE" }),
  ocorrencias: (query = "?pagina=1&limite=50") => request(`/ocorrencias${query}`),
  ocorrencia: (id) => request(`/ocorrencias/${id}`),
  revisarOcorrencia: (id, dados) => request(`/ocorrencias/${id}`, json("PATCH", dados)),
  async evidenciaOcorrencia(id) {
    const response = await fetch(`${API}/ocorrencias/${encodeURIComponent(id)}/evidencia`, {
      headers: { Authorization: `Bearer ${sessao.token()}` },
      cache: "no-store",
    });
    if (!response.ok) throw new Error(await respostaErro(response));
    return URL.createObjectURL(await response.blob());
  },
  async baixarAnalise(item) {
    const response = await fetch(`${API}/analises/${item.id}/arquivo`, {
      headers: { Authorization: `Bearer ${sessao.token()}` },
    });
    if (!response.ok) throw new Error(await respostaErro(response));
    const url = URL.createObjectURL(await response.blob());
    const link = document.createElement("a"); link.href = url; link.download = item.arquivo; link.click();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  },
};
