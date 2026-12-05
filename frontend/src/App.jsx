import { Component, useEffect, useMemo, useRef, useState, useSyncExternalStore } from "react";
import { api, sessao } from "./api";

const CLASSES = { sem_oculos: "Óculos Protetivo", sem_luva: "Luvas", sem_colete: "Colete Refletivo", sem_capacete: "Capacete de Segurança", sem_mascara: "Máscara" };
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
const toast = {
  mostrar(mensagem, tipo = "erro") {
    const msg = String(mensagem);
    const bloqueante = tipo === "erro" && /backend|servidor|conectar|conex|indispon|expirad|c[âa]mera/i.test(msg);
    const duracao = tipo === "sucesso" ? 5000 : bloqueante ? 12000 : 7000;
    const existente = avisos.itens.find(a => a.msg === msg && a.tipo === tipo);
    avisos.itens = existente ? avisos.itens.map(a => a === existente ? { ...a, rev: a.rev + 1, duracao } : a)
      : [...avisos.itens, { id: avisos.proximo++, msg, tipo, duracao, rev: 0 }];
    emitirAvisos();
  },
  fechar(id) { avisos.itens = avisos.itens.filter(a => a.id !== id); emitirAvisos(); },
};

function Toasts() {
  const itens = useSyncExternalStore(assinarAvisos, () => avisos.itens);
  if (!itens.length) return null;
  return <div className="toasts" aria-live="polite">{itens.map(a => <div key={a.id} className={`toast ${a.tipo}`} role={a.tipo === "erro" ? "alert" : "status"}>
    <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">{a.tipo === "sucesso" ? <><circle cx="12" cy="12" r="9"/><path d="m8 12.5 2.7 2.7L16 9.5"/></> : <><circle cx="12" cy="12" r="9"/><path d="M12 7.5v5.5M12 16.5h.01"/></>}</svg>
    <span>{a.msg}</span><button type="button" onClick={() => toast.fechar(a.id)} aria-label="Fechar aviso">×</button>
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
    if (!navigator.mediaDevices?.getUserMedia) { setCamera("indisponivel"); setErro("Este navegador não permite acessar a câmera. Entre com e-mail e senha."); return; }
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ video: { facingMode: "user", width: { ideal: 720 }, height: { ideal: 720 } }, audio: false });
      streamRef.current = stream; if (videoRef.current) { videoRef.current.srcObject = stream; await videoRef.current.play(); }
      setCamera("pronta"); setScanStatus("Leitura automática ativa");
    } catch (_) { setCamera("bloqueada"); setScanStatus("Autorize a câmera para continuar"); setErro("Câmera bloqueada. Autorize o acesso à câmera no navegador ou entre com e-mail e senha."); }
  }
  function pararCamera() { streamRef.current?.getTracks().forEach((track) => track.stop()); streamRef.current = null; }
  useEffect(() => {
    if (modo === "facial") iniciarCamera(); else pararCamera();
    return pararCamera;
  }, [modo]);

  async function capturar() {
    const video = videoRef.current;
    if (!video?.videoWidth) throw new Error("A câmera ainda não está pronta.");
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
        await new Promise(resolve => setTimeout(resolve, 700));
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
  return <div className="login-page">
    <aside className="login-intro"><Logo grande/><h1>Proteção acompanhada e riscos prevenidos.</h1><p>Acesso local para a demonstração do Curiosus, com alternativa por e-mail.</p><small className="academic">Demonstração de aplicação em âmbito empresarial</small></aside>
    <main className="login-main"><ThemeToggle flutuante/><section className="login-card card"><h2>Entrar no Curiosus</h2>{modo === "facial" ? <><p>Aproxime-se da câmera. A entrada acontece automaticamente.</p><div className={`face-circle face-scan ${busy ? "scanning" : ""}`}><video ref={videoRef} muted playsInline/><div className="face-copy"><b>Centralize o rosto</b><small>Olhe de frente · boa iluminação</small></div></div><span className={`camera-status ${camera} ${busy ? "reading" : ""}`}>{scanStatus}</span><Alerta>{erro}</Alerta><button className="button login-alternative" type="button" onClick={() => { setModo("senha"); setErro(""); setBusy(false); }}>Entrar com e-mail e senha</button></> : <form className="form-stack login-password" onSubmit={entrarSenha}><p>Use a senha definida ou gerada no cadastro.</p><label>E-mail<input name="email" type="email" required autoFocus/></label><label>Senha<input name="senha" type="password" minLength="8" required/></label><Alerta>{erro}</Alerta><button className="button primary" disabled={busy}>{busy ? "Entrando…" : "Entrar"}</button><button className="button" type="button" onClick={() => { setModo("facial"); setErro(""); setBusy(false); }}>Voltar ao reconhecimento facial</button></form>}</section></main>
  </div>;
}

