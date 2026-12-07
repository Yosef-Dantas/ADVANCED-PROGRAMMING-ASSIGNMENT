import { Component, useEffect, useMemo, useRef, useState, useSyncExternalStore } from "react";
import { api, sessao } from "./api";

const CLASSES = { sem_oculos: "Óculos de proteção", sem_luva: "Luvas de proteção", sem_colete: "Colete refletivo", sem_capacete: "Capacete de segurança", sem_mascara: "Máscara" };
const PERIODOS = [["tudo", "Tudo"], ["7d", "Últimos 7 dias"], ["1m", "Último mês"], ["3m", "Últimos 3 meses"], ["1a", "Último ano"], ["custom", "Personalizado"]];
function inicioDoPeriodo(chave) {
  const d = new Date();
  if (chave === "7d") d.setDate(d.getDate() - 7); else if (chave === "1m") d.setMonth(d.getMonth() - 1);
  else if (chave === "3m") d.setMonth(d.getMonth() - 3); else if (chave === "1a") d.setFullYear(d.getFullYear() - 1); else return "";
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
}
const EPIS = ["sem_oculos", "sem_luva", "sem_colete", "sem_capacete"];
const COR_EPI = { sem_oculos: "#0ea5e9", sem_luva: "#8b5cf6", sem_colete: "#10b981", sem_capacete: "#f59e0b" };
const STATUS_ANALISE = { pendente: "Pendente", processando: "Processando", concluida: "Concluída", falhou: "Falhou" };

function useHash() {
  const [hash, setHash] = useState(location.hash.slice(1) || "visao-geral");
  useEffect(() => {
    const listener = () => setHash(location.hash.slice(1) || "visao-geral");
    addEventListener("hashchange", listener); return () => removeEventListener("hashchange", listener);
  }, []);
  return hash;
}

function ir(rota) { location.hash = rota; }

function Shield({ size = 24 }) {
  return <svg className="shield" width={size} height={size} viewBox="0 0 48 48" fill="none" aria-hidden="true">
    <path d="M24 3.5 40.5 9.5v12c0 10.5-7 18.5-16.5 23C14.5 40 7.5 32 7.5 21.5v-12z" fill="#f59e0b"/>
    <path d="M24 3.5 40.5 9.5v12c0 10.5-7 18.5-16.5 23" fill="none" stroke="#d97706" strokeOpacity=".35" strokeWidth="1.2"/>
    <path d="M14 29a10 10 0 0 1 20 0z" fill="#18181b"/>
    <rect x="22" y="14.5" width="4" height="5" rx="1.5" fill="#18181b"/>
    <path d="M11.5 29.5h25" stroke="#18181b" strokeWidth="3" strokeLinecap="round"/>
    <path d="M24 19.5V28" stroke="#f59e0b" strokeWidth="1.6" strokeLinecap="round"/>
  </svg>;
}

function Logo({ dark = true, grande = false }) {
  return <div className={`brand ${dark ? "brand-dark" : ""} ${grande ? "brand-lg" : ""}`}><Shield size={grande ? 64 : 48} /><b>Curiosus</b></div>;
}

function ThemeToggle({ flutuante = false }) {
  const [dark, setDark] = useState(() => document.documentElement.dataset.theme === "dark");
  function alternar() {
    const proximo = !dark;
    document.documentElement.dataset.theme = proximo ? "dark" : "light";
    try { localStorage.setItem("vigia-tema", proximo ? "dark" : "light"); } catch (_) {}
    setDark(proximo);
  }
  const rotulo = dark ? "Mudar para o tema claro" : "Mudar para o tema escuro";
  return <button type="button" className={`icon-button theme-toggle ${flutuante ? "flutuante" : ""}`} onClick={alternar} aria-label={rotulo} title={rotulo}>
    <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.9" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      {dark ? <><circle cx="12" cy="12" r="4"/><path d="M12 2.5v2.2M12 19.3v2.2M2.5 12h2.2M19.3 12h2.2M5.3 5.3l1.6 1.6M17.1 17.1l1.6 1.6M5.3 18.7l1.6-1.6M17.1 6.9l1.6-1.6"/></> : <path d="M20.2 14.6A8.4 8.4 0 0 1 9.4 3.8a8.4 8.4 0 1 0 10.8 10.8z"/>}
    </svg>
  </button>;
}

/* Avisos (pop-ups no canto superior direito, ao lado do botão de tema).
   Todos somem sozinhos e a barrinha mostra quanto falta: sucesso 5 s · erro comum 7 s ·
   erro que impede o uso (backend fora do ar, sessão expirada, câmera) 12 s. */
const avisos = { itens: [], ouvintes: new Set(), proximo: 1 };
const emitirAvisos = () => avisos.ouvintes.forEach(fn => fn());
const assinarAvisos = fn => { avisos.ouvintes.add(fn); return () => avisos.ouvintes.delete(fn); };
function mensagemFormal(mensagem) {
  let texto = String(mensagem || "Não foi possível concluir a operação.").replace(/^Value error,\s*/i, "").replace(/\s+/g, " ").trim();
  const equivalencias = [
    [/^Não foi possível conectar ao backend\.?$/i, "O serviço da aplicação está indisponível. Verifique se o backend está em execução."],
    [/^Backend indisponível ou com erro interno.*$/i, "O serviço da aplicação apresentou uma falha interna."],
    [/^Ocorreu um erro inesperado nesta tela.*$/i, "A interface apresentou uma falha inesperada. Recarregue a página."],
    [/^Câmera bloqueada.*$/i, "O acesso à câmera não foi autorizado. Conceda a permissão ou utilize e-mail e senha."],
    [/^Este navegador não permite acessar a câmera.*$/i, "A câmera não está disponível neste navegador. Utilize e-mail e senha."],
    [/^Formato não suportado.*$/i, "Formato de vídeo inválido. Formatos aceitos: MP4, MKV, MOV, AVI e WebM."],
    [/^Rosto não reconhecido ou resultado ambíguo\.?$/i, "A identidade facial não foi confirmada. Ajuste a posição e a iluminação."],
  ];
  for (const [padrao, substituicao] of equivalencias) if (padrao.test(texto)) { texto = substituicao; break; }
  if (texto.length > 240) texto = `${texto.slice(0, 237).trimEnd()}…`;
  if (!/[.!?…]$/.test(texto)) texto += ".";
  return texto.charAt(0).toUpperCase() + texto.slice(1);
}
function tituloFormal(mensagem, tipo) {
  if (tipo === "sucesso") return "Operação concluída";
  if (/sess[aã]o|autentique-se novamente/i.test(mensagem)) return "Sessão encerrada";
  if (/acesso.*revog|acesso.*inativ|perfil de administrador/i.test(mensagem)) return "Acesso não autorizado";
  if (/c[âa]mera|facial|rosto|biometr/i.test(mensagem)) return "Validação facial";
  if (/an[aá]lise|processamento|modelo|checkpoint|gpu/i.test(mensagem)) return "Análise não concluída";
  if (/backend|servi[cç]o|indispon|falha interna|conectar/i.test(mensagem)) return "Serviço indisponível";
  if (/obrigat|selecione|formato|inv[aá]lid|vazi|limite|foto|v[ií]deo/i.test(mensagem)) return "Verifique os dados";
  return "Operação não concluída";
}
const toast = {
  mostrar(mensagem, tipo = "erro") {
    const msg = mensagemFormal(mensagem); const titulo = tituloFormal(msg, tipo);
    const bloqueante = tipo === "erro" && /backend|servidor|conectar|conex|indispon|expirad|c[âa]mera/i.test(msg);
    const duracao = tipo === "sucesso" ? 5000 : bloqueante ? 12000 : 7000;
    const existente = avisos.itens.find(a => a.msg === msg && a.tipo === tipo);
    avisos.itens = existente ? avisos.itens.map(a => a === existente ? { ...a, rev: a.rev + 1, duracao } : a)
      : [...avisos.itens, { id: avisos.proximo++, titulo, msg, tipo, duracao, rev: 0 }];
    emitirAvisos();
  },
  fechar(id) { avisos.itens = avisos.itens.filter(a => a.id !== id); emitirAvisos(); },
};

function Toasts() {
  const itens = useSyncExternalStore(assinarAvisos, () => avisos.itens);
  if (!itens.length) return null;
  return <div className="toasts" aria-live="polite">{itens.map(a => <div key={a.id} className={`toast ${a.tipo}`} role={a.tipo === "erro" ? "alert" : "status"}>
    <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">{a.tipo === "sucesso" ? <><circle cx="12" cy="12" r="9"/><path d="m8 12.5 2.7 2.7L16 9.5"/></> : <><circle cx="12" cy="12" r="9"/><path d="M12 7.5v5.5M12 16.5h.01"/></>}</svg>
    <div className="toast-conteudo"><b>{a.titulo}</b><span>{a.msg}</span></div><button type="button" onClick={() => toast.fechar(a.id)} aria-label="Fechar aviso">×</button>
    <i key={a.rev} className="toast-barra" style={{ animationDuration: `${a.duracao}ms` }} onAnimationEnd={() => toast.fechar(a.id)}/>
  </div>)}</div>;
}

