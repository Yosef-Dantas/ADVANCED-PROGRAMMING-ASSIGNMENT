# IA do Vigia EPI

Detector de máscara, óculos, colete, luvas, ausências desses EPIs e pessoa.
A versão mantida no repositório é a V2, treinada com YOLO26s.

## Executar no Windows

Na raiz do repositório, instale as dependências caso o ambiente ainda não esteja
preparado:

```powershell
python -m venv ia/.venv
ia/.venv/Scripts/python.exe -m pip install -r ia/requirements.txt
```

Para usar a RTX 4050, o PyTorch do ambiente precisa ter suporte a CUDA. Verifique:

```powershell
ia/.venv/Scripts/python.exe -c "import torch; print(torch.cuda.is_available())"
```

Analise um vídeo local com o checkpoint final:

```powershell
ia/.venv/Scripts/python.exe backend/ia/inferencia/analisar_video.py "C:/videos/exemplo.mp4" `
  --pesos backend/ia/modelos/vigia_epi_v2_best.pt `
  --saida ia/resultados/relatorio.json `
  --confianca 0.40
```

O relatório divide o vídeo em janelas de 10 segundos e registra sinais
persistentes de `sem_mascara`, `sem_oculos`, `sem_colete` e `sem_luva`.

## Modelo final V2

- Arquitetura: YOLO26s
- Treinamento: 20 épocas, resolução 640, lote 16
- Teste: 1.865 imagens e 3.415 instâncias
- Precisão: 0,858
- Recall: 0,879
- mAP50: 0,905
- mAP50-95: 0,575
- SHA-256: `34FDD95ECC14348CF6A210115EF16EB0555807546784683620F500554DCC6440`

Checkpoint: `backend/ia/modelos/vigia_epi_v2_best.pt`.

Essas métricas são do conjunto de teste do dataset. Vídeos reais podem ter
resultados diferentes por iluminação, resolução, distância, oclusões e tipos de
EPI. Esta versão é adequada para a demonstração, mas não representa garantia de
desempenho em produção.

## Reproduzir o treinamento

Os scripts V2 foram preservados em `ia/treinamento/`. Para retreinar, baixe o
dataset Personal Protective Equipment – Combined Model v8, formato YOLOv8, em
`ia/dados/original` e execute:

```powershell
ia/.venv/Scripts/python.exe ia/treinamento/analisar_dataset.py
ia/.venv/Scripts/python.exe ia/treinamento/preparar_v2.py
ia/.venv/Scripts/python.exe ia/treinamento/treinar.py `
  --dados ia/dados/recorte_v2/data.yaml `
  --modelo yolo26s.pt `
  --epochs 20 --batch 16 --workers 4 --seed 84 `
  --patience 7 --optimizer auto --cache disk --name treino_v2
```

Datasets, vídeos, relatórios e novos resultados permanecem fora do Git.