function Shell({ usuario, onLogout }) {
  const rotaCompleta = useHash(); const rota = rotaCompleta.split("?")[0];
  const pessoaId = rota.startsWith("pessoa/") ? rota.slice(7) : null;
  const nav = [["visao-geral","Visão geral"],["monitoramento","Monitoramento"],["ocorrencias","Ocorrências"]];
  return <div className="app-shell"><aside className="sidebar"><Logo/><span className="nav-title">Operação</span><nav>{nav.map(([id,label]) => <button key={id} data-nav={id} className={rota === id ? "active" : ""} onClick={() => ir(id)}><i/>{label}</button>)}</nav>{usuario.papel === "administrador" && <><span className="nav-title">Administração</span><nav><button data-nav="pessoas" className={rota === "pessoas" || pessoaId || rota === "pessoa/nova" ? "active" : ""} onClick={() => ir("pessoas")}><i/>Unidade de Gerência</button></nav></>}<div className="sidebar-user"><b>{usuario.nome}</b><span>{usuario.papel}</span><button type="button" className="logout" onClick={onLogout} aria-label="Sair" title="Sair"><svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.9" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d="M2 2h13v5.5M15 11.7v6.1h-5"/><path d="M2 2v18.5l8-2.7V6z"/><path d="M11.7 9.4h10.8M18.5 6l4 3.4-4 3.4"/></svg></button></div></aside><div className="app-area"><header className="topbar"><span>{rota === "visao-geral" ? "INSPEÇÃO DE EPI" : rota === "monitoramento" ? "ENVIO DE VÍDEOS PARA ANÁLISES" : rota === "ocorrencias" ? "CONSULTA E REVISÃO DE EVIDÊNCIAS" : ""}</span><div><ThemeToggle/></div></header><main className="content">{rota === "monitoramento" ? <Videos/> : rota === "ocorrencias" ? <Ocorrencias/> : rota === "pessoas" ? <Pessoas/> : pessoaId ? <PessoaForm id={pessoaId === "nova" ? null : pessoaId}/> : <Dashboard/>}</main></div></div>;
}

