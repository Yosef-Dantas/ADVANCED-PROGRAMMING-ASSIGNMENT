# Executar o Vigia EPI com Docker

O container compila o frontend React e o publica pela mesma aplicação FastAPI.
Banco, vídeos e evidências ficam no volume persistente `vigia_dados`.

## Preparar

No PowerShell, na raiz do repositório, crie o arquivo privado de configuração e
preencha nele a mesma chave Fernet usada no ambiente local:

```powershell
Copy-Item backend/.env.example backend/.env
notepad backend/.env
```

O Compose carrega `backend/.env` automaticamente quando ele existe. Esse arquivo
é ignorado pelo Git e também pode conter as variáveis `MAILER_*` do SMTP.

## Construir e iniciar

```powershell
docker compose up --build -d
docker compose ps
```

Abra:

- aplicação: <http://127.0.0.1:3001>
- Swagger: <http://127.0.0.1:3001/docs>
- saúde: <http://127.0.0.1:3001/api/saude>

## Logs e encerramento

```powershell
docker compose logs -f vigia-epi
docker compose down
```

`docker compose down` preserva o volume. Para apagar também todos os cadastros,
vídeos e evidências do ambiente Docker, use `docker compose down -v` somente
quando tiver certeza.

## Observações

- A imagem usa CPU por padrão para funcionar em qualquer computador com Docker.
- O primeiro início baixa os modelos do InsightFace quando a biometria é usada;
  mantenha acesso à internet nessa etapa.
- Não copie `.env`, banco, vídeos, fotos ou chaves para a imagem.
- Para a apresentação com RTX 4050, a execução nativa continua mais rápida; o
  container comprova empacotamento e portabilidade como recurso adicional.