/* Mantém a API antiga (<Alerta>{erro}</Alerta>), mas exibe o texto como pop-up. */
function Alerta({ children, success = false }) {
  useEffect(() => { if (children) toast.mostrar(children, success ? "sucesso" : "erro"); }, [children, success]);
  return null;
}

function Paginacao({ pagina, paginas, onMudar }) {
  if (paginas <= 1) return null;
  return <div className="pager"><button type="button" disabled={pagina <= 1} onClick={() => onMudar(pagina - 1)} aria-label="Página anterior">‹</button><span>{pagina} / {paginas}</span><button type="button" disabled={pagina >= paginas} onClick={() => onMudar(pagina + 1)} aria-label="Próxima página">›</button></div>;
}
const FORMATOS_VIDEO = ["mp4", "mkv", "mov", "avi", "webm"];
const extensaoDe = nome => (nome.split(".").pop() || "").toLowerCase();
const formatarTamanho = bytes => bytes >= 1048576 ? `${(bytes / 1048576).toFixed(1).replace(".", ",")} MiB` : `${Math.max(1, Math.round(bytes / 1024))} KiB`;
const formatarData = d => d ? d.split("-").reverse().join("/") : "";
const contagem = n => n === 1 ? "1 ocorrência" : `${n} ocorrências`;

function Falha({ erro }) { return <><Alerta>{erro}</Alerta><p className="empty">Não foi possível carregar os dados desta página.</p></>; }


function Carregando() { return <div className="loading">Carregando…</div>; }

function Setup({ onAuth }) {
  const [erro, setErro] = useState(""); const [busy, setBusy] = useState(false);
  async function submit(event) {
    event.preventDefault(); setBusy(true); setErro("");
    const form = new FormData(event.currentTarget);
    try {
      const result = await api.configurar(Object.fromEntries(form));
      sessao.salvar(result.token); onAuth(result.trabalhador);
    } catch (e) { setErro(e.message); setBusy(false); }
  }
  return <div className="setup-page"><ThemeToggle flutuante/><div className="setup-card card"><Logo dark={false}/><h1>Configuração inicial</h1><p>Crie o primeiro administrador. Depois você poderá cadastrar as referências faciais dentro do sistema.</p><form className="form-stack" onSubmit={submit}><label>Nome completo<input name="nome" required minLength="2"/></label><label>E-mail<input name="email" type="email" required/></label><label>Senha<input name="senha" type="password" minLength="8" required/><small>Mínimo de 8 caracteres.</small></label><Alerta>{erro}</Alerta><button className="button primary" disabled={busy}>{busy ? "Configurando…" : "Criar administrador"}</button></form></div></div>;
}

function Login({ onAuth, aviso = "" }) {
  const videoRef = useRef(null); const streamRef = useRef(null); const scanLock = useRef(false);
  const [modo, setModo] = useState("facial"); const [camera, setCamera] = useState("iniciando");
  const [erro, setErro] = useState(aviso); const [busy, setBusy] = useState(false);
  const [scanStatus, setScanStatus] = useState("Aguardando a câmera…");

  async function iniciarCamera() {
    setErro(""); setCamera("iniciando"); setScanStatus("Aguardando a câmera…");
    if (!navigator.mediaDevices?.getUserMedia) { setCamera("indisponivel"); setErro("A câmera não está disponível neste navegador. Utilize e-mail e senha."); return; }
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ video: { facingMode: "user", width: { ideal: 720 }, height: { ideal: 720 } }, audio: false });
      streamRef.current = stream; if (videoRef.current) { videoRef.current.srcObject = stream; await videoRef.current.play(); }
      setCamera("pronta"); setScanStatus("Leitura automática ativa");
    } catch (_) { setCamera("bloqueada"); setScanStatus("Autorize a câmera para continuar"); setErro("O acesso à câmera não foi autorizado. Conceda a permissão ou utilize e-mail e senha."); }
  }
  function pararCamera() { streamRef.current?.getTracks().forEach((track) => track.stop()); streamRef.current = null; }
  useEffect(() => {
    if (modo === "facial") iniciarCamera(); else pararCamera();
    return pararCamera;
  }, [modo]);

  async function capturar() {
    const video = videoRef.current;
    if (!video?.videoWidth) throw new Error("A câmera ainda está sendo inicializada.");
    const side = Math.min(video.videoWidth, video.videoHeight); const canvas = document.createElement("canvas");
    canvas.width = 640; canvas.height = 640;
    canvas.getContext("2d").drawImage(video, (video.videoWidth-side)/2, (video.videoHeight-side)/2, side, side, 0, 0, 640, 640);
    return new Promise((resolve) => canvas.toBlob((blob) => resolve(new File([blob], "login-facial.jpg", { type: "image/jpeg" })), "image/jpeg", .9));
  }

  useEffect(() => {
    if (modo !== "facial" || camera !== "pronta") return undefined;
    let cancelado = false;
    async function reconhecerAutomaticamente() {
      if (scanLock.current || cancelado) return;
      const inicioVisual = performance.now();
      scanLock.current = true; setBusy(true); setScanStatus("Escaneando o rosto…");
      try {
        const result = await api.loginFacial(await capturar());
        if (cancelado) return;
        const tempoRestante = Math.max(0, 2200 - (performance.now() - inicioVisual));
        if (tempoRestante) await new Promise(resolve => setTimeout(resolve, tempoRestante));
        if (cancelado) return;
        setScanStatus(`Identidade confirmada: ${result.trabalhador.nome}`);
        // Mantém a confirmação visível antes de abrir o painel.
        await new Promise(resolve => setTimeout(resolve, 1800));
        if (cancelado) return;
        sessao.salvar(result.token); pararCamera(); onAuth(result.trabalhador);
      } catch (e) {
        if (!cancelado) {
          const naoReconhecido = e.message.includes("reconhecido") || e.message.includes("ambíguo");
          setScanStatus(naoReconhecido ? "Aproxime o rosto e olhe para a câmera" : "Leitura automática ativa");
          if (!naoReconhecido) setErro(e.message);
          setBusy(false);
        }
      } finally { scanLock.current = false; }
    }
    const primeiro = setTimeout(reconhecerAutomaticamente, 800);
    const intervalo = setInterval(reconhecerAutomaticamente, 2600);
    return () => { cancelado = true; clearTimeout(primeiro); clearInterval(intervalo); };
  }, [camera, modo]);
  async function entrarSenha(event) {
    event.preventDefault(); setBusy(true); setErro("");
    try { const result = await api.loginSenha(Object.fromEntries(new FormData(event.currentTarget))); sessao.salvar(result.token); onAuth(result.trabalhador); }
    catch (e) { setErro(e.message); setBusy(false); }
  }
  const trocarModo = proximo => { setModo(proximo); setErro(""); setBusy(false); };
  return <div className="login-page login-page-v2">
    <aside className="login-intro login-intro-v2">
      <div className="login-brand-row"><Logo grande/><span className="login-version">SEGURANÇA OPERACIONAL</span></div>
      <div className="login-hero-copy">
        <span className="login-eyebrow"><i/>Monitoramento inteligente de EPI</span>
        <h1>Identificação segura.<br/><em>Prevenção contínua.</em></h1>
        <p>Uma plataforma para reconhecer pessoas, analisar gravações e transformar sinais de risco em evidências claras.</p>
        <div className="login-benefits">
          <div><span>01</span><p><b>Detecção multirrótulo</b><small>Identifica diferentes ausências de EPI no mesmo vídeo.</small></p></div>
          <div><span>02</span><p><b>Reconhecimento local</b><small>Biometria processada com proteção dos dados cadastrados.</small></p></div>
          <div><span>03</span><p><b>Registro auditável</b><small>Ocorrências organizadas com evidências para revisão.</small></p></div>
        </div>
      </div>
      <div className="login-intro-footer"><span><i/>Ambiente de demonstração</span><small>Curiosus · Segurança do Trabalho</small></div>
    </aside>
    <main className="login-main login-main-v2">
      <ThemeToggle flutuante/>
      <section className="login-card login-card-v2">
        <header className="login-card-head">
          <span className="login-card-kicker">ACESSO AO SISTEMA</span>
          <h2>Bem-vindo ao Curiosus</h2>
          <p>Escolha como deseja confirmar sua identidade.</p>
        </header>
        <div className="login-mode-tabs" role="tablist" aria-label="Forma de acesso">
          <button type="button" role="tab" aria-selected={modo === "facial"} className={modo === "facial" ? "active" : ""} onClick={() => trocarModo("facial")}>
            <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round"><path d="M8 3H5a2 2 0 0 0-2 2v3M16 3h3a2 2 0 0 1 2 2v3M8 21H5a2 2 0 0 1-2-2v-3M16 21h3a2 2 0 0 0 2-2v-3"/><circle cx="9" cy="10" r="1" fill="currentColor" stroke="none"/><circle cx="15" cy="10" r="1" fill="currentColor" stroke="none"/><path d="M8.5 15c2.3 1.5 4.7 1.5 7 0"/></svg>
            Reconhecimento facial
          </button>
          <button type="button" role="tab" aria-selected={modo === "senha"} className={modo === "senha" ? "active" : ""} onClick={() => trocarModo("senha")}>
            <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round"><rect x="3" y="5" width="18" height="14" rx="3"/><path d="m4 7 8 6 8-6"/></svg>
            E-mail e senha
          </button>
        </div>
        {modo === "facial" ? <div className="login-face-panel" role="tabpanel">
          <div className={`login-camera face-scan ${busy ? "scanning" : ""}`}>
            <video ref={videoRef} muted playsInline/>
            <div className="login-camera-shade"/>
            <span className="face-scan-frame"/><span className="face-scan-line"/>
            <div className="face-copy"><b>Posicione o rosto no centro</b><small>Mantenha-se próximo e olhe para a câmera</small></div>
          </div>
          <div className={`camera-status camera-status-v2 ${camera} ${busy ? "reading" : ""}`}><i/><span>{scanStatus}</span></div>
          <Alerta>{erro}</Alerta>
          <p className="login-privacy"><svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2"><rect x="5" y="10" width="14" height="11" rx="2"/><path d="M8 10V7a4 4 0 0 1 8 0v3"/></svg>A imagem capturada para o acesso não é armazenada.</p>
        </div> : <form className="form-stack login-password login-password-v2" onSubmit={entrarSenha} role="tabpanel">
          <div className="login-password-intro"><b>Acesso por credenciais</b><p>Informe o e-mail e a senha vinculados ao seu perfil.</p></div>
          <label>E-mail institucional<input name="email" type="email" placeholder="nome@empresa.com" autoComplete="email" required autoFocus/></label>
          <label>Senha<input name="senha" type="password" minLength="8" placeholder="Digite sua senha" autoComplete="current-password" required/></label>
          <Alerta>{erro}</Alerta>
          <button className="button primary login-submit btn-analisar" disabled={busy}><span>{busy ? "Verificando acesso…" : "Entrar no sistema"}</span></button>
          <p className="login-help">O acesso permanece válido até ser revogado por um administrador.</p>
        </form>}
      </section>
      <small className="login-main-footer">Curiosus © 2026 · Demonstração acadêmica</small>
    </main>
  </div>;
}

