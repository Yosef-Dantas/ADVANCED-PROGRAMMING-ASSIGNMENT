"""Extração e proteção local de referências faciais."""

from email.headerregistry import Address
from io import BytesIO
import json
from math import isfinite
from os import getenv
from pathlib import Path
from threading import Lock


class ErroBiometria(ValueError):
    pass


def normalizar_email(valor: str) -> str:
    try:
        endereco = Address(addr_spec=valor.strip())
    except ValueError:
        raise ErroBiometria("E-mail inválido.") from None
    if not endereco.username or not endereco.domain:
        raise ErroBiometria("E-mail inválido.")
    return endereco.addr_spec.casefold()


class CofreBiometrico:
    def __init__(self, chave: str):
        try:
            from cryptography.fernet import Fernet

            self._fernet = Fernet(chave.encode("ascii"))
        except (ImportError, ValueError) as erro:
            raise RuntimeError("VIGIA_BIOMETRIA_CHAVE inválida ou cryptography ausente.") from erro

    def cifrar(self, vetores: list[list[float]]) -> str:
        vetores = self._validar(vetores)
        dados = json.dumps(vetores, separators=(",", ":")).encode()
        return self._fernet.encrypt(dados).decode("ascii")

    def decifrar(self, token: str) -> list[list[float]]:
        try:
            dados = json.loads(self._fernet.decrypt(token.encode("ascii")))
        except Exception as erro:
            raise RuntimeError("Referência biométrica corrompida ou chave incorreta.") from erro
        return self._validar(dados)

    @staticmethod
    def _validar(vetores):
        if not isinstance(vetores, list):
            raise ErroBiometria("Vetores faciais inválidos.")
        # O primeiro administrador pode usar apenas senha até cadastrar suas fotos.
        if not vetores:
            return []
        dimensao = None
        saida = []
        for vetor in vetores:
            if not isinstance(vetor, list) or not vetor:
                raise ErroBiometria("Vetor facial inválido.")
            convertido = [float(valor) for valor in vetor]
            if not all(isfinite(valor) for valor in convertido):
                raise ErroBiometria("Vetor facial contém valor inválido.")
            dimensao = dimensao or len(convertido)
            if len(convertido) != dimensao:
                raise ErroBiometria("Vetores faciais com dimensões diferentes.")
            saida.append(convertido)
        return saida


