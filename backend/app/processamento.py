import logging
from os import environ
from pathlib import Path
import subprocess
from threading import Event, Thread

from sqlmodel import Session, select

from .banco import agora, concluir
from .configuracao import Config, RAIZ
from .modelos import Analise, EstadoAnalise, Relatorio
from .notificacoes import enviar_proxima

logger = logging.getLogger(__name__)


def inferir(config: Config, video: Path, saida: Path):
    yolo_config = config.dados / "ultralytics"
    yolo_config.mkdir(exist_ok=True)
    saida.unlink(missing_ok=True)
    try:
        if not config.script.is_file() or not config.pesos.is_file():
            raise FileNotFoundError("Script da IA ou checkpoint V2 ausente")
        ambiente = dict(environ, YOLO_CONFIG_DIR=str(yolo_config),
                        PYTHONDONTWRITEBYTECODE="1", YOLO_AUTOINSTALL="false")
        comando = [
            config.python, str(config.script), str(video), "--pesos", str(config.pesos),
            "--saida", str(saida), "--device", config.device,
        ]
        if config.biometria:
            ambiente["VIGIA_BIOMETRIA_CHAVE"] = config.biometria.chave
            comando.extend([
                "--banco-biometrico", str(config.dados / "vigia.sqlite"),
                "--modelo-facial", config.biometria.modelo,
                "--limiar-facial", str(config.biometria.limiar),
                "--margem-facial", str(config.biometria.margem),
            ])
        subprocess.run(
            comando,
            cwd=RAIZ, env=ambiente, check=True, capture_output=True, timeout=config.tempo_inferencia,
        )
        if saida.stat().st_size > 8 * 1024 * 1024:
            raise ValueError("Relatório excede 8 MiB")
        return Relatorio.model_validate_json(saida.read_bytes())
    finally:
        saida.unlink(missing_ok=True)


class Processador:
    def __init__(self, engine, config, analisar):
        self.engine, self.config, self.analisar = engine, config, analisar
        self.sinal = Event()
        self.encerrar = Event()
        self.thread = Thread(target=self._rodar, name="vigia-inferencia", daemon=True)

    def iniciar(self):
        self.thread.start()
        self.acordar()

    def acordar(self):
        self.sinal.set()

    def parar(self):
        self.encerrar.set()
        self.acordar()
        self.thread.join()

    def _rodar(self):
        while not self.encerrar.is_set():
            self.sinal.wait(timeout=1)
            self.sinal.clear()
            while not self.encerrar.is_set():
                try:
                    processou = self._processar_proxima()
                    notificou = self.config.email is not None and not self.encerrar.is_set() and enviar_proxima(
                        self.engine, self.config.dados, self.config.email
                    )
                    if not (processou or notificou):
                        break
                except Exception:
                    logger.exception("Erro na fila de inferência")
                    break

    def _processar_proxima(self):
        with Session(self.engine) as db:
            item = db.exec(
                select(Analise).where(Analise.status == EstadoAnalise.pendente.value)
                .order_by(Analise.criado_em, Analise.id).limit(1)
            ).first()
            if item is None:
                return False
            identificador = item.id
            video = self.config.dados / "videos" / (identificador + item.extensao)
            saida = self.config.dados / (identificador + ".json")
            item.status = EstadoAnalise.processando.value
            item.atualizado_em = agora()
            db.commit()

        try:
            valor = self.analisar(self.config, video, saida)
            relatorio = Relatorio.model_validate(valor)
            with Session(self.engine) as db:
                concluir(db, db.get(Analise, identificador), relatorio,
                         notificar=self.config.email is not None)
        except Exception as erro:
            logger.exception("Falha na análise %s", identificador)
            if isinstance(erro, subprocess.CalledProcessError) and erro.stderr:
                logger.error("Saída do processo Python: %s", erro.stderr[-1600:].decode(errors="replace"))
            with Session(self.engine) as db:
                item = db.get(Analise, identificador)
                item.status = EstadoAnalise.falhou.value
                item.erro = "Falha ao analisar o vídeo. Verifique o formato ou consulte os logs."
                item.atualizado_em = agora()
                db.commit()
        return True