function Shell({ usuario, onLogout }) {
  const rotaCompleta = useHash(); const rota = rotaCompleta.split("?")[0];
  const pessoaId = rota.startsWith("pessoa/") ? rota.slice(7) : null;
  const nav = [["visao-geral","Visão geral"],["monitoramento","Monitoramento"],["ocorrencias","Ocorrências"]];
  return <div className="app-shell"><aside className="sidebar"><Logo/><span className="nav-title">Operação</span><nav>{nav.map(([id,label]) => <button key={id} data-nav={id} className={rota === id ? "active" : ""} onClick={() => ir(id)}><i/>{label}</button>)}</nav>{usuario.papel === "administrador" && <><span className="nav-title">Administração</span><nav><button data-nav="pessoas" className={rota === "pessoas" || pessoaId || rota === "pessoa/nova" ? "active" : ""} onClick={() => ir("pessoas")}><i/>Unidade de Gerência</button></nav></>}<div className="sidebar-user"><b>{usuario.nome}</b><span>{usuario.papel}</span><button type="button" className="logout" onClick={onLogout} aria-label="Sair" title="Sair"><svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.9" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d="M2 2h13v5.5M15 11.7v6.1h-5"/><path d="M2 2v18.5l8-2.7V6z"/><path d="M11.7 9.4h10.8M18.5 6l4 3.4-4 3.4"/></svg></button></div></aside><div className="app-area"><header className="topbar"><span>{rota === "visao-geral" ? "INSPEÇÃO DE EPI" : rota === "monitoramento" ? "ENVIO DE VÍDEOS PARA ANÁLISES" : rota === "ocorrencias" ? "CONSULTA E REVISÃO DE EVIDÊNCIAS" : ""}</span><div><ThemeToggle/></div></header><main className={`content ${rota === "ocorrencias" ? "content-occurrences" : ""}`}>{rota === "monitoramento" ? <Monitoramento/> : rota === "ocorrencias" ? <Ocorrencias/> : rota === "pessoas" ? <Pessoas/> : pessoaId ? <PessoaForm id={pessoaId === "nova" ? null : pessoaId}/> : <Dashboard/>}</main></div></div>;
}

function Dashboard() {
  const [dados, setDados] = useState(null); const [erro, setErro] = useState("");
  useEffect(() => { api.indicadores().then(setDados).catch(e => setErro(e.message)); }, []);
  if (erro) return <Falha erro={erro}/>; if (!dados) return <Carregando/>;
  const tipos = EPIS.map(chave => ({ chave, total: (dados.por_classe.find(x => x.chave === chave) || {}).total || 0 })); const max = Math.max(1, ...tipos.map(x => x.total));
  return <><div className="page-head page-head-centro"><h1>Ocorrências de EPI e acompanhamento das tratativas</h1><button className="button primary btn-analisar" onClick={() => ir("monitoramento")}><span>Analisar vídeo</span></button></div>
    <div className="dash-layout"><section className="card grafico"><h2>Ocorrências por tipo de EPI</h2><div className="chart">{tipos.map(item => <div className="chart-col" key={item.chave}><div className="chart-bar-slot"><b>{item.total}</b>{item.total > 0 && <button type="button" className="chart-bar-button" style={{height: `${Math.max(12, item.total/max*170)}px`}} aria-label={`Consultar ${item.total} ${item.total === 1 ? "ocorrência" : "ocorrências"} de ${CLASSES[item.chave] || item.chave}`} title={`Consultar ocorrências de ${CLASSES[item.chave] || item.chave}`} onClick={() => ir(`ocorrencias?classe=${item.chave}`)}/>}</div><small>{CLASSES[item.chave] || item.chave}</small></div>)}</div></section>
    <AnalisesRecentes/></div></>;
}

function Stat({ value, label, note, acao }) {
  return <div className={`card stat ${acao ? "stat-acao" : ""}`}><div className="stat-info"><strong>{value}</strong><b>{label}</b>{note && <small>{note}</small>}</div>{acao && <button type="button" className={`btn-suave ${acao.cor}`} aria-label={acao.rotulo} onClick={() => acao.destino && ir(acao.destino)}>Ver</button>}</div>;
}

/* Até 8 análises por vez; as bolinhas e a contagem vêm do backend (ocorrências sem falsos positivos). */
function AnalisesRecentes() {
  const [pagina, setPagina] = useState(1); const [dados, setDados] = useState(null); const [erro, setErro] = useState("");
  useEffect(() => {
    let ativo = true;
    api.analises(`?pagina=${pagina}&limite=8`).then(r => { if (ativo) setDados(r); }).catch(e => { if (ativo) setErro(e.message); });
    return () => { ativo = false; };
  }, [pagina]);
  const paginas = dados ? Math.max(1, Math.ceil(dados.total / 8)) : 1;
  return <section className="card recent-card"><h2>Ocorrências recentes</h2><Alerta>{erro}</Alerta>{!dados ? <Carregando/> : <><div className={`activity recent-activity ${dados.itens.length > 5 ? "com-scroll" : ""}`}>{dados.itens.map(item => {
    const epis = EPIS.filter(k => item.epis_ausentes.includes(k));
    return <button key={item.id} onClick={() => ir(`ocorrencias?analise=${item.id}`)}>
      <span className="epi-dots">{epis.length ? epis.map(k => <i key={k} className="dot-epi" style={{ "--c": COR_EPI[k] }} title={`EPI ausente: ${CLASSES[k]}`}/>) : <i className="dot-epi vazio" title="Nenhuma ocorrência"/>}</span>
      <span><b>{item.nome}</b><small>{item.arquivo} · {item.setor} · {STATUS_ANALISE[item.status]}{item.status === "concluida" ? ` · ${contagem(item.total_ocorrencias)}` : ""}</small></span></button>;
  })}{!dados.itens.length && <p className="empty">Nenhuma ocorrência analisada</p>}</div><Paginacao pagina={pagina} paginas={paginas} onMudar={setPagina}/></>}</section>;
}

