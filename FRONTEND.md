# Frontend React + Vite

O frontend usa React + Vite e preserva o padrão visual original: navegação escura,
amarelo como cor principal, cartões claros e tema escuro. A versão anterior foi
mantida em `frontend/legacy/` somente como referência.

## Executar

No primeiro PowerShell:

```powershell
$env:VIGIA_BIOMETRIA_CHAVE = 'SUA_CHAVE_FERNET'
& .\ia\.venv\Scripts\python.exe -m uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 3001
```

No segundo PowerShell:

```powershell
Set-Location frontend
npm install
npm run dev
```

Abra `http://127.0.0.1:5173`. O Vite encaminha `/api` para o backend, portanto
não é necessário configurar CORS durante o desenvolvimento.

Na primeira execução, a aplicação pede nome, e-mail e senha para criar o primeiro
administrador. Depois disso, a tela de login passa a ser a entrada obrigatória e
oferece reconhecimento facial ou e-mail e senha.

## Funcionalidades

- dashboard e gráfico usando `GET /api/indicadores`;
- CRUD de vídeos/análises com upload e download;
- consulta e revisão de ocorrências;
- CRUD de trabalhadores, papéis e autorização de acesso;
- cadastro facial com três referências: frontal, esquerda e direita;
- edição dos dados, senha, permissões e fotos no mesmo formulário;
- sessões Bearer persistentes até a revogação do acesso;
- perfis `administrador`, `operador` e `trabalhador`;
- tema claro/escuro e layout responsivo.

O cadastro e a exclusão de pessoas exigem administrador. As análises, ocorrências
e indicadores exigem uma sessão ativa. Revogar `acesso_sistema` ou desativar uma
pessoa encerra suas sessões imediatamente.

## Produção

```powershell
Set-Location frontend
npm run build
```

Os arquivos gerados ficam em `frontend/dist/`.


## Novidades da API (usadas pelo front)
- `POST /api/analises` aceita MP4, MKV, MOV, AVI e WebM (tipos `video/x-matroska`, `video/x-msvideo`, `video/quicktime`, `video/mp4`, `video/webm`) e o parâmetro `gravado_hora` (`HH:MM`).
- `AnalisePublica` traz `gravado_hora`, `total_ocorrencias` e `epis_ausentes` (sem falsos positivos).
- `OcorrenciaPublica` traz `numero` (Caso N°, sequencial) e `gravado_hora`; `GET /api/ocorrencias` aceita `hora_inicio` e `hora_fim` (`HH:MM`) e ordena do caso mais recente para o mais antigo.
- Migração de banco nº 7: colunas `analises.gravado_hora` e `ocorrencias.numero` (casos antigos recebem número pela ordem de inserção).
- `OcorrenciaPublica.notificado` (e-mail de alerta da análise enviado: `enviada` ou `parcial`); `GET /api/ocorrencias?notificacao=notificado|em_aberto` filtra por esse estado.
- `GET /api/indicadores` traz `analises_em_aberto`: análises com ocorrências (sem falsos positivos) cujo alerta ainda não foi enviado.
- O front aceita `#ocorrencias?periodo=1m|7d|3m|1a`, `?notificacao=...` e `?classe=...` para abrir a lista já filtrada.
