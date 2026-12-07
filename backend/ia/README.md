# IA do Vigia EPI

Detector unificado de ausências de óculos, colete, luvas e capacete, com
associação facial opcional. A versão ativa usa somente o checkpoint V5, treinado
com o recorte PPE v8 e quadros calibrados das câmeras da demonstração. Máscara
permanece fora do escopo do sistema.

## Executar no Windows

Na raiz do repositório:

```powershell
python -m venv ia/.venv
ia/.venv/Scripts/python.exe -m pip install -r backend/ia/requirements.txt
ia/.venv/Scripts/python.exe -c "import torch; print(torch.cuda.is_available())"
```

Analise um vídeo com o checkpoint final:

```powershell
ia/.venv/Scripts/python.exe backend/ia/inferencia/analisar_video.py "C:/videos/exemplo.mp4" `
  --pesos backend/ia/modelos/vigia_epi_v5_best.pt `
  --saida backend/ia/resultados/relatorio.json `
  --confianca 0.18 `
  --device 0
```

O relatório divide o vídeo em janelas de 10 segundos. Uma ausência precisa
aparecer em pelo menos dois quadros da janela; sinais repetidos são consolidados.

## Modelo final V5

- Arquitetura: YOLO26s.
- Dataset base: 4.000/800/800 imagens do PPE Combined Model v8.
- Calibração: 181 quadros de seis gravações CFTV, repetidos apenas no treino.
- Dataset combinado: 4.888 treino, 817 validação e 816 teste.
- Treinamento: 20 épocas, resolução 640, lote 16, RTX 4050.
- Checkpoint: `backend/ia/modelos/vigia_epi_v5_best.pt`.
- SHA-256: `30056015CB4FC8E94AB8D9FCA135C98CACD58F983C8616C675A896E80E585937`.

Resultado no split de teste:

| Classe | Precisão | Recall | mAP50 | mAP50-95 |
|---|---:|---:|---:|---:|
| máscara | 0,394 | 0,520 | 0,311 | 0,222 |
| óculos | 0,796 | 0,991 | 0,960 | 0,534 |
| colete | 0,640 | 0,643 | 0,658 | 0,453 |
| luva | 0,874 | 0,877 | 0,929 | 0,494 |
| sem máscara | 0,521 | 0,605 | 0,630 | 0,381 |
| sem óculos | 0,858 | 0,945 | 0,954 | 0,594 |
| sem colete | 0,304 | 0,281 | 0,292 | 0,224 |
| sem luva | 0,877 | 0,850 | 0,917 | 0,498 |
| pessoa | 0,927 | 0,906 | 0,981 | 0,808 |
| sem capacete | 0,939 | 1,000 | 1,000 | 0,915 |
| **geral** | **0,713** | **0,762** | **0,763** | **0,512** |

Nos seis vídeos completos de 06/12/2026, a V5 reconheceu exatamente as seis
combinações esperadas, sem classes extras. Os quadros de calibração vieram dessas
mesmas gravações; esse teste comprova adequação à apresentação, não generalização
para qualquer câmera ou ambiente.

## Reproduzir o treinamento

Extraia o dataset Personal Protective Equipment – Combined Model v8 em
`backend/ia/dados/original_v8` e execute:

```powershell
ia/.venv/Scripts/python.exe backend/ia/treinamento/preparar.py `
  --origem backend/ia/dados/original_v8 `
  --destino backend/ia/dados/recorte_v5_base `
  --treino 4000 --validacao 800 --teste 800 --seed 126

ia/.venv/Scripts/python.exe backend/ia/treinamento/preparar_v5.py

ia/.venv/Scripts/python.exe backend/ia/treinamento/treinar.py `
  --dados backend/ia/dados/dataset_v5/data.yaml `
  --modelo yolo26s.pt `
  --epochs 20 --imgsz 640 --batch 16 --device 0 --workers 4 `
  --seed 126 --name treino_v5_final --patience 6 `
  --optimizer auto --cache disk --project backend/ia/resultados
```

A aplicação e o container utilizam exclusivamente a V5. Datasets, vídeos e
resultados de treino permanecem fora do Git.
