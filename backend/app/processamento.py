import logging
from os import environ, pathsep
from pathlib import Path
import subprocess
from threading import Event, Lock, Thread

from sqlmodel import Session, select

from .banco import agora, concluir
from .configuracao import Config, RAIZ
from .evidencias import salvar_evidencias
from .modelos import Analise, EstadoAnalise, Relatorio
from .notificacoes import enviar_proxima

logger = logging.getLogger(__name__)
_modelos = {}
_modelos_lock = Lock()


def explicar_detalhe_ia(detalhe):
    detalhe = detalhe.removeprefix("Erro:").removeprefix("Error:").strip()
    normalizado = detalhe.casefold()
    if "out of memory" in normalizado or "memória" in normalizado and "gpu" in normalizado:
        return "A memória da GPU foi insuficiente. Reduza a resolução ou processe um vídeo menor."
    if "checkpoint sem as classes" in normalizado or "modelo auxiliar" in normalizado:
        return "Os modelos configurados não contêm todas as classes de EPI exigidas pela análise."
    if ("faixa de vídeo" in normalizado or "quadros decodificáveis" in normalizado
            or "ffmpeg" in normalizado):
        return "O arquivo não pôde ser decodificado como vídeo. Verifique a integridade e o formato."
    if "timestamp" in normalizado:
        return "A linha temporal do vídeo é inválida. Converta o arquivo e tente novamente."
    return f"O processamento foi interrompido. Motivo informado: {detalhe[:420]}"


def explicar_falha(erro):
    if isinstance(erro, subprocess.TimeoutExpired):
        return "A análise excedeu o tempo limite configurado. Verifique a duração ou resolução do vídeo."
    if isinstance(erro, subprocess.CalledProcessError):
        stderr = (erro.stderr or b"").decode(errors="replace").strip()
        linhas = [linha.strip() for linha in stderr.splitlines() if linha.strip()]
        detalhe = linhas[-1] if linhas else f"O processo terminou com código {erro.returncode}."
        return explicar_detalhe_ia(detalhe)
    if isinstance(erro, FileNotFoundError):
        return ("A análise não foi iniciada porque um arquivo necessário não foi localizado. "
                "Verifique a configuração dos modelos e do script de IA.")
    detalhe = str(erro).strip() or erro.__class__.__name__
    return explicar_detalhe_ia(detalhe)


