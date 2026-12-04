# Vigia EPI | Backend

API REST em FastAPI. Análises e ocorrências são modeladas com SQLModel e armazenadas em SQLite. O serviço chama a inferência Python existente com o checkpoint V2.

## Executar no Windows

Na raiz do repositório, usando o mesmo ambiente virtual da IA:

```powershell
& .\ia\.venv\Scripts\python.exe -m pip install -r backend/requirements.txt
$env:VIGIA_DEVICE = '0'
& .\ia\.venv\Scripts\python.exe -m uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 3001
```

Para ativar reconhecimento facial na demonstração, instale também:

```powershell
& .\ia\.venv\Scripts\python.exe -m pip install -r backend/requirements-biometria.txt
& .\ia\.venv\Scripts\python.exe -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
$env:VIGIA_BIOMETRIA_CHAVE = 'cole-aqui-a-chave-gerada'
```

Gere a chave apenas uma vez e guarde-a fora do Git. Use exatamente a mesma chave
nos próximos inícios do servidor; se ela for perdida, os embeddings armazenados
não poderão ser recuperados. As fotos enviadas não são gravadas.

Abra `http://127.0.0.1:3001/docs` para acessar o Swagger e `/api/saude` para verificar a API. Use `VIGIA_DEVICE=cpu` quando estiver sem CUDA. O padrão é CPU. Execute uma instância do servidor por diretório de dados.

O backend usa `ia/.venv/Scripts/python.exe` quando disponível no Windows e `ia/.venv/bin/python` no Linux. Os padrões para script e pesos são `backend/ia/inferencia/analisar_video.py` e `backend/ia/modelos/vigia_epi_v2_best.pt`. Sobrescreva com `VIGIA_PYTHON`, `VIGIA_SCRIPT` e `VIGIA_PESOS` se necessário. O diretório `backend/dados` contém o SQLite e os vídeos. Para frontend em outra origem, configure `VIGIA_ORIGEM`, por exemplo `http://localhost:5173`.

## Fluxo da API

```powershell
curl.exe --data-binary "@C:/videos/exemplo.mp4" -H "Content-Type: video/mp4" "http://127.0.0.1:3001/api/analises?arquivo=exemplo.mp4&setor=Producao&local=Linha%201"
```

Envie o arquivo como corpo binário e passe `arquivo`, `setor`, `local` e, se disponível, `gravado_em` (AAAA-MM-DD) na query. O limite é de 150 MiB. Os tipos aceitos são MP4, MOV e WebM. A API retorna 202 e o endereço de consulta em `Location`. Há uma inferência por vez, com até oito vídeos ativos incluindo envios simultâneos.

| Método | Rota | Uso |
|---|---|---|
| GET | `/api/saude` | Confirma que a API está acessível |
| POST | `/api/analises` | Envia e enfileira um vídeo |
| GET | `/api/analises` | Lista as análises |
| GET | `/api/analises/:id` | Consulta estado e metadados |
| PATCH | `/api/analises/:id` | Atualiza nome, setor, local e data da gravação |
| DELETE | `/api/analises/:id` | Exclui análise concluída/falha, ocorrências e vídeo |
| GET | `/api/analises/:id/arquivo` | Recupera o vídeo originalmente enviado |
| GET | `/api/analises/:id/relatorio` | Retorna o relatório concluído. Use `baixar=1` para exportar JSON |
| GET | `/api/ocorrencias` | Lista sinalizações por classe e janela |
| GET | `/api/ocorrencias/:id` | Consulta uma sinalização e os metadados do vídeo |
| PATCH | `/api/ocorrencias/:id` | Atualiza `status` e `observacao`. Falsos positivos exigem motivo |
| GET | `/api/indicadores` | Agrupa sinais por classe, setor e dia |
| POST | `/api/trabalhadores` | Cadastra trabalhador com 3–5 fotos consentidas |
| GET | `/api/trabalhadores` | Lista trabalhadores sem expor embeddings |
| PATCH | `/api/trabalhadores/:id` | Atualiza nome, e-mail ou estado ativo |
| DELETE | `/api/trabalhadores/:id` | Exclui cadastro e desvincula a biometria histórica |
| POST | `/api/autenticacao/facial` | Reconhece uma foto atual e abre sessão persistente até revogação |
| GET | `/api/autenticacao/eu` | Consulta o trabalhador da sessão Bearer |
| POST | `/api/autenticacao/sair` | Revoga a sessão atual |

