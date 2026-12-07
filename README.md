# Vigia EPI

Inspeção de EPIs em vídeos gravados para o trabalho de Programação Avançada. O backend recebe o vídeo, enfileira a inferência YOLO e registra as possíveis ausências por janelas de 10 segundos. Com SMTP configurado, o setor recebe um alerta com a evidência. Opcionalmente, trabalhadores consentidos podem cadastrar referências faciais para receber um aviso individual quando forem reconhecidos em uma ocorrência.

| Pasta | Responsabilidade |
|---|---|
| `backend/app/` | API FastAPI, modelos SQLModel, SQLite, fila e notificações |
| `backend/tests/` | Testes da API, do banco e de e-mail |
| `frontend/` | React + Vite, autenticação, CRUDs, upload, gráfico e gestão facial |
| `backend/ia/treinamento/` | Preparação do dataset, treinamento e avaliação |
| `backend/ia/inferencia/` | Análise de vídeo com o checkpoint YOLO V5 unificado |

Os CRUDs completos do backend são `trabalhadores` e `analises/vídeos`. O vínculo
1:N é `Análise -> Ocorrências`. Consulte [frontend/README.md](frontend/README.md) para executar
a interface React + Vite e conferir os contratos usados pelo frontend.

O acesso facial demonstrativo usa sessões opacas persistentes até revogação. Ele é
habilitado individualmente por `acesso_sistema=true`; revogar o acesso encerra as
sessões abertas e a foto de login não é salva.

## Executar no Windows

Na raiz do repositório, use o PowerShell:

```powershell
python -m venv ia/.venv
& .\ia\.venv\Scripts\python.exe -m pip install -r backend/ia/requirements.txt -r backend/requirements-biometria.txt
& .\ia\.venv\Scripts\python.exe -m uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 3001
```

Use o [Swagger](http://127.0.0.1:3001/docs) para enviar um vídeo e consultar o relatório. O padrão é CPU. Para CUDA, confirme que o PyTorch reconhece a GPU e defina `$env:VIGIA_DEVICE = '0'` antes de iniciar.

O [guia do backend](backend/README.md) traz instalação, contrato da API, biometria e configuração do SMTP. O [guia da IA](backend/ia/README.md) descreve os checkpoints e a reprodução do treinamento.

Para executar backend e frontend em um único container, consulte
[DOCKER.md](DOCKER.md).

## Verificar

```powershell
& .\ia\.venv\Scripts\python.exe -m pip install -r backend/requirements-dev.txt
Push-Location backend
try {
    & ..\ia\.venv\Scripts\python.exe -m ruff check app tests
    & ..\ia\.venv\Scripts\python.exe -m pytest
} finally { Pop-Location }
```

Os testes usam banco temporário e simulam o transporte SMTP.
