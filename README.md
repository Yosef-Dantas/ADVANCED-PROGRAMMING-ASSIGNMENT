# Vigia EPI

Inspeção de EPIs em vídeos gravados para o trabalho de Programação Avançada. O backend recebe o vídeo, enfileira a inferência YOLO e registra as possíveis ausências por janelas de 10 segundos. Com SMTP configurado, o setor recebe um alerta com a evidência.

| Pasta | Responsabilidade |
|---|---|
| `backend/app/` | API FastAPI, modelos SQLModel, SQLite, fila e notificações |
| `backend/tests/` | Testes da API, do banco e de e-mail |
| `ia/treinamento/` | Preparação do dataset, treinamento e avaliação |
| `ia/inferencia/` | Análise de vídeo com o checkpoint YOLO V2 |

## Executar no Windows

Na raiz do repositório, use o PowerShell:

```powershell
python -m venv ia/.venv
& .\ia\.venv\Scripts\python.exe -m pip install -r ia/requirements.txt -r backend/requirements.txt
& .\ia\.venv\Scripts\python.exe -m uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 3001
```

Use o [Swagger](http://127.0.0.1:3001/docs) para enviar um vídeo e consultar o relatório. O padrão é CPU. Para CUDA, confirme que o PyTorch reconhece a GPU e defina `$env:VIGIA_DEVICE = '0'` antes de iniciar.

O [guia do backend](backend/README.md) traz o contrato da API, as migrações e a configuração do SMTP. O [guia da IA](ia/README.md) descreve o dataset, o checkpoint e a reprodução do treinamento.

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