function Dashboard() {
  const [dados, setDados] = useState(null); const [erro, setErro] = useState("");
  useEffect(() => { api.indicadores().then(setDados).catch(e => setErro(e.message)); }, []);
  if (erro) return <Falha erro={erro}/>; if (!dados) return <Carregando/>;
  const porStatus = Object.fromEntries(dados.analises_por_status.map(x => [x.status, x.total])); const tipos = EPIS.map(chave => ({ chave, total: (dados.por_classe.find(x => x.chave === chave) || {}).total || 0 })); const max = Math.max(1, ...tipos.map(x => x.total));
  const hoje = new Date(); const prefixoMes = `${hoje.getFullYear()}-${String(hoje.getMonth() + 1).padStart(2, "0")}`;
  const mensal = (dados.por_dia || []).filter(x => x.chave.startsWith(prefixoMes)).reduce((soma, x) => soma + x.total, 0);
  return <><div className="page-head page-head-centro"><h1>Ocorrências de EPI e acompanhamento das tratativas</h1><button className="button primary btn-analisar" onClick={() => ir("monitoramento")}><span>Analisar vídeo</span></button></div>
    <div className="dash-layout"><div className="dash-esquerda"><div className="stats">
            <Stat value={mensal} label="Ocorrências Mensais" acao={{ cor: "azul", rotulo: "Ver ocorrências do último mês", destino: "ocorrencias?periodo=1m" }}/>
      <Stat value={dados.analises_em_aberto || 0} label="Análises em aberto" note="Aguardando notificação" acao={{ cor: "verde", rotulo: "Ver ocorrências em aberto", destino: "ocorrencias?notificacao=em_aberto" }}/></div>
      <section className="card grafico"><h2>Ocorrências por tipo de EPI</h2><p className="muted">Dados cadastrados no SQLite</p><div className="chart">{tipos.map(item => <div className="chart-col" key={item.chave}><b>{item.total}</b><span style={{height: `${item.total ? Math.max(12, item.total/max*170) : 4}px`}}/><small>{CLASSES[item.chave] || item.chave}</small><button type="button" className="consultar" onClick={() => ir(`ocorrencias?classe=${item.chave}`)}>Consultar</button></div>)}</div></section></div>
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
  return <section className="card"><h2>Análises recentes</h2><Alerta>{erro}</Alerta>{!dados ? <Carregando/> : <><div className="activity">{dados.itens.map(item => {
    const epis = EPIS.filter(k => item.epis_ausentes.includes(k));
    return <button key={item.id} onClick={() => ir("monitoramento")}>
      <span className="epi-dots">{epis.length ? epis.map(k => <i key={k} className="dot-epi" style={{ "--c": COR_EPI[k] }} title={`EPI ausente: ${CLASSES[k]}`}/>) : <i className="dot-epi vazio" title="Nenhuma ocorrência"/>}</span>
      <span><b>{item.arquivo}</b><small>{item.setor} · {STATUS_ANALISE[item.status]}{item.status === "concluida" ? ` · ${contagem(item.total_ocorrencias)}` : ""}</small></span></button>;
  })}{!dados.itens.length && <p className="empty">Envie o primeiro vídeo.</p>}</div><Paginacao pagina={pagina} paginas={paginas} onMudar={setPagina}/></>}</section>;
}