As listagens aceitam `pagina`, `limite`, `inicio`, `fim` e `setor`. A listagem de ocorrências também aceita `classe`, `status` e `analise_id`. Indicadores aceitam `inicio`, `fim` e `setor`. O dia usa a data da gravação quando informada ou a data UTC de envio. Falsos positivos ficam fora dos indicadores.

Os dois CRUDs exigidos são `trabalhadores` e `analises`. Uma análise possui várias
ocorrências por meio da chave estrangeira `ocorrencias.analise_id`. Uma análise
pendente ou em processamento retorna `409` ao ser excluída; aguarde sua conclusão.

## Cadastro facial

Abra o Swagger em `http://127.0.0.1:3001/docs`, escolha
`POST /api/trabalhadores`, clique em **Try it out** e preencha nome, e-mail,
consentimento `true` e de três a cinco fotos. Cada foto deve conter exatamente
um rosto nítido e ter até 8 MiB. Prefira uma foto frontal e duas levemente
laterais, com e sem os óculos usados no laboratório.

Também é possível enviar pelo PowerShell:

```powershell
curl.exe -X POST "http://127.0.0.1:3001/api/trabalhadores" `
  -F "nome=Ana Silva" -F "email=ana@example.com" -F "consentimento=true" `
  -F "fotos=@C:/rostos/ana-frente.jpg" `
  -F "fotos=@C:/rostos/ana-esquerda.jpg" `
  -F "fotos=@C:/rostos/ana-direita.jpg"
```

O backend extrai os embeddings, verifica se as fotos parecem ser da mesma
pessoa, cifra os vetores no SQLite e descarta os arquivos recebidos. Durante a
análise, uma identidade só é aceita quando supera o limiar e a margem em relação
à segunda pessoa mais parecida. Alertas reconhecidos geram um e-mail individual
ao trabalhador, sem anexo facial, além do fluxo existente para o setor.

Para permitir que um trabalhador entre na aplicação, atualize-o com
`PATCH /api/trabalhadores/{id}` e `{"acesso_sistema": true}`. O login recebe
uma única foto atual no campo multipart `foto`. Somente cadastros ativos e com
acesso autorizado participam da comparação. A resposta contém um token opaco;
envie-o como `Authorization: Bearer TOKEN` em `/api/autenticacao/eu` e
`/api/autenticacao/sair`. A foto de login não é armazenada.

`GET /api/trabalhadores` aceita os filtros opcionais `ativo` e
`acesso_sistema`. Assim, a tela de acessos usa
`GET /api/trabalhadores?acesso_sistema=true`. Alterar `ativo` ou
`acesso_sistema` para `false` revoga imediatamente todas as sessões abertas
daquela pessoa, preservando suas referências para identificação nos vídeos.

Na configuração atual, a inferência considera apenas `sem_oculos` e
`sem_colete`; máscara e luva estão desativadas. Os modelos pré-treinados do
InsightFace são destinados a pesquisa não comercial. Verifique a licença antes
de qualquer uso fora da apresentação acadêmica.

O InsightFace usa ONNX Runtime em CPU por padrão, deixando a GPU para o YOLO.
Caso queira executar também o reconhecimento facial na GPU, substitua o pacote
`onnxruntime` por `onnxruntime-gpu` e confirme que
`onnxruntime.get_available_providers()` contém `CUDAExecutionProvider`.

