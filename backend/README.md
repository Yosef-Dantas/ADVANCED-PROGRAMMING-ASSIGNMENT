# Vigia EPI — Backend

API REST do Vigia EPI, construída com FastAPI, SQLModel e SQLite. O backend
recebe vídeos, executa a análise de ausência de EPIs, armazena ocorrências e
evidências, reconhece trabalhadores cadastrados e pode enviar notificações por
e-mail.

## Tecnologias

- Python 3.11 ou superior;
- FastAPI e Uvicorn;
- SQLModel e SQLite;
- Ultralytics YOLO;
- InsightFace para biometria facial;
- PyAV e Pillow para leitura de vídeo e geração de evidências.

## Funcionalidades

- autenticação facial ou por e-mail e senha;
- sessões Bearer válidas até logout ou revogação administrativa;
- CRUD de trabalhadores com três a cinco referências faciais;
- CRUD de vídeos/análises;
- relacionamento 1:N entre análise e ocorrências;
- detecção de ausência de óculos, colete, luvas e capacete;
- associação da ocorrência ao trabalhador reconhecido;
- geração de imagens de evidência;
- indicadores consolidados para o dashboard;
- envio opcional de alertas por e-mail com evidências anexadas;
- migrações automáticas do banco SQLite.

## Estrutura

```text
backend/
├── app/                       API, banco, autenticação e serviços
├── dados/                     SQLite, vídeos e evidências geradas
├── ia/
│   ├── inferencia/            pipeline de análise de vídeo
│   ├── modelos/               checkpoint V5 unificado
│   └── treinamento/           scripts de preparação e treino
├── tests/                     testes automatizados
├── .env.example               referência das variáveis aceitas
└── requirements*.txt          dependências
```

`backend/dados/` é criado automaticamente e não deve ser enviado ao Git.

## Instalação no Windows

Execute na raiz do repositório:

```powershell
python -m venv ia/.venv
& .\ia\.venv\Scripts\python.exe -m pip install --upgrade pip
& .\ia\.venv\Scripts\python.exe -m pip install `
  -r backend/requirements-biometria.txt `
  -r backend/ia/requirements.txt
```

Confirme que o PyTorch reconhece a RTX 4050:

```powershell
& .\ia\.venv\Scripts\python.exe -c "import torch; print(torch.cuda.is_available(), torch.cuda.get_device_name(0) if torch.cuda.is_available() else 'CPU')"
```

Se o primeiro valor for `False`, a aplicação funciona com CPU, mas a análise de
vídeo será consideravelmente mais lenta.

## Chave biométrica

A chave Fernet protege os vetores faciais armazenados no SQLite. Gere-a uma única
vez:

```powershell
& .\ia\.venv\Scripts\python.exe -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
```

Antes de iniciar o backend, configure a chave e a GPU no mesmo PowerShell:

```powershell
$env:VIGIA_BIOMETRIA_CHAVE = 'COLE_A_CHAVE_GERADA_AQUI'
$env:VIGIA_DEVICE = '0'
```

Use sempre a mesma chave. Se ela for perdida ou alterada, os embeddings já
cadastrados não poderão ser decifrados. As fotografias originais do cadastro e
do login não são armazenadas.

> O projeto usa as variáveis do processo. O arquivo `.env` não é carregado
> automaticamente. Configure as variáveis no PowerShell antes de executar o
> servidor ou utilize um gerenciador de ambiente de sua preferência.

## Executar

Na raiz do repositório:

```powershell
& .\ia\.venv\Scripts\python.exe -m uvicorn app.main:app `
  --app-dir backend `
  --host 127.0.0.1 `
  --port 3001
