import { useEffect, useMemo, useRef, useState } from "react";
import { api, sessao } from "./api";

const CLASSES = { sem_oculos: "Sem óculos", sem_colete: "Sem colete", sem_luva: "Sem luvas", sem_mascara: "Sem máscara" };
const STATUS_ANALISE = { pendente: "Pendente", processando: "Processando", concluida: "Concluída", falhou: "Falhou" };
const STATUS_OCORRENCIA = { aberta: "Aberta", em_revisao: "Em revisão", resolvida: "Resolvida", falso_positivo: "Falso positivo" };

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
  return <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d="M12 2l8 3v6c0 5-3.5 9-8 11-4.5-2-8-6-8-11V5z"/><path d="M8 14a4 4 0 0 1 8 0M7 14h10M12 9.5V11"/></svg>;
}

function Logo({ dark = true }) {
  return <div className={`brand ${dark ? "brand-dark" : ""}`}><span className="brand-icon"><Shield /></span><span><b>Vigia EPI</b><small>Segurança do Trabalho</small></span></div>;
}

function Alerta({ children, success = false }) {
  if (!children) return null;
  return <div className={`alert ${success ? "success" : ""}`} role="alert">{children}</div>;
}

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
  return <div className="setup-page"><div className="setup-card card"><Logo dark={false}/><h1>Configuração inicial</h1><p>Crie o primeiro administrador. Depois você poderá cadastrar as referências faciais dentro do sistema.</p><form className="form-stack" onSubmit={submit}><label>Nome completo<input name="nome" required minLength="2"/></label><label>E-mail<input name="email" type="email" required/></label><label>Senha<input name="senha" type="password" minLength="8" required/><small>Mínimo de 8 caracteres.</small></label><Alerta>{erro}</Alerta><button className="button primary" disabled={busy}>{busy ? "Configurando…" : "Criar administrador"}</button></form></div></div>;
}

function Login({ onAuth, aviso = "" }) {
  const videoRef = useRef(null); const streamRef = useRef(null); const scanLock = useRef(false);
  const [modo, setModo] = useState("facial"); const [camera, setCamera] = useState("iniciando");
  const [erro, setErro] = useState(aviso); const [busy, setBusy] = useState(false);
  const [scanStatus, setScanStatus] = useState("Aguardando a câmera…");

  async function iniciarCamera() {
    setErro(""); setCamera("iniciando"); setScanStatus("Aguardando a câmera…");
    if (!navigator.mediaDevices?.getUserMedia) { setCamera("indisponivel"); return; }
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ video: { facingMode: "user", width: { ideal: 720 }, height: { ideal: 720 } }, audio: false });
      streamRef.current = stream; if (videoRef.current) { videoRef.current.srcObject = stream; await videoRef.current.play(); }
      setCamera("pronta"); setScanStatus("Leitura automática ativa");
    } catch (_) { setCamera("bloqueada"); setScanStatus("Autorize a câmera para continuar"); }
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
      scanLock.current = true; setBusy(true); setErro(""); setScanStatus("Escaneando o rosto…");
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
          setScanStatus(e.message.includes("reconhecido") || e.message.includes("ambíguo")
            ? "Aproxime o rosto e olhe para a câmera" : e.message);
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
    <aside className="login-intro"><Logo/><h1>Segurança começa com identificação responsável.</h1><p>Acesso local para a demonstração do Vigia EPI, com alternativa por e-mail.</p><div className="privacy-list"><span>✓ Consentimento registrado</span><span>✓ Vetores criptografados</span><span>✓ Imagem de login não armazenada</span></div><small className="academic">Demonstração acadêmica · processamento local</small></aside>
    <main className="login-main"><section className="login-card card"><h2>Entrar no Vigia EPI</h2>{modo === "facial" ? <><p>Aproxime-se da câmera. A entrada acontece automaticamente.</p><div className={`face-circle face-scan ${busy ? "scanning" : ""}`}><video ref={videoRef} muted playsInline/><div className="scan-grid"/><div className="scan-line"/><div className="face-guide"><i/><i/><i/><i/></div><div className="face-copy"><b>Centralize o rosto</b><small>Olhe de frente · boa iluminação</small></div></div><span className={`camera-status ${camera} ${busy ? "reading" : ""}`}>{scanStatus}</span><Alerta>{erro}</Alerta><button className="button login-alternative" type="button" onClick={() => { setModo("senha"); setErro(""); setBusy(false); }}>Entrar com e-mail e senha</button></> : <form className="form-stack login-password" onSubmit={entrarSenha}><p>Use a senha definida ou gerada no cadastro.</p><label>E-mail<input name="email" type="email" required autoFocus/></label><label>Senha<input name="senha" type="password" minLength="8" required/></label><Alerta>{erro}</Alerta><button className="button primary" disabled={busy}>{busy ? "Entrando…" : "Entrar"}</button><button className="button" type="button" onClick={() => { setModo("facial"); setErro(""); setBusy(false); }}>Voltar ao reconhecimento facial</button></form>}<small className="login-note">Nenhuma imagem do login é armazenada.</small></section></main>
  </div>;
}