function ZonaVideo() {
  const entrada = useRef(null); const [arquivo, setArquivo] = useState(null); const [arrastando, setArrastando] = useState(false); const [miniatura, setMiniatura] = useState("");
  function gerarMiniatura(videoArquivo) {
    setMiniatura("");
    const url = URL.createObjectURL(videoArquivo); const video = document.createElement("video");
    video.preload = "metadata"; video.muted = true; video.playsInline = true;
    const finalizar = () => URL.revokeObjectURL(url);
    video.onerror = finalizar;
    video.onloadedmetadata = () => { video.currentTime = Math.min(0.5, Math.max(0, (video.duration || 1) / 2)); };
    video.onseeked = () => {
      const canvas = document.createElement("canvas"); const largura = 960;
      canvas.width = largura; canvas.height = Math.max(1, Math.round(largura * video.videoHeight / video.videoWidth));
      canvas.getContext("2d").drawImage(video, 0, 0, canvas.width, canvas.height);
      setMiniatura(canvas.toDataURL("image/jpeg", 0.78)); finalizar();
    };
    video.src = url;
  }
  function aceitar(arquivos) {
    const novo = arquivos && arquivos[0]; if (!novo) return;
    if (!FORMATOS_VIDEO.includes(extensaoDe(novo.name))) { toast.mostrar("Formato de vídeo inválido. Formatos aceitos: MP4, MKV, MOV, AVI e WebM."); if (entrada.current) entrada.current.value = ""; setArquivo(null); return; }
    if (arquivos !== entrada.current.files) { const lista = new DataTransfer(); lista.items.add(novo); entrada.current.files = lista.files; }
    setArquivo(novo); gerarMiniatura(novo);
  }
  function limpar(event) { event.stopPropagation(); entrada.current.value = ""; setArquivo(null); setMiniatura(""); }
  const abrir = () => entrada.current.click();
  return <div className={`zona-video ${arrastando ? "arrastando" : ""} ${arquivo ? "com-arquivo" : ""} ${miniatura ? "com-miniatura" : ""}`} style={miniatura ? { backgroundImage: `linear-gradient(rgba(9,9,11,.66),rgba(9,9,11,.82)),url(${miniatura})` } : undefined} role="button" tabIndex={0} aria-label="Selecionar vídeo" onClick={abrir}
    onKeyDown={e => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); abrir(); } }}
    onDragOver={e => { e.preventDefault(); setArrastando(true); }} onDragEnter={e => { e.preventDefault(); setArrastando(true); }}
    onDragLeave={e => { if (!e.currentTarget.contains(e.relatedTarget)) setArrastando(false); }}
    onDrop={e => { e.preventDefault(); setArrastando(false); aceitar(e.dataTransfer.files); }}>
    <input ref={entrada} className="entrada-oculta" name="video" type="file" accept=".mp4,.mkv,.mov,.avi,.webm" tabIndex={-1} onChange={e => aceitar(e.target.files)} onClick={e => e.stopPropagation()}/>
    <span className="zona-icone"><svg width="30" height="30" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">{arquivo ? <><rect x="3" y="5" width="18" height="14" rx="3"/><path d="m10 9.5 5 2.5-5 2.5z"/></> : <><path d="M12 16V4M7 9l5-5 5 5"/><path d="M4 15v3a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-3"/></>}</svg></span>
    {arquivo ? <><b className="zona-titulo">{arquivo.name}</b><span className="zona-sub">{formatarTamanho(arquivo.size)} · pronto para análise</span><span className="zona-acoes"><span className="zona-botao">Trocar vídeo</span><button type="button" className="zona-remover" onClick={limpar}>Remover</button></span></>
      : <><b className="zona-titulo">{arrastando ? "Solte o vídeo aqui" : "Arraste o vídeo para cá"}</b><span className="zona-sub">ou clique para escolher um arquivo no seu dispositivo</span><span className="zona-formatos">{["MP4", "MKV", "MOV", "AVI", "WebM"].map(f => <i key={f}>{f}</i>)}</span></>}
  </div>;
}

function Videos() {
  const [lista, setLista] = useState(null); const [erro, setErro] = useState(""); const [busy, setBusy] = useState(false); const [editando, setEditando] = useState(null); const [excluindo, setExcluindo] = useState(null); const [detalhando, setDetalhando] = useState(null);
  const [pagina, setPagina] = useState(1); const [zonaChave, setZonaChave] = useState(0);
  const carregar = (p = pagina) => api.analises(`?pagina=${p}&limite=15`).then(setLista).catch(e => setErro(e.message));
  useEffect(() => { carregar(pagina); }, [pagina]);
  useEffect(() => {
    if (!lista?.itens.some(item => item.status === "pendente" || item.status === "processando")) return undefined;
    const atualizacao = setTimeout(() => carregar(pagina), 2500);
    return () => clearTimeout(atualizacao);
  }, [lista, pagina]);
  async function enviar(event) {
    event.preventDefault(); const form = event.currentTarget; const video = form.video.files[0];
    const obrigatorios = [["nome", "Nome da ocorrência"], ["setor", "Setor"], ["local", "Local"]];
    const faltantes = obrigatorios.filter(([nome]) => !form.elements[nome].checkValidity()).map(([, rotulo]) => rotulo);
    obrigatorios.forEach(([nome]) => form.elements[nome].classList.toggle("input-invalid", !form.elements[nome].checkValidity()));
    if (!video) faltantes.unshift("Vídeo");
    if (faltantes.length) { setErro(""); toast.mostrar(`Campos obrigatórios não preenchidos: ${faltantes.join(", ")}.`); form.querySelector(".input-invalid")?.focus(); return; }
    setBusy(true); setErro("");
    try { await api.enviarAnalise(video, Object.fromEntries(new FormData(form))); form.reset(); setZonaChave(k => k + 1); setPagina(1); await carregar(1); toast.mostrar("Vídeo enviado para processamento.", "sucesso"); }
    catch (e) { setErro(e.message); } finally { setBusy(false); }
  }
  async function salvarEdicao(event) {
    event.preventDefault(); const dados = Object.fromEntries(new FormData(event.currentTarget)); dados.gravado_em = dados.gravado_em || null; dados.gravado_hora = dados.gravado_hora || null;
    try { await api.atualizarAnalise(editando.id, dados); setEditando(null); await carregar(); toast.mostrar("Dados da análise atualizados.", "sucesso"); } catch (e) { setErro(e.message); }
  }
  async function confirmarExclusao() { const item = excluindo; if (!item) return; setBusy(true); try { await api.excluirAnalise(item.id); setExcluindo(null); if (lista.itens.length === 1 && pagina > 1) setPagina(pagina - 1); else await carregar(); toast.mostrar("Análise e registros relacionados excluídos.", "sucesso"); } catch (e) { setErro(e.message); setExcluindo(null); } finally { setBusy(false); } }
  const paginas = lista ? Math.max(1, Math.ceil(lista.total / 15)) : 1;
  const quando = item => [item.gravado_em ? formatarData(item.gravado_em) : formatarData(item.criado_em.slice(0, 10)), item.gravado_hora].filter(Boolean).join(" ");
  return <><div className="page-head"><h1>Envie uma gravação para inspecionar o uso de EPI</h1></div><Alerta>{erro}</Alerta>
  <form className="card form-stack monitor-form" style={{marginBottom:24}} onSubmit={enviar} noValidate onInput={event => event.target.classList?.remove("input-invalid")}><h2>Nova análise de vídeo</h2><ZonaVideo key={zonaChave}/>
    <label>Nome da ocorrência<input name="nome" minLength="2" maxLength="150" required placeholder="Ex.: Inspeção do laboratório — turno da manhã"/></label>
    <div className="form-grid quatro"><label>Setor<input name="setor" required placeholder="Ex.: Laboratório"/></label><label>Local<input name="local" required placeholder="Ex.: Bancada 01"/></label><label>Data da gravação<input name="gravado_em" type="date"/></label><label>Horário da gravação<input name="gravado_hora" type="time" min="00:00" max="23:59" step="60"/></label></div>
    <button className="button primary" disabled={busy}>{busy ? "Enviando…" : "Gerar relatório"}</button></form>
  <section className="card list-card"><h2>Histórico de vídeos</h2>{!lista ? <Carregando/> : <><div className="analysis-list">{lista.itens.map(item => <div className="analysis-row" key={item.id}><button type="button" className="analysis-click-zone" onClick={() => ir(`ocorrencias?analise=${item.id}`)} aria-label={`Ver ocorrências de ${item.nome}`}><span className="analysis-info"><b>{item.nome}</b><small>{item.arquivo} · {item.setor} · {item.local} · {quando(item)}{item.status === "concluida" ? ` · ${contagem(item.total_ocorrencias)}` : ""}</small></span></button><div className="analysis-actions"><button type="button" className={`history-status ${item.status}`} onClick={() => setDetalhando(item)}>{STATUS_ANALISE[item.status]}</button><button className="text-action history-action action-download" onClick={() => api.baixarAnalise(item).catch(erroDownload => setErro(erroDownload.message))}>Baixar</button><button className="text-action history-action action-edit" onClick={() => setEditando(item)}>Editar</button><button className="text-action history-action action-delete" onClick={() => setExcluindo(item)}>Excluir</button></div></div>)}{!lista.itens.length && <p className="empty">Nenhum vídeo enviado.</p>}</div><Paginacao pagina={pagina} paginas={paginas} onMudar={setPagina}/></>}</section>
  {editando && <Modal title="Editar análise" onClose={() => setEditando(null)}><form className="form-stack" onSubmit={salvarEdicao}><label>Nome da ocorrência<input name="nome" minLength="2" maxLength="150" defaultValue={editando.nome} required/></label><label>Nome do arquivo<input name="arquivo" defaultValue={editando.arquivo} required/></label><label>Setor<input name="setor" defaultValue={editando.setor} required/></label><label>Local<input name="local" defaultValue={editando.local} required/></label><div className="form-grid"><label>Data da gravação<input name="gravado_em" type="date" defaultValue={editando.gravado_em || ""}/></label><label>Horário da gravação<input name="gravado_hora" type="time" min="00:00" max="23:59" step="60" defaultValue={editando.gravado_hora || ""}/></label></div><button className="button primary">Salvar alterações</button></form></Modal>}
  {detalhando && <Modal title="Detalhes da análise" onClose={() => setDetalhando(null)}><div className="analysis-details"><div className="analysis-details-head"><div><b>{detalhando.nome}</b><small>{detalhando.arquivo}</small></div>{detalhando.status !== "falhou" && <span className={`history-status static ${detalhando.status}`}>{STATUS_ANALISE[detalhando.status]}</span>}</div><dl><div><dt>Setor</dt><dd>{detalhando.setor}</dd></div><div><dt>Local</dt><dd>{detalhando.local}</dd></div><div><dt>Gravação</dt><dd>{quando(detalhando)}</dd></div><div><dt>Resultado</dt><dd>{detalhando.status === "concluida" ? contagem(detalhando.total_ocorrencias) : detalhando.status === "falhou" ? (detalhando.erro || "A análise não foi concluída por uma falha não identificada.") : "Aguardando conclusão do processamento."}</dd></div></dl>{detalhando.status === "concluida" && detalhando.total_ocorrencias > 0 ? <button type="button" className="button primary wide" onClick={() => { const id = detalhando.id; setDetalhando(null); ir(`ocorrencias?analise=${id}`); }}>Ver ocorrências detectadas</button> : <p className="analysis-details-note">{detalhando.status === "concluida" ? "Nenhuma ausência de EPI foi detectada neste vídeo." : detalhando.status === "falhou" ? "O motivo está descrito no resultado acima. Aplique a correção indicada e envie o vídeo novamente." : "As ocorrências serão disponibilizadas após a conclusão da análise."}</p>}</div></Modal>}
  {excluindo && <Modal title="Excluir análise" onClose={() => !busy && setExcluindo(null)}><div className="delete-confirm"><p>Tem certeza de que deseja excluir <b>{excluindo.nome}</b>?</p><small>O vídeo, o relatório e todas as ocorrências relacionadas serão removidos. Esta ação não poderá ser desfeita.</small><div className="modal-actions"><button type="button" className="button" disabled={busy} onClick={() => setExcluindo(null)}>Cancelar</button><button type="button" className="button confirm-delete" disabled={busy} onClick={confirmarExclusao}>{busy ? "Excluindo…" : "Excluir definitivamente"}</button></div></div></Modal>}</>;
}

