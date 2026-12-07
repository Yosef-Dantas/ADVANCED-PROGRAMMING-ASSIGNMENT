from dataclasses import dataclass
from os import getenv, name
from pathlib import Path
import sys


RAIZ = Path(__file__).resolve().parents[2]


@dataclass(frozen=True)
class ConfigEmail:
    host: str
    porta: int
    remetente: str
    destinatarios: Path
    usuario: str | None = None
    senha: str | None = None

    @classmethod
    def ambiente(cls):
        host = getenv("MAILER_HOST")
        if not host:
            return None
        usuario, senha = getenv("MAILER_USER"), getenv("MAILER_PASSWORD")
        if bool(usuario) != bool(senha):
            raise ValueError("Configure MAILER_USER e MAILER_PASSWORD juntos.")
        remetente = getenv("MAILER_FROM")
        if not remetente:
            raise ValueError("Configure MAILER_FROM.")
        return cls(host, int(getenv("MAILER_PORT", "465")), remetente,
                   Path(getenv("VIGIA_EMAIL_SETORES", str(RAIZ / "backend/emails_setores.txt"))),
                   usuario, senha)


@dataclass(frozen=True)
class ConfigBiometria:
    chave: str
    modelo: str = "buffalo_l"
    limiar: float = 0.48
    margem: float = 0.05
    limiar_video: float = 0.42

    @classmethod
    def ambiente(cls):
        chave = getenv("VIGIA_BIOMETRIA_CHAVE")
        if not chave:
            return None
        limiar = float(getenv("VIGIA_FACE_LIMIAR", "0.48"))
        margem = float(getenv("VIGIA_FACE_MARGEM", "0.05"))
        limiar_video = float(getenv("VIGIA_FACE_VIDEO_LIMIAR", "0.42"))
        if (not 0 < limiar <= 1 or not 0 < limiar_video <= 1
                or not 0 <= margem < 1):
            raise ValueError("Configure limites faciais entre 0 e 1.")
        return cls(
            chave, getenv("VIGIA_FACE_MODELO", "buffalo_l"), limiar, margem,
            limiar_video,
        )


@dataclass(frozen=True)
class Config:
    dados: Path
    python: str
    script: Path
    pesos: Path
    pesos_auxiliar: Path | None = None
    device: str = "cpu"
    origem: str | None = None
    limite_bytes: int = 150 * 1024 * 1024
    limite_fila: int = 8
    tempo_inferencia: int = 20 * 60
    email: ConfigEmail | None = None
    biometria: ConfigBiometria | None = None

    @classmethod
    def ambiente(cls):
        venv = RAIZ / "ia" / ".venv" / ("Scripts/python.exe" if name == "nt" else "bin/python")
        pesos_auxiliar = getenv("VIGIA_PESOS_AUXILIAR")
        return cls(
            dados=Path(getenv("VIGIA_DADOS", str(RAIZ / "backend/dados"))).resolve(),
            python=getenv("VIGIA_PYTHON", str(venv) if venv.is_file() else sys.executable),
            script=Path(getenv(
                "VIGIA_SCRIPT", str(RAIZ / "backend/ia/inferencia/analisar_video.py"),
            )).resolve(),
            pesos=Path(getenv(
                "VIGIA_PESOS", str(RAIZ / "backend/ia/modelos/vigia_epi_v5_best.pt"),
            )).resolve(),
            pesos_auxiliar=Path(pesos_auxiliar).resolve() if pesos_auxiliar else None,
            device=getenv("VIGIA_DEVICE", "cpu"),
            origem=getenv("VIGIA_ORIGEM"),
            email=ConfigEmail.ambiente(),
            biometria=ConfigBiometria.ambiente(),
        )