function Shell({ usuario, onLogout }) {
  const rotaCompleta = useHash(); const rota = rotaCompleta.split("?")[0]; const [dark, setDark] = useState(() => localStorage.getItem("vigia-tema") === "dark");
  useEffect(() => { document.documentElement.dataset.theme = dark ? "dark" : "light"; localStorage.setItem("vigia-tema", dark ? "dark" : "light"); }, [dark]);
  const pessoaId = rota.startsWith("pessoa/") ? rota.slice(7) : null;
  const nav = [["visao-geral","Visão geral"],["monitoramento","Monitoramento"],["ocorrencias","Ocorrências"]];
  return <div className="app-shell"><aside className="sidebar"><Logo/><span className="nav-title">Operação</span><nav>{nav.map(([id,label]) => <button key={id} className={rota === id ? "active" : ""} onClick={() => ir(id)}><i/>{label}</button>)}</nav>{usuario.papel === "administrador" && <><span className="nav-title">Administração</span><nav><button className={rota === "pessoas" || pessoaId || rota === "pessoa/nova" ? "active" : ""} onClick={() => ir("pessoas")}><i/>Pessoas e acessos</button></nav></>}<div className="sidebar-user"><b>{usuario.nome}</b><span>{usuario.papel}</span><button onClick={onLogout}>Sair</button></div></aside><div className="app-area"><header className="topbar"><span>{rota === "visao-geral" ? "INSPEÇÃO DE EPI" : rota === "monitoramento" ? "MONITORAMENTO" : rota === "ocorrencias" ? "OCORRÊNCIAS" : "PESSOAS E ACESSOS"}</span><div><button className="icon-button" onClick={() => setDark(!dark)} aria-label="Alternar tema">{dark ? "☀" : "☾"}</button><span className="data-chip">DADOS DO BACKEND</span></div></header><main className="content">{rota === "monitoramento" ? <Videos/> : rota === "ocorrencias" ? <Ocorrencias/> : rota === "pessoas" ? <Pessoas/> : pessoaId ? <PessoaForm id={pessoaId === "nova" ? null : pessoaId}/> : <Dashboard/>}</main></div></div>;
}

