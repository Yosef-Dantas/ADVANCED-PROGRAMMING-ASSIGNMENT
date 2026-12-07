# Vigia EPI — Frontend

Interface web do Vigia EPI, construída com React e Vite. O frontend oferece
autenticação, upload de vídeos, acompanhamento das análises, revisão de
ocorrências, indicadores e administração de trabalhadores.

## Tecnologias

- React 19;
- Vite 7;
- JavaScript;
- CSS responsivo;
- API Fetch do navegador.

## Requisitos

- Node.js 20.19 ou superior;
- npm;
- backend disponível em `http://127.0.0.1:3001`.

## Instalação

Execute na raiz do repositório:

```powershell
Set-Location frontend
npm install
```

## Executar em desenvolvimento

Inicie primeiro o backend em um PowerShell. Em outro terminal:

```powershell
Set-Location frontend
npm run dev
```

Abra <http://127.0.0.1:5173>.

O Vite usa a porta 5173 de forma estrita e encaminha `/api` para
`http://127.0.0.1:3001`. Se aparecer `Port 5173 is already in use`, uma
instância do frontend já está aberta; utilize essa instância ou encerre o
processo antigo.

## Primeiro acesso

Quando ainda não existe administrador, a aplicação abre o cadastro inicial.
Informe nome, e-mail e uma senha de pelo menos oito caracteres. Depois disso, a
tela de entrada oferece:

- reconhecimento facial automático pela câmera;
- entrada por e-mail e senha.

O login facial só funciona para pessoas ativas, com referências faciais e com
acesso ao sistema autorizado por um administrador. A imagem capturada no login
não é armazenada.

## Telas

### Visão geral

- gráfico de ocorrências por tipo de EPI;
- acesso às ocorrências filtradas pela coluna do gráfico;
- lista das análises recentes;
- atalho para analisar um vídeo.

### Monitoramento

- envio de MP4, MKV, MOV, AVI ou WebM;
- cadastro do nome da ocorrência, setor, local, data e horário;
- acompanhamento do estado da análise;
- edição, download e exclusão de vídeos.

### Ocorrências

- uma linha por vídeo analisado;
- agrupamento de todos os EPIs ausentes na mesma ocorrência;
- pesquisa pelo nome;
- filtros por período, horário, EPI e notificação;
- visualização conjunta das evidências;
- edição, download e exclusão da análise;
- apresentação do trabalhador reconhecido e do estado da notificação.

### Unidade de Gerência

Disponível para administradores:

- cadastro e edição de pessoas;
- escolha entre administrador e trabalhador;
- geração ou alteração de senha;
- autorização e revogação de acesso;
- cadastro ou substituição das referências faciais;
- ativação, desativação e exclusão do cadastro.

## Autenticação

O token Bearer retornado pelo backend fica em `sessionStorage` com a chave
`vigia-token`. Ele é enviado automaticamente nas requisições protegidas e é
removido ao sair, quando o backend retorna `401/403` ou quando o acesso é
revogado.

A sessão não é compartilhada entre navegadores e desaparece quando a sessão da
aba é encerrada. O backend mantém a autorização válida até logout ou revogação.

## Integração com a API

Em desenvolvimento, o proxy do Vite torna a API disponível em `/api`. Para usar
outro endereço, crie `frontend/.env.local`:

```text
VITE_API_URL=http://127.0.0.1:3001/api
```

Reinicie o Vite depois de alterar uma variável `VITE_*`.
Se o navegador passar a chamar esse endereço diretamente em vez do proxy,
configure também `$env:VIGIA_ORIGEM = 'http://127.0.0.1:5173'` antes de iniciar
o backend.

As chamadas estão centralizadas em `src/api.js`. O frontend não deve acessar o
SQLite nem os modelos diretamente.

## Build de produção

```powershell
Set-Location frontend
npm run build
```

O resultado é gerado em `frontend/dist/`. Quando essa pasta existe, o FastAPI
a publica na rota `/`; portanto, é possível executar somente o backend durante
a apresentação:

```powershell
Set-Location ..
& .\ia\.venv\Scripts\python.exe -m uvicorn app.main:app `
  --app-dir backend `
  --host 127.0.0.1 `
  --port 3001
```

Nesse modo, abra <http://127.0.0.1:3001>.

Para conferir o build separadamente:

```powershell
npm run preview
```

## Estrutura

```text
frontend/
├── src/
│   ├── App.jsx          telas, navegação e componentes
│   ├── api.js           integração com o backend e sessão
│   ├── main.jsx         inicialização do React
│   └── styles.css       tema e layout responsivo
├── index.html
├── package.json
└── vite.config.js
```

## Problemas comuns

- **A página só atualiza com F5:** confirme que apenas uma instância do Vite está
  executando e reinicie `npm run dev` após alterações de configuração.
- **Serviço indisponível:** verifique <http://127.0.0.1:3001/api/saude>.
- **Sessão expirada em todas as telas:** limpe o token fazendo logout e entre
  novamente; confirme também se o cadastro continua ativo e autorizado.
- **Câmera indisponível:** conceda permissão ao navegador ou utilize e-mail e
  senha. A câmera funciona em `localhost`/`127.0.0.1` ou HTTPS.
- **Erro 500 no reconhecimento facial:** confira a chave biométrica e os logs do
  backend.
- **Porta 5173 ocupada:** encerre o processo Vite anterior; a configuração usa
  `strictPort` e não troca de porta automaticamente.