/* O monitoramento concentra somente o envio. A gestão dos vídeos fica junto
   das ocorrências, onde o usuário tem o contexto e as evidências da análise. */
function Monitoramento() {
  const [erro, setErro] = useState(""); const [busy, setBusy] = useState(false);
  const [zonaChave, setZonaChave] = useState(0);
  async function enviar(event) {
    event.preventDefault(); const form = event.currentTarget; const video = form.video.files[0];
    const obrigatorios = [["nome", "Nome da ocorrência"], ["setor", "Setor"], ["local", "Local"]];
    const faltantes = obrigatorios.filter(([nome]) => !form.elements[nome].checkValidity()).map(([, rotulo]) => rotulo);
    obrigatorios.forEach(([nome]) => form.elements[nome].classList.toggle("input-invalid", !form.elements[nome].checkValidity()));
    if (!video) faltantes.unshift("Vídeo");
    if (faltantes.length) { setErro(""); toast.mostrar(`Campos obrigatórios não preenchidos: ${faltantes.join(", ")}.`); form.querySelector(".input-invalid")?.focus(); return; }
    setBusy(true); setErro("");
    try {
      await api.enviarAnalise(video, Object.fromEntries(new FormData(form)));
      form.reset(); setZonaChave(chave => chave + 1);
      toast.mostrar("Vídeo enviado para processamento. Acompanhe o resultado em Ocorrências.", "sucesso");
      ir("ocorrencias");
    } catch (e) { setErro(e.message); } finally { setBusy(false); }
  }
  return <><div className="page-head"><h1>Envie uma gravação para inspecionar o uso de EPI</h1></div><Alerta>{erro}</Alerta>
    <form className="card form-stack monitor-form" onSubmit={enviar} noValidate onInput={event => event.target.classList?.remove("input-invalid")}><h2>Nova análise de vídeo</h2><ZonaVideo key={zonaChave}/>
      <label>Nome da ocorrência<input name="nome" minLength="2" maxLength="150" required placeholder="Ex.: Inspeção do laboratório — turno da manhã"/></label>
      <div className="form-grid quatro"><label>Setor<input name="setor" required placeholder="Ex.: Laboratório"/></label><label>Local<input name="local" required placeholder="Ex.: Bancada 01"/></label><label>Data da gravação<input name="gravado_em" type="date"/></label><label>Horário da gravação<input name="gravado_hora" type="time" min="00:00" max="23:59" step="60"/></label></div>
      <button className="button primary" disabled={busy}>{busy ? "Enviando…" : "Gerar relatório"}</button>
    </form></>;
}

function Campo({ id, rotulo, resumo, aberto, onAbrir, children }) {
  const ativo = aberto === id;
  return <div className={`campo ${ativo ? "aberto" : ""}`} data-campo>
    <small>{rotulo}</small>
    <button type="button" className="campo-trigger" aria-haspopup="listbox" aria-expanded={ativo} onClick={() => onAbrir(ativo ? null : id)}>
      <span>{resumo}</span>
      <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d="m6 9 6 6 6-6"/></svg>
    </button>
    {ativo && <div className="campo-menu" role="listbox">{children}</div>}
  </div>;
}

function Opcoes({ opcoes, valor, onEscolher }) {
  return opcoes.map(([chave, rotulo, cor]) => <button type="button" role="option" aria-selected={valor === chave} key={chave} className={`opt ${valor === chave ? "sel" : ""}`} onClick={() => onEscolher(chave)}>
    {cor && <i className="pto" style={{ "--c": cor }}/>}{rotulo}
  </button>);
}