function Dashboard() {
  const [dados, setDados] = useState(null); const [analises, setAnalises] = useState(null); const [erro, setErro] = useState("");
  useEffect(() => { Promise.all([api.indicadores(), api.analises("?pagina=1&limite=5")]).then(([d,a]) => { setDados(d); setAnalises(a); }).catch(e => setErro(e.message)); }, []);
  if (erro) return <Alerta>{erro}</Alerta>; if (!dados || !analises) return <Carregando/>;
  const porStatus = Object.fromEntries(dados.analises_por_status.map(x => [x.status, x.total])); const max = Math.max(1, ...dados.por_classe.map(x => x.total));
  return <><div className="page-head"><div><h1>Visão geral</h1><p>Ocorrências de EPI e acompanhamento das tratativas.</p></div><button className="button primary" onClick={() => ir("monitoramento")}>Analisar vídeo</button></div><div className="stats"><Stat value={dados.total_de_sinais} label="Ocorrências registradas" note="Sinais válidos"/><Stat value={porStatus.processando || 0} label="Em processamento" note="Análises na fila"/><Stat value={porStatus.concluida || 0} label="Análises concluídas" note="Relatórios disponíveis"/></div><div className="dashboard-grid"><section className="card"><h2>Ocorrências por classe</h2><p className="muted">Dados cadastrados no SQLite</p><div className="chart">{dados.por_classe.length ? dados.por_classe.map(item => <div className="chart-col" key={item.chave}><b>{item.total}</b><span style={{height: `${Math.max(12, item.total/max*190)}px`}}/><small>{CLASSES[item.chave] || item.chave}</small></div>) : <p className="empty">Nenhuma ocorrência registrada.</p>}</div></section><section className="card"><h2>Análises recentes</h2><div className="activity">{analises.itens.map(item => <button key={item.id} onClick={() => ir("monitoramento")}><i className={item.status}/><span><b>{item.arquivo}</b><small>{item.setor} · {STATUS_ANALISE[item.status]}</small></span></button>)}{!analises.itens.length && <p className="empty">Envie o primeiro vídeo.</p>}</div></section></div></>;
}

function Stat({ value, label, note }) { return <div className="card stat"><strong>{value}</strong><b>{label}</b><small>{note}</small></div>; }

function Videos() {
  const [lista, setLista] = useState(null); const [erro, setErro] = useState(""); const [busy, setBusy] = useState(false); const [editando, setEditando] = useState(null);
  const carregar = () => api.analises().then(setLista).catch(e => setErro(e.message));
  useEffect(() => { carregar(); }, []);
  async function enviar(event) {
    event.preventDefault(); setBusy(true); setErro(""); const form = event.currentTarget; const video = form.video.files[0];
    try { await api.enviarAnalise(video, Object.fromEntries(new FormData(form))); form.reset(); await carregar(); }
    catch (e) { setErro(e.message); } finally { setBusy(false); }
  }
  async function salvarEdicao(event) {
    event.preventDefault(); try { await api.atualizarAnalise(editando.id, Object.fromEntries(new FormData(event.currentTarget))); setEditando(null); carregar(); } catch (e) { setErro(e.message); }
  }
  async function excluir(item) { if (!confirm(`Excluir ${item.arquivo}?`)) return; try { await api.excluirAnalise(item.id); carregar(); } catch (e) { setErro(e.message); } }
  return <><div className="page-head"><div><h1>Monitoramento</h1><p>Envie uma gravação para inspecionar o uso de EPI em janelas de 10 segundos.</p></div></div><Alerta>{erro}</Alerta><div className="two-columns"><form className="card form-stack" onSubmit={enviar}><h2>Nova análise de vídeo</h2><label className="dropzone">Selecionar vídeo<input name="video" type="file" accept="video/mp4,video/quicktime,video/webm" required/><span>MP4, MOV ou WebM · até 150 MiB</span></label><div className="form-grid"><label>Setor<input name="setor" required placeholder="Ex.: Laboratório"/></label><label>Local<input name="local" required placeholder="Ex.: Bancada 01"/></label><label>Data da gravação<input name="gravado_em" type="date"/></label></div><button className="button primary" disabled={busy}>{busy ? "Enviando…" : "Gerar relatório"}</button></form><section className="card info-card"><h2>Como a análise funciona</h2><ol><li>Envie uma gravação e informe setor e local.</li><li>O vídeo é dividido em janelas de 10 segundos.</li><li>O resultado aparece nas ocorrências.</li></ol></section></div><section className="card list-card"><h2>Análises recentes</h2>{!lista ? <Carregando/> : <div className="analysis-list">{lista.itens.map(item => <div className="analysis-row" key={item.id}><span><b>{item.arquivo}</b><small>{item.setor} · {item.local} · {item.gravado_em || item.criado_em.slice(0,10)}</small></span><em className={`badge ${item.status}`}>{STATUS_ANALISE[item.status]}</em><button className="text-action" onClick={() => ir(`ocorrencias?analise=${item.id}`)}>Ocorrências</button><button className="text-action" onClick={() => api.baixarAnalise(item).catch(e => setErro(e.message))}>Baixar</button><button className="text-action" onClick={() => setEditando(item)}>Editar</button><button className="text-action danger-text" onClick={() => excluir(item)}>Excluir</button></div>)}{!lista.itens.length && <p className="empty">Nenhum vídeo enviado.</p>}</div>}</section>{editando && <Modal title="Editar análise" onClose={() => setEditando(null)}><form className="form-stack" onSubmit={salvarEdicao}><label>Nome do arquivo<input name="arquivo" defaultValue={editando.arquivo} required/></label><label>Setor<input name="setor" defaultValue={editando.setor} required/></label><label>Local<input name="local" defaultValue={editando.local} required/></label><label>Data<input name="gravado_em" type="date" defaultValue={editando.gravado_em || ""}/></label><button className="button primary">Salvar alterações</button></form></Modal>}</>;
}