```

Endereços locais:

- API: <http://127.0.0.1:3001>
- Swagger: <http://127.0.0.1:3001/docs>
- verificação de saúde: <http://127.0.0.1:3001/api/saude>

O backend também publica `frontend/dist/` quando o frontend já foi compilado.

## Primeiro acesso

1. Inicie o backend com `VIGIA_BIOMETRIA_CHAVE` configurada.
2. Inicie o frontend.
3. Na primeira abertura, informe nome, e-mail e uma senha de pelo menos oito
   caracteres.
4. Esse cadastro torna-se o primeiro administrador.
5. Os próximos usuários são cadastrados por um administrador na tela **Unidade
   de Gerência**.

O administrador pode definir o papel, gerar uma senha, autorizar a entrada no
painel e cadastrar as três referências faciais. Revogar o acesso ou desativar o
cadastro encerra imediatamente as sessões da pessoa.

## Modelos de IA ativos

| Modelo | Finalidade |
|---|---|
| `vigia_epi_v5_best.pt` | pessoa, EPIs presentes e as quatro ausências monitoradas |

A V5 unifica `sem_oculos`, `sem_colete`, `sem_luva` e `sem_capacete`. Uma
classe só é consolidada quando persiste em pelo menos dois quadros da mesma
janela de dez segundos. O modelo permanece carregado em memória entre
análises para reduzir o tempo dos vídeos seguintes.

Os resultados são adequados à demonstração acadêmica e não constituem garantia
de desempenho em ambientes, câmeras ou EPIs diferentes dos utilizados na
calibração.

## Variáveis de ambiente

| Variável | Padrão | Finalidade |
|---|---|---|
| `VIGIA_DEVICE` | `cpu` | `0` usa a primeira GPU CUDA |
| `VIGIA_DADOS` | `backend/dados` | banco, vídeos e evidências |
| `VIGIA_ORIGEM` | vazio | origem liberada pelo CORS |
| `VIGIA_PESOS` | checkpoint V5 | modelo unificado |
| `VIGIA_PESOS_AUXILIAR` | vazio | compatibilidade opcional com modelos antigos |
| `VIGIA_BIOMETRIA_CHAVE` | vazio | ativa e protege a biometria |
| `VIGIA_FACE_LIMIAR` | `0.48` | limiar facial do login |
| `VIGIA_FACE_VIDEO_LIMIAR` | `0.42` | limiar facial em vídeos |
| `VIGIA_FACE_MARGEM` | `0.05` | diferença mínima entre candidatos |
| `MAILER_HOST` | vazio | ativa o envio SMTP |
| `MAILER_PORT` | `465` | porta SMTP SSL |
| `MAILER_FROM` | — | remetente dos alertas |
| `MAILER_USER` | vazio | usuário SMTP opcional |
| `MAILER_PASSWORD` | vazio | senha SMTP opcional |

Consulte [.env.example](.env.example) para a lista completa.

## Principais rotas

Todas as rotas operacionais exigem `Authorization: Bearer TOKEN`. As rotas do
CRUD de trabalhadores exigem papel de administrador.

| Método | Rota | Uso |
|---|---|---|
| GET | `/api/saude` | confirma que o serviço está disponível |
| GET | `/api/autenticacao/configuracao` | informa se o primeiro acesso foi criado |
| POST | `/api/autenticacao/configuracao-inicial` | cria o primeiro administrador |
| POST | `/api/autenticacao/senha` | login com e-mail e senha |
| POST | `/api/autenticacao/facial` | login com uma imagem atual |
| GET | `/api/autenticacao/eu` | consulta a sessão atual |
| POST | `/api/autenticacao/sair` | revoga a sessão atual |
| POST/GET | `/api/trabalhadores` | cadastra ou lista pessoas |
| GET/PATCH/DELETE | `/api/trabalhadores/{id}` | consulta, altera ou exclui uma pessoa |
| PUT | `/api/trabalhadores/{id}/fotos` | substitui referências faciais |
| POST/GET | `/api/analises` | envia ou lista vídeos |
| GET/PATCH/DELETE | `/api/analises/{id}` | consulta, edita ou exclui uma análise |
| GET | `/api/analises/{id}/arquivo` | baixa o vídeo original |
| GET | `/api/analises/{id}/relatorio` | consulta o relatório da IA |
| GET | `/api/ocorrencias` | lista e filtra ocorrências |
| GET/PATCH | `/api/ocorrencias/{id}` | consulta ou revisa uma ocorrência |
| GET | `/api/ocorrencias/{id}/evidencia` | recupera a imagem marcada |
| GET | `/api/indicadores` | retorna os dados do dashboard |

O Swagger contém o contrato completo, os filtros e os modelos de resposta.

## Envio de vídeos

São aceitos MP4, MKV, MOV, AVI e WebM, com limite padrão de 150 MiB. O corpo da
requisição é o próprio arquivo binário; nome da ocorrência, nome do arquivo,
setor e local são enviados na query.

```powershell
curl.exe --data-binary "@C:/videos/exemplo.mp4" `
  -H "Authorization: Bearer SEU_TOKEN" `
  -H "Content-Type: video/mp4" `
  "http://127.0.0.1:3001/api/analises?nome=Porta%20do%20Laboratorio&arquivo=exemplo.mp4&setor=Laboratorio&local=Entrada"
```