def _inferir_subprocesso(config: Config, video: Path, saida: Path):
    yolo_config = config.dados / "ultralytics"
    yolo_config.mkdir(exist_ok=True)
    saida.unlink(missing_ok=True)
    try:
        if (not config.script.is_file() or not config.pesos.is_file()
                or config.pesos_auxiliar and not config.pesos_auxiliar.is_file()):
            raise FileNotFoundError("Script da IA ou checkpoint configurado ausente")
        ambiente = dict(environ, YOLO_CONFIG_DIR=str(yolo_config),
                        PYTHONDONTWRITEBYTECODE="1", YOLO_AUTOINSTALL="false")
        pythonpath = str(RAIZ / "backend")
        if ambiente.get("PYTHONPATH"):
            pythonpath += pathsep + ambiente["PYTHONPATH"]
        ambiente["PYTHONPATH"] = pythonpath
        comando = [
            config.python, str(config.script), str(video), "--pesos", str(config.pesos),
            "--saida", str(saida), "--device", config.device,
        ]
        if config.pesos_auxiliar:
            comando.extend(["--pesos-auxiliar", str(config.pesos_auxiliar)])
        if config.biometria:
            ambiente["VIGIA_BIOMETRIA_CHAVE"] = config.biometria.chave
            comando.extend([
                "--banco-biometrico", str(config.dados / "vigia.sqlite"),
                "--modelo-facial", config.biometria.modelo,
                "--limiar-facial", str(config.biometria.limiar_video),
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


def _carregar_modelos(config: Config):
    """Mantém os checkpoints em memória entre vídeos da fila local."""
    chave = (str(config.pesos), str(config.pesos_auxiliar), config.device)
    with _modelos_lock:
        if chave in _modelos:
            return _modelos[chave]

        from ultralytics import YOLO
        from ia.inferencia import analisar_video as motor

        principal = YOLO(str(config.pesos))
        auxiliar = YOLO(str(config.pesos_auxiliar)) if config.pesos_auxiliar else None
        if auxiliar:
            rotulos = set(auxiliar.names.values())
            rotulos_abertos = {*motor.ROTULOS_AUXILIARES, *motor.ROTULOS_PRESENTES}
            if not motor.AUSENCIAS.issubset(rotulos) and not rotulos_abertos.issubset(rotulos):
                auxiliar.set_classes([
                    *motor.ROTULOS_AUXILIARES, *motor.ROTULOS_PRESENTES,
                ])
        _modelos[chave] = motor, principal, auxiliar
        return _modelos[chave]


def inferir(config: Config, video: Path, saida: Path, reconhecedor=None):
    """Executa no processo da API para eliminar o recarregamento por vídeo."""
    script_padrao = RAIZ / "backend/ia/inferencia/analisar_video.py"
    if config.script != script_padrao.resolve():
        return _inferir_subprocesso(config, video, saida)
    if (not config.pesos.is_file()
            or config.pesos_auxiliar and not config.pesos_auxiliar.is_file()):
        raise FileNotFoundError("Checkpoint configurado ausente")

    yolo_config = config.dados / "ultralytics"
    yolo_config.mkdir(exist_ok=True)
    environ.setdefault("YOLO_CONFIG_DIR", str(yolo_config))
    environ.setdefault("YOLO_AUTOINSTALL", "false")
    saida.unlink(missing_ok=True)

    motor, principal, auxiliar = _carregar_modelos(config)
    galeria = []
    if config.biometria:
        reconhecedor, galeria = motor.carregar_biometria(
            config.dados / "vigia.sqlite", config.biometria.chave,
            config.biometria.modelo, config.device, reconhecedor,
        )
    return Relatorio.model_validate(motor.analisar(
        video, principal, 1, 0.18, config.device, reconhecedor, galeria,
        config.biometria.limiar_video if config.biometria else 0.48,
        config.biometria.margem if config.biometria else 0.05,
        auxiliar, 0.12,
    ))


class Processador:
    def __init__(self, engine, config, analisar, reconhecedor=None):
        self.engine, self.config, self.analisar = engine, config, analisar
        self.reconhecedor = reconhecedor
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
        if self.analisar is inferir:
            try:
                _carregar_modelos(self.config)
            except Exception:
                # A falha continua sendo registrada formalmente quando um item
                # da fila for processado; o aquecimento não derruba a API.
                logger.exception("Não foi possível pré-carregar os modelos de inferência")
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
            valor = (
                self.analisar(self.config, video, saida, self.reconhecedor)
                if self.analisar is inferir
                else self.analisar(self.config, video, saida)
            )
            relatorio = Relatorio.model_validate(valor)
            try:
                evidencias = salvar_evidencias(
                    video, identificador, relatorio, self.config.dados,
                )
            except Exception:
                logger.exception("Falha ao gerar evidências da análise %s", identificador)
                evidencias = {}
            with Session(self.engine) as db:
                concluir(db, db.get(Analise, identificador), relatorio,
                         notificar=self.config.email is not None, evidencias=evidencias)
        except Exception as erro:
            logger.exception("Falha na análise %s", identificador)
            if isinstance(erro, subprocess.CalledProcessError) and erro.stderr:
                logger.error("Saída do processo Python: %s", erro.stderr[-1600:].decode(errors="replace"))
            with Session(self.engine) as db:
                item = db.get(Analise, identificador)
                item.status = EstadoAnalise.falhou.value
                item.erro = explicar_falha(erro)
                item.atualizado_em = agora()
                db.commit()
        return True