function Ocorrencias() {
  const routeQuery = location.hash.split("?")[1] || ""; const initialAnalysis = new URLSearchParams(routeQuery).get("analise") || "";
  const [filtros, setFiltros] = useState({ classe: "", status: "", analise_id: initialAnalysis }); const [lista, setLista] = useState(null); const [erro, setErro] = useState(""); const [selecionada, setSelecionada] = useState(null);
  const carregar = () => { const q = new URLSearchParams({ pagina: "1", limite: "50" }); Object.entries(filtros).forEach(([k,v]) => v && q.set(k,v)); api.ocorrencias(`?${q}`).then(setLista).catch(e => setErro(e.message)); };
  useEffect(() => { carregar(); }, [filtros.classe, filtros.status, filtros.analise_id]);
  async function revisar(event) { event.preventDefault(); try { await api.revisarOcorrencia(selecionada.id, Object.fromEntries(new FormData(event.currentTarget))); setSelecionada(null); carregar(); } catch (e) { setErro(e.message); } }
  return <><div className="page-head"><div><h1>Ocorrências</h1><p>Consulte o histórico e revise as evidências encontradas.</p></div></div><Alerta>{erro}</Alerta><section className="card filter-card"><h2>Filtros</h2><div className="filter-row"><label>EPI ausente<select value={filtros.classe} onChange={e => setFiltros({...filtros, classe:e.target.value})}><option value="">Todos</option>{Object.entries(CLASSES).filter(([k]) => k !== "sem_mascara").map(([k,v]) => <option value={k} key={k}>{v}</option>)}</select></label><label>Tratativa<select value={filtros.status} onChange={e => setFiltros({...filtros, status:e.target.value})}><option value="">Todas</option>{Object.entries(STATUS_OCORRENCIA).map(([k,v]) => <option value={k} key={k}>{v}</option>)}</select></label><button className="button" onClick={() => setFiltros({classe:"",status:"",analise_id:""})}>Limpar filtros</button></div></section><section className="card list-card">{!lista ? <Carregando/> : <><h2>{lista.total} ocorrências</h2><div className="table-wrap"><table><thead><tr><th>Classe</th><th>Trabalhador</th><th>Setor / local</th><th>Instante</th><th>Confiança</th><th>Status</th><th/></tr></thead><tbody>{lista.itens.map(item => <tr key={item.id}><td><span className="badge warning">{CLASSES[item.classe]}</span></td><td>{item.trabalhador_nome || "Não identificado"}</td><td>{item.setor} / {item.local}</td><td>{Math.floor(item.instante/60)}:{String(Math.floor(item.instante%60)).padStart(2,"0")}</td><td>{Math.round(item.confianca*100)}%</td><td>{STATUS_OCORRENCIA[item.status]}</td><td><button className="text-action" onClick={() => setSelecionada(item)}>Revisar</button></td></tr>)}</tbody></table></div></>}</section>{selecionada && <Modal title={`Revisar ${CLASSES[selecionada.classe]}`} onClose={() => setSelecionada(null)}><p className="muted">{selecionada.arquivo} · {selecionada.setor} · {selecionada.trabalhador_nome || "Pessoa não identificada"}</p><form className="form-stack" onSubmit={revisar}><label>Status<select name="status" defaultValue={selecionada.status}>{Object.entries(STATUS_OCORRENCIA).map(([k,v]) => <option value={k} key={k}>{v}</option>)}</select></label><label>Observação<textarea name="observacao" maxLength="500" defaultValue={selecionada.observacao || ""}/></label><button className="button primary">Salvar revisão</button></form></Modal>}</>;
}