function Ocorrencias() {
  const params = new URLSearchParams(location.hash.split("?")[1] || "");
  const classeInicial = params.get("classe") || ""; const classeValida = EPIS.includes(classeInicial) ? classeInicial : "";
  const notificacaoInicial = params.get("notificacao") || ""; const notificacaoValida = ["notificado", "em_aberto"].includes(notificacaoInicial) ? notificacaoInicial : "";
  const periodoInicial = params.get("periodo") || ""; const periodoValido = PERIODOS.some(([k]) => k === periodoInicial) && !["tudo", "custom"].includes(periodoInicial) ? periodoInicial : "";
  const [filtros, setFiltros] = useState({ nome: params.get("nome") || "", classe: classeValida, notificacao: notificacaoValida, analise_id: params.get("analise") || "", inicio: inicioDoPeriodo(periodoValido), fim: "", hora_inicio: "", hora_fim: "" });
  const [pagina, setPagina] = useState(1); const [painel, setPainel] = useState(Boolean(classeValida || notificacaoValida || periodoValido)); const [periodo, setPeriodo] = useState(periodoValido || "tudo"); const [aberto, setAberto] = useState(null); const [lista, setLista] = useState(null); const [falhas, setFalhas] = useState([]); const [erro, setErro] = useState(""); const [evidencia, setEvidencia] = useState(null); const [carregandoEvidencia, setCarregandoEvidencia] = useState(""); const [editando, setEditando] = useState(null); const [excluindo, setExcluindo] = useState(null); const [busy, setBusy] = useState(false);
  const carregar = () => { const q = new URLSearchParams({ pagina: "1", limite: "100" }); Object.entries(filtros).forEach(([k, v]) => v && q.set(k, v)); api.ocorrencias(`?${q}`).then(setLista).catch(e => setErro(e.message)); };
  const carregarFalhas = () => api.analises("?pagina=1&limite=100").then(resposta => setFalhas(resposta.itens)).catch(e => setErro(e.message));
  useEffect(() => { carregar(); }, [pagina, filtros.nome, filtros.classe, filtros.notificacao, filtros.analise_id, filtros.inicio, filtros.fim, filtros.hora_inicio, filtros.hora_fim]);
  useEffect(() => { carregarFalhas(); const atualizacao = setInterval(() => { carregar(); carregarFalhas(); }, 5000); return () => clearInterval(atualizacao); }, [pagina, filtros.nome, filtros.classe, filtros.notificacao, filtros.analise_id, filtros.inicio, filtros.fim, filtros.hora_inicio, filtros.hora_fim]);
  useEffect(() => {
    if (!aberto) return undefined;
    const fora = e => { if (!e.target.closest("[data-campo]")) setAberto(null); };
    const tecla = e => { if (e.key === "Escape") setAberto(null); };
    document.addEventListener("mousedown", fora); document.addEventListener("keydown", tecla);
    return () => { document.removeEventListener("mousedown", fora); document.removeEventListener("keydown", tecla); };
  }, [aberto]);
  const ativos = [filtros.classe, filtros.notificacao, periodo !== "tudo", filtros.hora_inicio || filtros.hora_fim].filter(Boolean).length;
  const grupos = lista ? Object.values(lista.itens.reduce((acumulado, item) => {
    const grupo = acumulado[item.analise_id] || { ...item, itens: [], classes: [], trabalhadores: [] };
    grupo.itens.push(item);
    if (!grupo.classes.includes(item.classe)) grupo.classes.push(item.classe);
    if (item.trabalhador_nome && !grupo.trabalhadores.includes(item.trabalhador_nome)) {
      grupo.trabalhadores.push(item.trabalhador_nome);
    }
    grupo.numero = Math.min(grupo.numero ?? Infinity, item.numero ?? Infinity);
    grupo.notificado = grupo.notificado || item.notificado;
    acumulado[item.analise_id] = grupo;
    return acumulado;
  }, {})).sort((a, b) => (b.numero ?? 0) - (a.numero ?? 0)) : [];
  const mudar = novo => { setPagina(1); setFiltros(novo); };
  const escolher = (campo, valor) => { mudar({ ...filtros, [campo]: valor }); setAberto(null); };
  const escolherPeriodo = chave => { setPeriodo(chave); if (chave !== "custom") { mudar({ ...filtros, inicio: inicioDoPeriodo(chave), fim: "" }); setAberto(null); } };
  const limparTudo = () => { setPeriodo("tudo"); mudar({ nome: "", classe: "", notificacao: "", analise_id: "", inicio: "", fim: "", hora_inicio: "", hora_fim: "" }); setAberto(null); };
  async function abrirEvidencias(grupo) {
    setCarregandoEvidencia(grupo.analise_id);
    try {
      // O filtro afeta somente a tabela. O modal sempre recupera a análise
      // completa para exibir uma evidência por EPI ausente no vídeo.
      const resposta = await api.ocorrencias(`?pagina=1&limite=100&analise_id=${grupo.analise_id}`);
      const itens = resposta.itens;
      const porClasse = Object.values(itens.filter(item => item.evidencia_url).reduce((melhores, item) => {
        if (!melhores[item.classe] || item.confianca > melhores[item.classe].confianca) melhores[item.classe] = item;
        return melhores;
      }, {}));
      const trabalhadores = [...new Set(itens.map(item => item.trabalhador_nome).filter(Boolean))];
      const registros = await Promise.all(porClasse.map(async item => ({
        item, url: await api.evidenciaOcorrencia(item.id),
      })));
      setEvidencia({ grupo: { ...grupo, itens, trabalhadores }, registros });
    }
    catch (e) { setErro(e.message); } finally { setCarregandoEvidencia(""); }
  }
  function fecharEvidencia() {
    evidencia?.registros?.forEach(registro => URL.revokeObjectURL(registro.url));
    setEvidencia(null);
  }
  const idsComOcorrencia = new Set(grupos.map(item => item.analise_id));
  const falhasVisiveis = falhas.filter(item => {
    if (idsComOcorrencia.has(item.id)) return false;
    if (filtros.classe || filtros.notificacao) return false;
    if (filtros.analise_id && item.id !== filtros.analise_id) return false;
    if (filtros.nome && !item.nome.toLocaleLowerCase().includes(filtros.nome.toLocaleLowerCase())) return false;
    const data = item.gravado_em || item.criado_em.slice(0, 10);
    if (filtros.inicio && data < filtros.inicio) return false;
    if (filtros.fim && data > filtros.fim) return false;
    if (filtros.hora_inicio && (!item.gravado_hora || item.gravado_hora < filtros.hora_inicio)) return false;
    if (filtros.hora_fim && (!item.gravado_hora || item.gravado_hora > filtros.hora_fim)) return false;
    return true;
  });
  const comoAnalise = grupo => ({ id: grupo.analise_id, nome: grupo.nome_analise,
    arquivo: grupo.arquivo, setor: grupo.setor, local: grupo.local,
    gravado_em: grupo.gravado_em, gravado_hora: grupo.gravado_hora });
  async function salvarEdicao(event) {
    event.preventDefault(); const dados = Object.fromEntries(new FormData(event.currentTarget));
    dados.gravado_em = dados.gravado_em || null; dados.gravado_hora = dados.gravado_hora || null;
    try { await api.atualizarAnalise(editando.id, dados); setEditando(null); await Promise.all([carregar(), carregarFalhas()]); toast.mostrar("Dados da ocorrência atualizados.", "sucesso"); }
    catch (e) { setErro(e.message); }
  }
  async function confirmarExclusao() {
    if (!excluindo) return; setBusy(true);
    try { await api.excluirAnalise(excluindo.id); setExcluindo(null); await Promise.all([carregar(), carregarFalhas()]); toast.mostrar("Ocorrência, vídeo e evidências excluídos.", "sucesso"); }
    catch (e) { setErro(e.message); setExcluindo(null); } finally { setBusy(false); }
  }
  return <><div className="page-head"><h1>Histórico de ocorrências</h1></div><Alerta>{erro}</Alerta><section className="card list-card occurrences-card">
    <div className="hist-head"><div className="hist-acoes"><label className="occurrence-search"><span className="sr-only">Pesquisar nome da ocorrência</span><input type="search" value={filtros.nome} maxLength="150" placeholder="Pesquisar ocorrência…" aria-label="Pesquisar pelo nome da ocorrência" onChange={e => mudar({ ...filtros, nome: e.target.value })}/></label>
      {filtros.analise_id && <button type="button" className="chip-limpa" onClick={() => mudar({ ...filtros, analise_id: "" })}>Filtrando por uma análise ×</button>}
      <button type="button" className={`button funil ${ativos ? "on" : ""}`} aria-expanded={painel} aria-label="Abrir filtros" title="Filtros" onClick={() => { setPainel(!painel); setAberto(null); }}>
        <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d="M3 4.5h18l-7 8.2V19l-4 2v-8.3z"/></svg>{ativos > 0 && <b className="cont">{ativos}</b>}
      </button></div><h2 className="occurrence-total">{lista ? contagem(grupos.length + falhasVisiveis.length) : "Ocorrências"}</h2></div>
    {painel && <div className="filtro-painel">
      <Campo id="epi" rotulo="Equipamento de Proteção Individual" resumo={filtros.classe ? CLASSES[filtros.classe] : "Todos"} aberto={aberto} onAbrir={setAberto}>
        <Opcoes valor={filtros.classe} onEscolher={v => escolher("classe", v)} opcoes={[["", "Todos"], ...EPIS.map(k => [k, CLASSES[k], COR_EPI[k]])]}/>
      </Campo>
      <Campo id="status" rotulo="Status" resumo={{ notificado: "Notificado", em_aberto: "Não notificado" }[filtros.notificacao] || "Todos"} aberto={aberto} onAbrir={setAberto}>
        <Opcoes valor={filtros.notificacao} onEscolher={v => escolher("notificacao", v)} opcoes={[["", "Todos"], ["notificado", "Notificado", "#3b82f6"], ["em_aberto", "Não notificado", "#f59e0b"]]}/>
      </Campo>
      <Campo id="data" rotulo="Data da Ocorrência" resumo={periodo === "custom" ? (filtros.inicio || filtros.fim ? `${filtros.inicio ? formatarData(filtros.inicio) : "…"} – ${filtros.fim ? formatarData(filtros.fim) : "…"}` : "Personalizado") : PERIODOS.find(([k]) => k === periodo)[1]} aberto={aberto} onAbrir={setAberto}>
        <Opcoes valor={periodo} onEscolher={escolherPeriodo} opcoes={PERIODOS}/>
        {periodo === "custom" && <div className="intervalo"><label>De o dia<input type="date" value={filtros.inicio} max={filtros.fim || undefined} onChange={e => mudar({ ...filtros, inicio: e.target.value })}/></label><label>Até o dia<input type="date" value={filtros.fim} min={filtros.inicio || undefined} onChange={e => mudar({ ...filtros, fim: e.target.value })}/></label></div>}
      </Campo>
      <Campo id="horario" rotulo="Horário da Ocorrência" resumo={filtros.hora_inicio || filtros.hora_fim ? `${filtros.hora_inicio || "00:00"} – ${filtros.hora_fim || "23:59"}` : "Qualquer horário"} aberto={aberto} onAbrir={setAberto}>
        <div className="intervalo"><small className="muted">Horário da gravação informado no envio</small><label>De<input type="time" value={filtros.hora_inicio} max={filtros.hora_fim || undefined} onChange={e => mudar({ ...filtros, hora_inicio: e.target.value })}/></label><label>Até<input type="time" value={filtros.hora_fim} min={filtros.hora_inicio || undefined} onChange={e => mudar({ ...filtros, hora_fim: e.target.value })}/></label>
        <button type="button" className="text-action" onClick={() => mudar({ ...filtros, hora_inicio: "", hora_fim: "" })}>Limpar horário</button></div>
      </Campo>
      {ativos > 0 && <div className="filtro-acoes"><button type="button" className="button" onClick={limparTudo}>Limpar filtros</button></div>}
    </div>}
    {!lista ? <Carregando/> : <><div className="table-wrap"><table className="occurrences-table compact"><thead><tr><th>Caso</th><th>Ocorrência</th><th>EPIs ausentes</th><th>Trabalhador</th><th>Status</th><th>Ações</th></tr></thead><tbody>
      {falhasVisiveis.map(item => <tr className={item.status === "falhou" ? "analysis-failure-row" : "analysis-clean-row"} key={`analise-${item.id}`}><td><b className="caso">—</b></td><td><span className="occurrence-name"><b>{item.nome}</b><small>{item.arquivo}</small></span></td><td>{item.status === "falhou" ? <span className="failure-cell"><b>Falha na análise</b><small title={item.erro || "Motivo não informado"}>{item.erro || "Motivo técnico não informado."}</small></span> : item.status === "concluida" ? <span className="clean-cell"><b>Nenhuma ausência detectada</b><small>Processamento concluído normalmente.</small></span> : <span className="processing-cell">Aguardando processamento</span>}</td><td>—</td><td><span className={`badge ${item.status}`}>{STATUS_ANALISE[item.status]}</span></td><td><span className="occurrence-actions"><button type="button" className="table-action action-download" onClick={() => api.baixarAnalise(item).catch(e => setErro(e.message))}>Baixar</button><button type="button" className="table-action action-edit" onClick={() => setEditando(item)}>Editar</button><button type="button" className="table-action action-delete" disabled={item.status === "pendente" || item.status === "processando"} onClick={() => setExcluindo(item)}>Excluir</button></span></td></tr>)}
      {grupos.map(item => { const temEvidencia = item.itens.some(registro => registro.evidencia_url); const analise = comoAnalise(item); return <tr key={item.analise_id}><td><b className="caso">#{Number.isFinite(item.numero) ? item.numero : "—"}</b></td><td><span className="occurrence-name"><b>{item.nome_analise}</b><small>{item.arquivo}</small></span></td><td><span className="epi-tags">{item.classes.map(classe => <span className="epi-tag" key={classe}><i className="pto" style={{ "--c": COR_EPI[classe] }}/>{CLASSES[classe] || classe}</span>)}</span></td><td>{item.trabalhadores.length ? item.trabalhadores.join(", ") : "Não identificado"}</td><td><span className={`badge ${item.notificado ? "notificado" : "em-aberto"}`}>{item.notificado ? "Notificado" : "Não notificado"}</span></td><td><span className="occurrence-actions">{temEvidencia ? <button type="button" className="table-action action-view" disabled={carregandoEvidencia === item.analise_id} onClick={() => abrirEvidencias(item)}>{carregandoEvidencia === item.analise_id ? "Abrindo…" : "Visualizar"}</button> : null}<button type="button" className="table-action action-download" onClick={() => api.baixarAnalise(analise).catch(e => setErro(e.message))}>Baixar</button><button type="button" className="table-action action-edit" onClick={() => setEditando(analise)}>Editar</button><button type="button" className="table-action action-delete" onClick={() => setExcluindo(analise)}>Excluir</button></span></td></tr>})}
      {!falhasVisiveis.length && !grupos.length && <tr className="empty-table-row"><td colSpan="6">Nenhuma ocorrência encontrada.</td></tr>}
    </tbody></table></div></>}
  </section>
  {evidencia && <Modal wide title={`Evidências da ocorrência #${Number.isFinite(evidencia.grupo.numero) ? evidencia.grupo.numero : "—"}`} onClose={fecharEvidencia}><div className="evidence-context"><div><small>Ocorrência</small><b>{evidencia.grupo.nome_analise}</b></div><div><small>Setor</small><b>{evidencia.grupo.setor}</b></div><div><small>Local</small><b>{evidencia.grupo.local}</b></div><div><small>Data</small><b>{evidencia.grupo.gravado_em ? formatarData(evidencia.grupo.gravado_em) : "Não informada"}</b></div><div><small>Horário</small><b>{evidencia.grupo.gravado_hora || "Não informado"}</b></div></div><div className={`evidence-gallery ${evidencia.registros.length === 1 ? "single" : ""}`}>{evidencia.registros.map(({ item, url }) => <article className="evidence-modal" key={item.classe}><img src={url} alt={`Evidência de ${CLASSES[item.classe] || item.classe}`}/><div><b>{CLASSES[item.classe] || item.classe}</b><span>{evidencia.grupo.trabalhadores.length ? evidencia.grupo.trabalhadores.join(", ") : "Trabalhador não identificado"}</span></div></article>)}</div></Modal>}
  {editando && <Modal title="Editar ocorrência" onClose={() => setEditando(null)}><form className="form-stack" onSubmit={salvarEdicao}><label>Nome da ocorrência<input name="nome" minLength="2" maxLength="150" defaultValue={editando.nome} required/></label><label>Nome do arquivo<input name="arquivo" defaultValue={editando.arquivo} required/></label><label>Setor<input name="setor" defaultValue={editando.setor} required/></label><label>Local<input name="local" defaultValue={editando.local} required/></label><div className="form-grid"><label>Data da gravação<input name="gravado_em" type="date" defaultValue={editando.gravado_em || ""}/></label><label>Horário da gravação<input name="gravado_hora" type="time" min="00:00" max="23:59" step="60" defaultValue={editando.gravado_hora || ""}/></label></div><button className="button primary">Salvar alterações</button></form></Modal>}
  {excluindo && <Modal title="Excluir ocorrência" onClose={() => !busy && setExcluindo(null)}><div className="delete-confirm"><p>Tem certeza de que deseja excluir <b>{excluindo.nome}</b>?</p><small>O vídeo, o relatório, as evidências e os registros relacionados serão removidos. Esta ação não poderá ser desfeita.</small><div className="modal-actions"><button type="button" className="button" disabled={busy} onClick={() => setExcluindo(null)}>Cancelar</button><button type="button" className="button confirm-delete" disabled={busy} onClick={confirmarExclusao}>{busy ? "Excluindo…" : "Excluir definitivamente"}</button></div></div></Modal>}</>;
}

function Pessoas() {
  const [lista, setLista] = useState(null); const [erro, setErro] = useState("");
  const carregar = () => api.trabalhadores().then(setLista).catch(e => setErro(e.message)); useEffect(() => { carregar(); }, []);
  async function acesso(pessoa) { try { const autorizado = !pessoa.acesso_sistema; await api.atualizarTrabalhador(pessoa.id, { acesso_sistema: autorizado }); await carregar(); toast.mostrar(autorizado ? "Acesso ao sistema concedido." : "Acesso ao sistema revogado.", "sucesso"); } catch (e) { setErro(e.message); } }
  if (erro && !lista) return <Falha erro={erro}/>;
  const icone = caminho => <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">{caminho}</svg>;
  const PAPEIS = { administrador: "Administrador", trabalhador: "Trabalhador", operador: "Operador" };
  return <><div className="page-head page-head-centro"><h1>Permissão de Acesso</h1><button className="button primary btn-grande btn-analisar" onClick={() => ir("pessoa/nova")}><span>Criar Cadastro</span></button></div><Alerta>{erro}</Alerta>
    <div className="access-note">Usuários autorizados mantêm a licença de entrada até que um administrador revogue o acesso.</div>
    {!lista ? <Carregando/> : <><div className="stats people-stats"><Stat value={lista.length} label="Pessoas cadastradas"/><Stat value={lista.filter(p => p.acesso_sistema).length} label="Acessos autorizados"/><Stat value={lista.filter(p => !p.acesso_sistema).length} label="Somente monitoramento"/></div>
    <div className="people-list">{lista.map(p => <div className="person-row" key={p.id}><span className="avatar">{p.nome.slice(0,1)}</span><span className="person-data"><b>{p.nome}</b><small>{p.email}</small></span>
      <span className={`badge role-chip role-${p.papel}`}>{PAPEIS[p.papel] || p.papel}{!p.ativo && <em>Inativo</em>}</span>
      <span className="person-acoes"><button type="button" className="btn-suave azul" onClick={() => ir(`pessoa/${p.id}`)}>{icone(<><path d="M12 20h9"/><path d="M16.5 3.5a2.1 2.1 0 0 1 3 3L7 19l-4 1 1-4z"/></>)}Editar</button>
      <button type="button" className={`btn-suave ${p.acesso_sistema ? "vermelho" : "verde"}`} onClick={() => acesso(p)}>{p.acesso_sistema ? icone(<><rect x="4" y="11" width="16" height="10" rx="2"/><path d="M8 11V7a4 4 0 0 1 8 0v4"/></>) : icone(<><rect x="4" y="11" width="16" height="10" rx="2"/><path d="M8 11V7a4 4 0 0 1 7.5-2"/></>)}{p.acesso_sistema ? "Revogar acesso" : "Conceder acesso"}</button></span></div>)}</div></>}</>;
}

function PessoaForm({ id }) {
  const editando = Boolean(id); const [pessoa, setPessoa] = useState(null); const [fotos, setFotos] = useState([null,null,null]); const [erro, setErro] = useState(""); const [sucesso, setSucesso] = useState(""); const [busy, setBusy] = useState(false);
  const [senha, setSenha] = useState("");
  useEffect(() => { if (id) api.trabalhador(id).then(setPessoa).catch(e => setErro(e.message)); }, [id]);
  const labels = ["Frontal", "Esquerda", "Direita"];
  function escolher(index, file) { const next=[...fotos]; next[index]=file; setFotos(next); }
  function gerarSenha() {
    const caracteres = "ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz23456789!@#$%";
    const numeros = crypto.getRandomValues(new Uint32Array(14));
    setSenha(Array.from(numeros, numero => caracteres[numero % caracteres.length]).join(""));
  }
  async function salvar(event) {
    event.preventDefault(); setBusy(true); setErro(""); setSucesso(""); const form = event.currentTarget; const data = new FormData(form);
    try {
      if (editando) {
        const payload = { nome:data.get("nome"), email:data.get("email"), acesso_sistema:data.get("acesso_sistema") === "on", papel:data.get("papel") };
        if (data.get("senha")) payload.senha=data.get("senha");
        await api.atualizarTrabalhador(id,payload);
        if (fotos.some(Boolean)) { if (!fotos.every(Boolean)) throw new Error("Selecione três novas referências faciais para concluir a substituição."); const body=new FormData(); fotos.forEach(f=>body.append("fotos",f)); await api.trocarFotos(id,body); }
        toast.mostrar("Cadastro atualizado com sucesso.", "sucesso"); ir("pessoas");
      } else {
        if (!fotos.every(Boolean)) throw new Error("Selecione três referências faciais.");
        const body=new FormData(); ["nome","email","consentimento","acesso_sistema","papel","senha"].forEach(k => { const v=data.get(k); if (v) body.append(k, v === "on" ? "true" : v); }); fotos.forEach(f=>body.append("fotos",f));
        await api.cadastrarTrabalhador(body); toast.mostrar("Cadastro realizado com sucesso.", "sucesso"); ir("pessoas");
      }
    } catch(e) { setErro(e.message); } finally { setBusy(false); }
  }
  async function excluir() { if (!confirm(`Excluir ${pessoa.nome}?`)) return; try { await api.excluirTrabalhador(id); ir("pessoas"); } catch(e) { setErro(e.message); } }
  if (editando && !pessoa && !erro) return <Carregando/>;
  return <><div className="page-head"><div><h1>{editando ? "Editar acesso facial" : "Cadastrar acesso facial"}</h1><p>{editando ? "Atualize os dados, permissões e, se necessário, as referências." : "Registre dados e três referências do mesmo rosto."}</p></div><button className="button" onClick={() => ir("pessoas")}>Voltar</button></div><form className="person-form" onSubmit={salvar}><section className="card form-stack"><h2>Dados pessoais</h2><label>Nome completo<input name="nome" defaultValue={pessoa?.nome || ""} placeholder="Ex.: Ana Silva" required/></label><label>E-mail<input name="email" type="email" defaultValue={pessoa?.email || ""} placeholder="usuario@exemplo.com" required/></label>{!editando && <label className="check"><input name="consentimento" type="checkbox" required/><span>Consentimento específico registrado</span></label>}<small>O cadastro pode ser excluído a qualquer momento.</small><label className="check"><input name="acesso_sistema" type="checkbox" defaultChecked={pessoa?.acesso_sistema}/><span>Permitir acesso facial ao painel</span></label><label>Perfil de acesso<select className="role-select" name="papel" defaultValue={pessoa?.papel === "administrador" ? "administrador" : "trabalhador"}><option value="administrador">Administrador</option><option value="trabalhador">Trabalhador</option></select></label><label>Senha temporária {editando && <small>(deixe vazia para manter)</small>}<div className="password-generator"><input name="senha" type="text" minLength="8" value={senha} onChange={event => setSenha(event.target.value)} placeholder="Gere ou digite uma senha" autoComplete="new-password"/><button className="button" type="button" onClick={gerarSenha}>Gerar senha</button></div></label>{senha && <div className="temporary-password"><b>Entregue esta senha ao usuário</b><code>{senha}</code><small>Ela será armazenada somente como hash e não poderá ser consultada depois.</small></div>}<small>O acesso ao painel só é liberado quando a opção acima estiver marcada.</small>{editando && <button type="button" className="button danger-button" onClick={excluir}>Excluir pessoa</button>}</section><section className="card face-references"><h2>Referências faciais</h2><p>Uma frontal e duas levemente laterais.</p><div className="reference-grid">{labels.map((label,index) => <label className={`reference-card ${fotos[index] ? "valid" : ""}`} key={label}>{fotos[index] ? <img src={URL.createObjectURL(fotos[index])} alt={label}/> : <span className="head-placeholder"/>}<b>{label}</b><small>{fotos[index] ? "Selecionada" : editando ? "Manter atual" : "Adicionar foto"}</small><input type="file" accept="image/jpeg,image/png,image/webp" hidden onChange={e=>escolher(index,e.target.files[0] || null)}/></label>)}</div><span className="photo-count">{fotos.filter(Boolean).length} de 3 novas fotos selecionadas</span><Alerta>{erro}</Alerta><Alerta success>{sucesso}</Alerta><button className="button primary wide" disabled={busy}>{busy ? "Salvando…" : editando ? "Salvar alterações" : "Concluir cadastro"}</button></section></form></>;
}

function Modal({ title, onClose, children, wide = false }) { return <div className="modal-backdrop" onMouseDown={e => e.target === e.currentTarget && onClose()}><div className={`modal card ${wide ? "modal-wide" : ""}`}><div className="modal-head"><h2>{title}</h2><button onClick={onClose} aria-label="Fechar">×</button></div>{children}</div></div>; }

function Conteudo() {
  const [estado, setEstado] = useState({ carregando:true, configurado:true, usuario:null, erro:"" }); const [entrou, setEntrou] = useState(false);
  useEffect(() => {
    const expirar = event => setEstado({ carregando:false, configurado:true, usuario:null, erro:event.detail || "A sessão expirou. Autentique-se novamente." });
    addEventListener("vigia:sessao-expirada", expirar);
    return () => removeEventListener("vigia:sessao-expirada", expirar);
  }, []);
  useEffect(() => { (async () => { try { const cfg=await api.configuracao(); if (!cfg.configurado) return setEstado({carregando:false,configurado:false,usuario:null,erro:""}); if (!sessao.token()) return setEstado({carregando:false,configurado:true,usuario:null,erro:""}); const usuario=await api.eu(); setEstado({carregando:false,configurado:true,usuario,erro:""}); } catch(e) { sessao.salvar(""); setEstado({carregando:false,configurado:true,usuario:null,erro:e.message}); } })(); }, []);
  async function sair() { try { await api.sair(); } catch (_) {} sessao.salvar(""); setEntrou(false); setEstado({...estado,usuario:null}); location.hash=""; }
  if (estado.carregando) return <Carregando/>;
  if (!estado.configurado) return <Setup onAuth={usuario => { setEntrou(true); setEstado({carregando:false,configurado:true,usuario,erro:""}); }}/>;
  if (!estado.usuario) return <Login aviso={estado.erro} onAuth={usuario => { setEntrou(true); setEstado({carregando:false,configurado:true,usuario,erro:""}); }}/>;
  return <div className={entrou ? "entrada-borrada" : ""}><Shell usuario={estado.usuario} onLogout={sair}/></div>;
}

/* Se alguma tela falhar de forma inesperada, mostra um aviso em vez de deixar a página em branco. */
class Protecao extends Component {
  state = { falhou: false };
  static getDerivedStateFromError() { return { falhou: true }; }
  componentDidCatch(erro) { console.error(erro); toast.mostrar("A interface apresentou uma falha inesperada. Recarregue a página.", "erro"); }
  render() { return this.state.falhou ? <div className="loading">Algo deu errado nesta tela.<br/><button className="button primary" style={{marginTop:12}} onClick={() => location.reload()}>Recarregar página</button></div> : this.props.children; }
}

export default function App() { return <><Protecao><Conteudo/></Protecao><Toasts/></>; }