class ReconhecedorFacial:
    """Adaptador lazy do InsightFace; não armazena as imagens recebidas."""

    def __init__(self, modelo="buffalo_l", device="cpu"):
        self.modelo = modelo
        self.device = device
        self._app = None
        self._lock = Lock()

    def _carregar(self):
        if self._app is not None:
            return self._app
        with self._lock:
            if self._app is None:
                try:
                    from insightface.app import FaceAnalysis
                    import onnxruntime as ort
                except ImportError as erro:
                    raise RuntimeError(
                        "Instale backend/requirements-biometria.txt para usar reconhecimento facial."
                    ) from erro
                disponiveis = ort.get_available_providers()
                providers = (["CUDAExecutionProvider", "CPUExecutionProvider"]
                             if self.device == "0" and "CUDAExecutionProvider" in disponiveis
                             else ["CPUExecutionProvider"])
                raiz = Path(getenv("VIGIA_FACE_HOME", "~/.insightface")).expanduser()
                app = FaceAnalysis(name=self.modelo, root=str(raiz), providers=providers)
                app.prepare(ctx_id=0 if self.device == "0" else -1, det_size=(640, 640))
                self._app = app
        return self._app

    @staticmethod
    def _imagem(conteudo: bytes):
        try:
            import numpy as np
            from PIL import Image, UnidentifiedImageError

            with Image.open(BytesIO(conteudo)) as imagem:
                imagem.load()
                if imagem.width < 160 or imagem.height < 160:
                    raise ErroBiometria("A foto deve ter pelo menos 160 × 160 pixels.")
                if imagem.width * imagem.height > 25_000_000:
                    raise ErroBiometria("A foto excede 25 megapixels.")
                rgb = np.asarray(imagem.convert("RGB"))
            return rgb[:, :, ::-1].copy()
        except UnidentifiedImageError:
            raise ErroBiometria("Arquivo de imagem inválido.") from None

    def observar(self, imagem_bgr, confianca_minima=0.70, tamanho_minimo=60):
        rostos = []
        for rosto in self._carregar().get(imagem_bgr):
            caixa = [float(valor) for valor in rosto.bbox]
            largura, altura = caixa[2] - caixa[0], caixa[3] - caixa[1]
            if (float(rosto.det_score) < confianca_minima
                    or min(largura, altura) < tamanho_minimo):
                continue
            vetor = [float(valor) for valor in rosto.normed_embedding]
            rostos.append({"caixa": caixa, "embedding": vetor,
                           "confianca_deteccao": float(rosto.det_score)})
        return rostos

    def observar_video(self, imagem_bgr):
        """Aceita rostos menores de CFTV sem relaxar as regras do login."""
        return self.observar(imagem_bgr, confianca_minima=0.65, tamanho_minimo=32)

    def extrair_referencia(self, conteudo: bytes) -> list[float]:
        rostos = self.observar(self._imagem(conteudo))
        if not rostos:
            raise ErroBiometria("Nenhum rosto nítido foi encontrado na foto.")
        if len(rostos) != 1:
            raise ErroBiometria("Cada foto deve conter exatamente um rosto.")
        return rostos[0]["embedding"]

    def extrair_autenticacao(self, conteudo: bytes) -> list[float]:
        imagem = self._imagem(conteudo)
        rostos = self.observar(imagem)
        if not rostos:
            raise ErroBiometria("Nenhum rosto nítido foi encontrado. Aproxime-se da câmera.")
        if len(rostos) != 1:
            raise ErroBiometria("Mantenha apenas um rosto diante da câmera.")

        caixa = rostos[0]["caixa"]
        largura_rosto = caixa[2] - caixa[0]
        altura_rosto = caixa[3] - caixa[1]
        altura_imagem, largura_imagem = imagem.shape[:2]
        ocupacao = min(largura_rosto / largura_imagem, altura_rosto / altura_imagem)
        if ocupacao < 0.30:
            raise ErroBiometria("Aproxime o rosto da câmera para continuar.")
        return rostos[0]["embedding"]


def referencias_consistentes(vetores: list[list[float]], minimo=0.30):
    import numpy as np

    matriz = np.asarray(vetores, dtype=np.float32)
    matriz /= np.linalg.norm(matriz, axis=1, keepdims=True).clip(min=1e-8)
    centro = matriz.mean(axis=0)
    centro /= max(float(np.linalg.norm(centro)), 1e-8)
    similares = matriz @ centro
    if float(similares.min()) < minimo:
        raise ErroBiometria("As fotos parecem pertencer a pessoas diferentes.")


def identificar(vetor, galeria, limiar=0.48, margem=0.05):
    """Retorna a pessoa somente quando o melhor resultado é forte e não ambíguo."""
    import numpy as np

    consulta = np.asarray(vetor, dtype=np.float32)
    consulta /= max(float(np.linalg.norm(consulta)), 1e-8)
    resultados = []
    for pessoa in galeria:
        referencias = np.asarray(pessoa["embeddings"], dtype=np.float32)
        if referencias.size == 0:
            continue
        referencias /= np.linalg.norm(referencias, axis=1, keepdims=True).clip(min=1e-8)
        resultados.append((float((referencias @ consulta).max()), pessoa))
    resultados.sort(key=lambda item: item[0], reverse=True)
    if not resultados or resultados[0][0] < limiar:
        return None
    segundo = resultados[1][0] if len(resultados) > 1 else -1.0
    if resultados[0][0] - segundo < margem:
        return None
    return {**resultados[0][1], "similaridade": resultados[0][0]}
