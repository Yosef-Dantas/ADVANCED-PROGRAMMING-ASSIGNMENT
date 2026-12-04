/* Integração real das telas de biometria e gestão de pessoas.
   As telas antigas continuam usando o modo simulado definido em api.js. */
const VIGIA_API = (window.VIGIA_API_URL || "http://127.0.0.1:3001/api").replace(/\/$/, "");
const VIGIA_TOKEN = "vigia-token";

function tokenAtual() {
  try {
    return sessionStorage.getItem(VIGIA_TOKEN) || "";
  } catch (_) {
    return "";
  }
}

function salvarToken(token) {
  try {
    token ? sessionStorage.setItem(VIGIA_TOKEN, token) : sessionStorage.removeItem(VIGIA_TOKEN);
  } catch (_) {}
}

async function requisicao(path, options = {}) {
  const headers = new Headers(options.headers || {});
  const token = tokenAtual();
  if (token) headers.set("Authorization", `Bearer ${token}`);
  if (options.body && !(options.body instanceof FormData)) {
    headers.set("Content-Type", "application/json");
  }
  let resposta;
  try {
    resposta = await fetch(VIGIA_API + path, { ...options, headers });
  } catch (_) {
    throw new Error("Não foi possível conectar ao backend em 127.0.0.1:3001.");
  }
  if (!resposta.ok) {
    let detalhe = `Erro ${resposta.status}`;
    try {
      const corpo = await resposta.json();
      detalhe = corpo.erro || corpo.detail || detalhe;
      if (Array.isArray(detalhe)) detalhe = detalhe.map((item) => item.msg).join("; ");
    } catch (_) {}
    throw new Error(detalhe);
  }
  return resposta.status === 204 ? null : resposta.json();
}

const facialApi = {
  async entrar(foto) {
    const dados = new FormData();
    dados.append("foto", foto);
    const sessao = await requisicao("/autenticacao/facial", { method: "POST", body: dados });
    salvarToken(sessao.token);
    return sessao;
  },
  eu: () => requisicao("/autenticacao/eu"),
  async sair() {
    try {
      if (tokenAtual()) await requisicao("/autenticacao/sair", { method: "POST" });
    } finally {
      salvarToken("");
    }
  },
  trabalhadores: () => requisicao("/trabalhadores"),
  trabalhador: (id) => requisicao(`/trabalhadores/${id}`),
  cadastrar(dados) {
    return requisicao("/trabalhadores", { method: "POST", body: dados });
  },
  atualizar(id, dados) {
    return requisicao(`/trabalhadores/${id}`, {
      method: "PATCH",
      body: JSON.stringify(dados),
    });
  },
  excluir: (id) => requisicao(`/trabalhadores/${id}`, { method: "DELETE" }),
};