function ZonaVideo() {
  const entrada = useRef(null); const [arquivo, setArquivo] = useState(null); const [arrastando, setArrastando] = useState(false);
  function aceitar(arquivos) {
    const novo = arquivos && arquivos[0]; if (!novo) return;
    if (!FORMATOS_VIDEO.includes(extensaoDe(novo.name))) { toast.mostrar("Formato não suportado. Use MP4, MKV, MOV, AVI ou WebM."); if (entrada.current) entrada.current.value = ""; setArquivo(null); return; }
    if (arquivos !== entrada.current.files) { const lista = new DataTransfer(); lista.items.add(novo); entrada.current.files = lista.files; }
    setArquivo(novo);
  }
  function limpar(event) { event.stopPropagation(); entrada.current.value = ""; setArquivo(null); }
  const abrir = () => entrada.current.click();
  return <div className={`zona-video ${arrastando ? "arrastando" : ""} ${arquivo ? "com-arquivo" : ""}`} role="button" tabIndex={0} aria-label="Selecionar vídeo" onClick={abrir}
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
  const [lista, setLista] = useState(null); const [erro, setErro] = useState(""); const [busy, setBusy] = useState(false); const [editando, setEditando] = useState(null);
  const [pagina, setPagina] = useState(1); const [zonaChave, setZonaChave] = useState(0);
  const carregar = (p = pagina) => api.analises(`?pagina=${p}&limite=15`).then(setLista).catch(e => setErro(e.message));
  useEffect(() => { carregar(pagina); }, [pagina]);
  async function enviar(event) {
    event.preventDefault(); const form = event.currentTarget; const video = form.video.files[0];
    if (!video) { setErro(""); toast.mostrar("Selecione ou arraste um vídeo para gerar o relatório."); return; }
    setBusy(true); setErro("");
    try { await api.enviarAnalise(video, Object.fromEntries(new FormData(form))); form.reset(); setZonaChave(k => k + 1); setPagina(1); await carregar(1); }
    catch (e) { setErro(e.message); } finally { setBusy(false); }
  }
  async function salvarEdicao(event) {
    event.preventDefault(); const dados = Object.fromEntries(new FormData(event.currentTarget)); dados.gravado_em = dados.gravado_em || null; dados.gravado_hora = dados.gravado_hora || null;
    try { await api.atualizarAnalise(editando.id, dados); setEditando(null); carregar(); } catch (e) { setErro(e.message); }
  }
  async function excluir(item) { if (!confirm(`Excluir ${item.arquivo}?`)) return; try { await api.excluirAnalise(item.id); if (lista.itens.length === 1 && pagina > 1) setPagina(pagina - 1); else carregar(); } catch (e) { setErro(e.message); } }
  const paginas = lista ? Math.max(1, Math.ceil(lista.total / 15)) : 1;
  const quando = item => [item.gravado_em ? formatarData(item.gravado_em) : formatarData(item.criado_em.slice(0, 10)), item.gravado_hora].filter(Boolean).join(" ");
  return <><div className="page-head"><h1>Envie uma gravação para inspecionar o uso de EPI</h1></div><Alerta>{erro}</Alerta>
  <form className="card form-stack" style={{marginBottom:24}} onSubmit={enviar}><h2>Nova análise de vídeo</h2><ZonaVideo key={zonaChave}/>
    <div className="form-grid quatro"><label>Setor<input name="setor" required placeholder="Ex.: Laboratório"/></label><label>Local<input name="local" required placeholder="Ex.: Bancada 01"/></label><label>Data da gravação<input name="gravado_em" type="date"/></label><label>Horário da gravação<input name="gravado_hora" type="time"/></label></div>
    <button className="button primary" disabled={busy}>{busy ? "Enviando…" : "Gerar relatório"}</button></form>
  <section className="card list-card"><h2>Histórico de vídeos</h2>{!lista ? <Carregando/> : <><div className="analysis-list">{lista.itens.map(item => <div className="analysis-row" key={item.id}><span><b>{item.arquivo}</b><small>{item.setor} · {item.local} · {quando(item)}{item.status === "concluida" ? ` · ${contagem(item.total_ocorrencias)}` : ""}</small></span><em className={`badge ${item.status}`}>{STATUS_ANALISE[item.status]}</em><button className="text-action" onClick={() => ir(`ocorrencias?analise=${item.id}`)}>Ocorrências</button><button className="text-action" onClick={() => api.baixarAnalise(item).catch(e => setErro(e.message))}>Baixar</button><button className="text-action" onClick={() => setEditando(item)}>Editar</button><button className="text-action danger-text" onClick={() => excluir(item)}>Excluir</button></div>)}{!lista.itens.length && <p className="empty">Nenhum vídeo enviado.</p>}</div><Paginacao pagina={pagina} paginas={paginas} onMudar={setPagina}/></>}</section>
  {editando && <Modal title="Editar análise" onClose={() => setEditando(null)}><form className="form-stack" onSubmit={salvarEdicao}><label>Nome do arquivo<input name="arquivo" defaultValue={editando.arquivo} required/></label><label>Setor<input name="setor" defaultValue={editando.setor} required/></label><label>Local<input name="local" defaultValue={editando.local} required/></label><div className="form-grid"><label>Data da gravação<input name="gravado_em" type="date" defaultValue={editando.gravado_em || ""}/></label><label>Horário da gravação<input name="gravado_hora" type="time" defaultValue={editando.gravado_hora || ""}/></label></div><button className="button primary">Salvar alterações</button></form></Modal>}</>;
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
  const [filtros, setFiltros] = useState({ classe: classeValida, notificacao: notificacaoValida, analise_id: params.get("analise") || "", inicio: inicioDoPeriodo(periodoValido), fim: "", hora_inicio: "", hora_fim: "" });
  const [pagina, setPagina] = useState(1); const [painel, setPainel] = useState(Boolean(classeValida || notificacaoValida || periodoValido)); const [periodo, setPeriodo] = useState(periodoValido || "tudo"); const [aberto, setAberto] = useState(null); const [lista, setLista] = useState(null); const [erro, setErro] = useState("");
  const carregar = () => { const q = new URLSearchParams({ pagina: String(pagina), limite: "20" }); Object.entries(filtros).forEach(([k, v]) => v && q.set(k, v)); api.ocorrencias(`?${q}`).then(setLista).catch(e => setErro(e.message)); };
  useEffect(() => { carregar(); }, [pagina, filtros.classe, filtros.notificacao, filtros.analise_id, filtros.inicio, filtros.fim, filtros.hora_inicio, filtros.hora_fim]);
  useEffect(() => {
    if (!aberto) return undefined;
    const fora = e => { if (!e.target.closest("[data-campo]")) setAberto(null); };
    const tecla = e => { if (e.key === "Escape") setAberto(null); };
    document.addEventListener("mousedown", fora); document.addEventListener("keydown", tecla);
    return () => { document.removeEventListener("mousedown", fora); document.removeEventListener("keydown", tecla); };
  }, [aberto]);
  const ativos = [filtros.classe, filtros.notificacao, periodo !== "tudo", filtros.hora_inicio || filtros.hora_fim].filter(Boolean).length;
  const paginas = lista ? Math.max(1, Math.ceil(lista.total / 20)) : 1;
  const mudar = novo => { setPagina(1); setFiltros(novo); };
  const escolher = (campo, valor) => { mudar({ ...filtros, [campo]: valor }); setAberto(null); };
  const escolherPeriodo = chave => { setPeriodo(chave); if (chave !== "custom") { mudar({ ...filtros, inicio: inicioDoPeriodo(chave), fim: "" }); setAberto(null); } };
  const limparTudo = () => { setPeriodo("tudo"); mudar({ classe: "", notificacao: "", analise_id: "", inicio: "", fim: "", hora_inicio: "", hora_fim: "" }); setAberto(null); };
  return <><div className="page-head"><h1>Histórico de ocorrências</h1></div><Alerta>{erro}</Alerta><section className="card list-card">
    <div className="hist-head"><h2>{lista ? contagem(lista.total) : "Ocorrências"}</h2><div className="hist-acoes">
      {filtros.analise_id && <button type="button" className="chip-limpa" onClick={() => mudar({ ...filtros, analise_id: "" })}>Filtrando por uma análise ×</button>}
      <button type="button" className={`button funil ${ativos ? "on" : ""}`} aria-expanded={painel} aria-label="Abrir filtros" title="Filtros" onClick={() => { setPainel(!painel); setAberto(null); }}>
        <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d="M3 4.5h18l-7 8.2V19l-4 2v-8.3z"/></svg>{ativos > 0 && <b className="cont">{ativos}</b>}
      </button></div></div>
    {painel && <div className="filtro-painel">
      <Campo id="epi" rotulo="Equipamento de Proteção Individual" resumo={filtros.classe ? CLASSES[filtros.classe] : "Todos"} aberto={aberto} onAbrir={setAberto}>
        <Opcoes valor={filtros.classe} onEscolher={v => escolher("classe", v)} opcoes={[["", "Todos"], ...EPIS.map(k => [k, CLASSES[k], COR_EPI[k]])]}/>
      </Campo>
      <Campo id="status" rotulo="Status" resumo={{ notificado: "Notificado", em_aberto: "Em aberto" }[filtros.notificacao] || "Todos"} aberto={aberto} onAbrir={setAberto}>
        <Opcoes valor={filtros.notificacao} onEscolher={v => escolher("notificacao", v)} opcoes={[["", "Todos"], ["notificado", "Notificado", "#3b82f6"], ["em_aberto", "Em aberto", "#f59e0b"]]}/>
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
    {!lista ? <Carregando/> : <><div className="table-wrap"><table><thead><tr><th>Caso N°</th><th>Tipo de EPI</th><th>Setor</th><th>Trabalhador</th><th>Data</th><th>Horário</th><th>Status</th></tr></thead><tbody>{lista.itens.map(item => <tr key={item.id}><td><b className="caso">#{item.numero ?? "—"}</b></td><td><span className="epi-tag"><i className="pto" style={{ "--c": COR_EPI[item.classe] }}/>{CLASSES[item.classe] || item.classe}</span></td><td>{item.setor}</td><td>{item.trabalhador_nome || "Não identificado"}</td><td>{item.gravado_em ? formatarData(item.gravado_em) : "—"}</td><td>{item.gravado_hora || "—"}</td><td><span className={`badge ${item.notificado ? "notificado" : "em-aberto"}`}>{item.notificado ? "Notificado" : "Em Aberto"}</span></td></tr>)}{!lista.itens.length && <tr><td colSpan="7" className="empty">Nenhuma ocorrência encontrada.</td></tr>}</tbody></table></div><Paginacao pagina={pagina} paginas={paginas} onMudar={setPagina}/></>}
  </section></>;
}

function Pessoas() {
  const [lista, setLista] = useState(null); const [erro, setErro] = useState("");
  const carregar = () => api.trabalhadores().then(setLista).catch(e => setErro(e.message)); useEffect(() => { carregar(); }, []);
  async function acesso(pessoa) { try { await api.atualizarTrabalhador(pessoa.id, { acesso_sistema: !pessoa.acesso_sistema }); carregar(); } catch (e) { setErro(e.message); } }
  if (erro && !lista) return <Falha erro={erro}/>;
  const icone = caminho => <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">{caminho}</svg>;
  const PAPEIS = { administrador: "Administrador", trabalhador: "Trabalhador", operador: "Operador" };
  return <><div className="page-head page-head-centro"><h1>Permissão de Acesso</h1><button className="button primary btn-grande btn-analisar" onClick={() => ir("pessoa/nova")}><span>Criar Cadastro</span></button></div><Alerta>{erro}</Alerta>
    <div className="access-note">Usuários autorizados mantêm a licença de entrada até que um administrador revogue o acesso.</div>
    {!lista ? <Carregando/> : <><div className="stats"><Stat value={lista.length} label="Pessoas cadastradas" note="Com consentimento"/><Stat value={lista.filter(p => p.acesso_sistema).length} label="Acessos autorizados" note="Até a revogação"/><Stat value={lista.filter(p => !p.acesso_sistema).length} label="Somente monitoramento" note="Sem entrada no painel"/></div>
    <div className="people-list">{lista.map(p => <div className="person-row" key={p.id}><span className="avatar">{p.nome.slice(0,1)}</span><span className="person-data"><b>{p.nome}</b><small>{p.email}</small></span>
      <span className="role-chip">{PAPEIS[p.papel] || p.papel}{!p.ativo && <em>Inativo</em>}</span>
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
        if (fotos.some(Boolean)) { if (!fotos.every(Boolean)) throw new Error("Para substituir as referências, selecione as três fotos."); const body=new FormData(); fotos.forEach(f=>body.append("fotos",f)); await api.trocarFotos(id,body); }
        setSucesso("Cadastro atualizado com sucesso."); setPessoa(await api.trabalhador(id));
      } else {
        if (!fotos.every(Boolean)) throw new Error("Selecione as três referências faciais.");
        const body=new FormData(); ["nome","email","consentimento","acesso_sistema","papel","senha"].forEach(k => { const v=data.get(k); if (v) body.append(k, v === "on" ? "true" : v); }); fotos.forEach(f=>body.append("fotos",f));
        const criada=await api.cadastrarTrabalhador(body); setSucesso("Pessoa cadastrada com sucesso."); setTimeout(()=>ir(`pessoa/${criada.id}`),600);
      }
    } catch(e) { setErro(e.message); } finally { setBusy(false); }
  }
  async function excluir() { if (!confirm(`Excluir ${pessoa.nome}?`)) return; try { await api.excluirTrabalhador(id); ir("pessoas"); } catch(e) { setErro(e.message); } }
  if (editando && !pessoa && !erro) return <Carregando/>;
  return <><div className="page-head"><div><h1>{editando ? "Editar acesso facial" : "Cadastrar acesso facial"}</h1><p>{editando ? "Atualize os dados, permissões e, se necessário, as referências." : "Registre dados e três referências do mesmo rosto."}</p></div><button className="button" onClick={() => ir("pessoas")}>Voltar</button></div><form className="person-form" onSubmit={salvar}><section className="card form-stack"><h2>Dados pessoais</h2><label>Nome completo<input name="nome" defaultValue={pessoa?.nome || ""} placeholder="Ex.: Ana Silva" required/></label><label>E-mail<input name="email" type="email" defaultValue={pessoa?.email || ""} placeholder="usuario@exemplo.com" required/></label>{!editando && <label className="check"><input name="consentimento" type="checkbox" required/><span>Consentimento específico registrado</span></label>}<small>O cadastro pode ser excluído a qualquer momento.</small><label className="check"><input name="acesso_sistema" type="checkbox" defaultChecked={pessoa?.acesso_sistema}/><span>Permitir acesso facial ao painel</span></label><label>Perfil de acesso<select name="papel" defaultValue={pessoa?.papel === "administrador" ? "administrador" : "trabalhador"}><option value="administrador">Administrador</option><option value="trabalhador">Trabalhador</option></select></label><label>Senha temporária {editando && <small>(deixe vazia para manter)</small>}<div className="password-generator"><input name="senha" type="text" minLength="8" value={senha} onChange={event => setSenha(event.target.value)} placeholder="Gere ou digite uma senha" autoComplete="new-password"/><button className="button" type="button" onClick={gerarSenha}>Gerar senha</button></div></label>{senha && <div className="temporary-password"><b>Entregue esta senha ao usuário</b><code>{senha}</code><small>Ela será armazenada somente como hash e não poderá ser consultada depois.</small></div>}<small>O acesso ao painel só é liberado quando a opção acima estiver marcada.</small>{editando && <button type="button" className="button danger-button" onClick={excluir}>Excluir pessoa</button>}</section><section className="card face-references"><h2>Referências faciais</h2><p>Uma frontal e duas levemente laterais.</p><div className="reference-grid">{labels.map((label,index) => <label className={`reference-card ${fotos[index] ? "valid" : ""}`} key={label}>{fotos[index] ? <img src={URL.createObjectURL(fotos[index])} alt={label}/> : <span className="head-placeholder"/>}<b>{label}</b><small>{fotos[index] ? "Selecionada" : editando ? "Manter atual" : "Adicionar foto"}</small><input type="file" accept="image/jpeg,image/png,image/webp" hidden onChange={e=>escolher(index,e.target.files[0] || null)}/></label>)}</div><span className="photo-count">{fotos.filter(Boolean).length} de 3 novas fotos selecionadas</span><Alerta>{erro}</Alerta><Alerta success>{sucesso}</Alerta><button className="button primary wide" disabled={busy}>{busy ? "Salvando…" : editando ? "Salvar alterações" : "Concluir cadastro"}</button></section></form></>;
}

function Modal({ title, onClose, children }) { return <div className="modal-backdrop" onMouseDown={e => e.target === e.currentTarget && onClose()}><div className="modal card"><div className="modal-head"><h2>{title}</h2><button onClick={onClose} aria-label="Fechar">×</button></div>{children}</div></div>; }

function Conteudo() {
  const [estado, setEstado] = useState({ carregando:true, configurado:true, usuario:null, erro:"" }); const [entrou, setEntrou] = useState(false);
  useEffect(() => {
    const expirar = event => setEstado({ carregando:false, configurado:true, usuario:null, erro:event.detail || "Sessão expirada. Entre novamente." });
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
  componentDidCatch(erro) { console.error(erro); toast.mostrar("Ocorreu um erro inesperado nesta tela. Recarregue a página para continuar.", "erro"); }
  render() { return this.state.falhou ? <div className="loading">Algo deu errado nesta tela.<br/><button className="button primary" style={{marginTop:12}} onClick={() => location.reload()}>Recarregar página</button></div> : this.props.children; }
}

export default function App() { return <><Protecao><Conteudo/></Protecao><Toasts/></>; }