Cada sinal corresponde a um EPI em uma janela de 10 segundos. O relatório inclui instante, caixa e confiança. Em caso de reinício, análises interrompidas voltam à fila. Esta versão foi desenhada para acesso local.

## Alertas por e-mail

Copie `backend/emails_setores.exemplo.txt` para `backend/emails_setores.txt` e troque os endereços de exemplo. Use UTF-8 e uma linha por setor, no formato `Produção = sst@empresa.example, supervisao@empresa.example`. O setor é o que foi escolhido no upload. A correspondência ignora acentos, maiúsculas e espaços extras. O arquivo fica fora do Git e é lido na hora da notificação. Para usar outro caminho, defina `VIGIA_EMAIL_SETORES`.

Configure as variáveis `MAILER_HOST`, `MAILER_PORT` (padrão 465, TLS implícito) e `MAILER_FROM`. Caso o servidor SMTP exija autenticação, forneça `MAILER_USER` e `MAILER_PASSWORD` no ambiente do servidor. Os endereços e as credenciais são diferentes: o TXT indica quem recebe e as variáveis configuram quem envia. Sem `MAILER_HOST`, a análise funciona com o envio desativado.

Após uma análise com suspeitas, a API agenda um e-mail por vídeo, com os dados da gravação e um JPEG marcado para a sinalização de maior confiança de cada EPI ausente. Cada quadro vem do instante informado pelo YOLO. Vídeo sem sinalizações não agenda alerta. Setor sem endereço fica com estado `sem_destinatario`.

Consulte `GET /api/analises/{id}/notificacao` pelo Swagger. O estado `enviada` significa que o servidor SMTP aceitou a mensagem. `parcial` indica destinatários recusados, `falhou` indica erro ao preparar a mensagem, e `incerto` indica tentativa SMTP sem confirmação. O serviço preserva o relatório da IA se o e-mail falhar. Uma tentativa sem confirmação fica registrada para revisão, evitando o reenvio automático de uma mensagem que pode ter sido aceita pelo servidor.

## Migrações e contrato da API

As revisões de SQLite em `app/migracoes.py` são aplicadas na inicialização. A versão fica em `PRAGMA user_version`. O avanço da revisão e o DDL usam a mesma transação. Bancos anteriores compatíveis preservam as tabelas e os registros.

As listagens declaram `pagina`, `limite`, `total` e `itens` no OpenAPI. Os indicadores declaram os agrupamentos por dia, setor, classe e estado da análise. Campos desconhecidos na revisão retornam 422.

O arquivo `.env.example` documenta as variáveis aceitas. Defina-as no ambiente do servidor, por exemplo com `$env:VIGIA_DEVICE = '0'` no PowerShell.

## Autenticação e autorização

Na primeira execução, `POST /api/autenticacao/configuracao-inicial` cria o primeiro
administrador e devolve uma sessão Bearer. Depois disso, use
`POST /api/autenticacao/facial` ou `POST /api/autenticacao/senha` para entrar.

Análises, ocorrências e indicadores exigem uma sessão ativa. O CRUD de
trabalhadores e a concessão de acesso exigem o papel `administrador`. Os papéis
disponíveis são `administrador`, `operador` e `trabalhador`.

As referências podem ser substituídas por
`PUT /api/trabalhadores/{id}/fotos`, enviando de três a cinco campos `fotos`.
Revogar `acesso_sistema` ou desativar o cadastro revoga as sessões abertas.

## Testes

```powershell
& .\ia\.venv\Scripts\python.exe -m pip install -r backend/requirements-dev.txt
Push-Location backend
try { & ..\ia\.venv\Scripts\python.exe -m pytest } finally { Pop-Location }
```

Os testes exercitam upload, limite do arquivo, fila, relatório, filtros, revisão e recuperação após reinício usando inferência controlada em um banco temporário.
