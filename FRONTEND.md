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