function Pessoas() {
  const [lista, setLista] = useState(null); const [tab, setTab] = useState("todos"); const [erro, setErro] = useState("");
  const carregar = () => api.trabalhadores().then(setLista).catch(e => setErro(e.message)); useEffect(() => { carregar(); }, []);
  async function acesso(pessoa) { try { await api.atualizarTrabalhador(pessoa.id, { acesso_sistema: !pessoa.acesso_sistema }); carregar(); } catch (e) { setErro(e.message); } }
  const itens = useMemo(() => lista?.filter(p => tab === "todos" || p.acesso_sistema) || [], [lista,tab]);
  if (erro && !lista) return <Alerta>{erro}</Alerta>;
  return <><div className="page-head"><div><h1>Pessoas</h1><p>Um único cadastro facial, com permissões diferentes.</p></div><button className="button primary wide-desktop" onClick={() => ir("pessoa/nova")}>Cadastrar pessoa</button></div><Alerta>{erro}</Alerta><div className="tabs"><button className={tab === "todos" ? "active" : ""} onClick={() => setTab("todos")}>Trabalhadores</button><button className={tab === "acessos" ? "active" : ""} onClick={() => setTab("acessos")}>Acessos ao sistema</button></div>{!lista ? <Carregando/> : <><div className="stats"><Stat value={lista.length} label="Pessoas cadastradas" note="Com consentimento"/><Stat value={lista.filter(p => p.acesso_sistema).length} label="Acessos autorizados" note="Até a revogação"/><Stat value={lista.filter(p => !p.acesso_sistema).length} label="Somente monitoramento" note="Sem entrada no painel"/></div><div className="access-note">Usuários autorizados mantêm a licença de entrada até que um administrador revogue o acesso.</div><div className="people-list">{itens.map(p => <div className="person-row" key={p.id}><span className="avatar">{p.nome.slice(0,1)}</span><span className="person-data"><b>{p.nome}</b><small>{p.email}</small></span><span className="role">{p.papel}</span><b className={p.acesso_sistema ? "ok-text" : "muted"}>{p.acesso_sistema ? "Acesso ativo" : "Sem acesso"}</b><b className={p.ativo ? "ok-text" : "danger-text"}>{p.ativo ? "Ativo" : "Inativo"}</b><button className="text-action" onClick={() => ir(`pessoa/${p.id}`)}>Editar</button><button className={`text-action ${p.acesso_sistema ? "danger-text" : ""}`} onClick={() => acesso(p)}>{p.acesso_sistema ? "Revogar acesso" : "Conceder acesso"}</button></div>)}</div><section className="card access-rule"><h2>Regra de acesso</h2><p>Revogar acesso encerra imediatamente todas as sessões abertas. As referências faciais continuam disponíveis para identificação nos vídeos.</p></section></>}</>;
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
  return <><div className="page-head"><div><h1>{editando ? "Editar acesso facial" : "Cadastrar acesso facial"}</h1><p>{editando ? "Atualize os dados, permissões e, se necessário, as referências." : "Registre dados e três referências do mesmo rosto."}</p></div><button className="button" onClick={() => ir("pessoas")}>Voltar</button></div><form className="person-form" onSubmit={salvar}><section className="card form-stack"><h2>Dados pessoais</h2><label>Nome completo<input name="nome" defaultValue={pessoa?.nome || ""} placeholder="Ex.: Ana Silva" required/></label><label>E-mail<input name="email" type="email" defaultValue={pessoa?.email || ""} placeholder="usuario@exemplo.com" required/></label>{!editando && <label className="check"><input name="consentimento" type="checkbox" required/><span>Consentimento específico registrado</span></label>}<small>O cadastro pode ser excluído a qualquer momento.</small><label className="check"><input name="acesso_sistema" type="checkbox" defaultChecked={pessoa?.acesso_sistema}/><span>Permitir acesso facial ao painel</span></label><label>Perfil de acesso<select name="papel" defaultValue={pessoa?.papel || "trabalhador"}><option value="trabalhador">Trabalhador</option><option value="operador">Operador</option><option value="administrador">Administrador</option></select></label><label>Senha temporária {editando && <small>(deixe vazia para manter)</small>}<div className="password-generator"><input name="senha" type="text" minLength="8" value={senha} onChange={event => setSenha(event.target.value)} placeholder="Gere ou digite uma senha" autoComplete="new-password"/><button className="button" type="button" onClick={gerarSenha}>Gerar senha</button></div></label>{senha && <div className="temporary-password"><b>Entregue esta senha ao usuário</b><code>{senha}</code><small>Ela será armazenada somente como hash e não poderá ser consultada depois.</small></div>}<small>O acesso ao painel só é liberado quando a opção acima estiver marcada.</small>{editando && <button type="button" className="button danger-button" onClick={excluir}>Excluir pessoa</button>}</section><section className="card face-references"><h2>Referências faciais</h2><p>Uma frontal e duas levemente laterais.</p><div className="reference-grid">{labels.map((label,index) => <label className={`reference-card ${fotos[index] ? "valid" : ""}`} key={label}>{fotos[index] ? <img src={URL.createObjectURL(fotos[index])} alt={label}/> : <span className="head-placeholder"/>}<b>{label}</b><small>{fotos[index] ? "Selecionada" : editando ? "Manter atual" : "Adicionar foto"}</small><input type="file" accept="image/jpeg,image/png,image/webp" hidden onChange={e=>escolher(index,e.target.files[0] || null)}/></label>)}</div><span className="photo-count">{fotos.filter(Boolean).length} de 3 novas fotos selecionadas</span><Alerta>{erro}</Alerta><Alerta success>{sucesso}</Alerta><button className="button primary wide" disabled={busy}>{busy ? "Salvando…" : editando ? "Salvar alterações" : "Concluir cadastro"}</button></section></form></>;
}