A API responde `202 Accepted` e processa uma análise por vez. Análises
interrompidas por reinício retornam automaticamente à fila.

## Cadastro facial

Cada pessoa deve fornecer de três a cinco arquivos JPEG, PNG ou WebP, com até
8 MiB por imagem. Recomenda-se uma foto frontal e duas levemente laterais, todas
com boa iluminação e apenas um rosto.

```powershell
curl.exe -X POST "http://127.0.0.1:3001/api/trabalhadores" `
  -H "Authorization: Bearer SEU_TOKEN" `
  -F "nome=Ana Silva" `
  -F "email=ana@example.com" `
  -F "consentimento=true" `
  -F "acesso_sistema=true" `
  -F "papel=trabalhador" `
  -F "senha=SenhaTemporaria123" `
  -F "fotos=@C:/rostos/ana-frente.jpg" `
  -F "fotos=@C:/rostos/ana-esquerda.jpg" `
  -F "fotos=@C:/rostos/ana-direita.jpg"
```

No `curl`, cada fotografia precisa ser enviada em um campo `fotos=@arquivo`.
Enviar apenas o caminho como texto resulta em erro `422`.

## Notificações por e-mail

1. Copie `backend/emails_setores.exemplo.txt` para
   `backend/emails_setores.txt`.
2. Cadastre uma linha por setor:

```text
Laboratório = sst@empresa.example, supervisao@empresa.example
```

3. Configure o SMTP antes de iniciar a API:

```powershell
$env:MAILER_HOST = 'smtp.example.com'
$env:MAILER_PORT = '465'
$env:MAILER_FROM = 'vigia@example.com'
$env:MAILER_USER = 'vigia@example.com'
$env:MAILER_PASSWORD = 'SENHA_DO_SMTP'
```

Quando há ocorrências, o setor recebe um resumo e o trabalhador reconhecido
recebe um aviso individual. As evidências dos EPIs ausentes são anexadas. Falhas
de e-mail não apagam o relatório nem as ocorrências.

## Persistência e privacidade

- banco: `backend/dados/vigia.sqlite`;
- vídeos: `backend/dados/videos/`;
- evidências: `backend/dados/evidencias/`;
- embeddings faciais: cifrados no SQLite;
- fotos de cadastro e login: processadas em memória e descartadas;
- exclusão de análise: remove vídeo, relatório, evidências e registros
  relacionados.

Faça backup de `backend/dados/` e da chave biométrica em local seguro se quiser
preservar os cadastros entre computadores.

## Testes

```powershell
& .\ia\.venv\Scripts\python.exe -m pip install -r backend/requirements-dev.txt
Push-Location backend
try {
  & ..\ia\.venv\Scripts\python.exe -m pytest -q
} finally {
  Pop-Location
}
```

## Problemas comuns

- **Biometria indisponível ou erro 500:** confirme que
  `VIGIA_BIOMETRIA_CHAVE` está configurada no mesmo terminal do Uvicorn.
- **CUDA não utilizada:** execute a verificação do PyTorch e use
  `$env:VIGIA_DEVICE = '0'`.
- **Porta 3001 ocupada:** encerre a instância anterior ou escolha outra porta e
  ajuste o proxy do frontend.
- **Sessão expirada:** entre novamente; revogação de acesso ou desativação do
  cadastro invalida as sessões imediatamente.
- **Primeiro vídeo mais lento:** os modelos são pré-carregados em segundo plano;
  aguarde alguns segundos após iniciar a API antes da demonstração.