function Modal({ title, onClose, children }) { return <div className="modal-backdrop" onMouseDown={e => e.target === e.currentTarget && onClose()}><div className="modal card"><div className="modal-head"><h2>{title}</h2><button onClick={onClose} aria-label="Fechar">×</button></div>{children}</div></div>; }

export default function App() {
  const [estado, setEstado] = useState({ carregando:true, configurado:true, usuario:null, erro:"" });
  useEffect(() => {
    const expirar = event => setEstado({ carregando:false, configurado:true, usuario:null, erro:event.detail || "Sessão expirada. Entre novamente." });
    addEventListener("vigia:sessao-expirada", expirar);
    return () => removeEventListener("vigia:sessao-expirada", expirar);
  }, []);
  useEffect(() => { (async () => { try { const cfg=await api.configuracao(); if (!cfg.configurado) return setEstado({carregando:false,configurado:false,usuario:null,erro:""}); if (!sessao.token()) return setEstado({carregando:false,configurado:true,usuario:null,erro:""}); const usuario=await api.eu(); setEstado({carregando:false,configurado:true,usuario,erro:""}); } catch(e) { sessao.salvar(""); setEstado({carregando:false,configurado:true,usuario:null,erro:e.message}); } })(); }, []);
  async function sair() { try { await api.sair(); } catch (_) {} sessao.salvar(""); setEstado({...estado,usuario:null}); location.hash=""; }
  if (estado.carregando) return <Carregando/>;
  if (!estado.configurado) return <Setup onAuth={usuario => setEstado({carregando:false,configurado:true,usuario,erro:""})}/>;
  if (!estado.usuario) return <Login aviso={estado.erro} onAuth={usuario => setEstado({carregando:false,configurado:true,usuario,erro:""})}/>;
  return <Shell usuario={estado.usuario} onLogout={sair}/>;
}
