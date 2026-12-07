from dataclasses import replace
from uuid import uuid4
from threading import Event
from time import monotonic, sleep
from urllib.parse import quote

from fastapi.testclient import TestClient
from sqlmodel import Session

from app.banco import abrir_banco
from app.configuracao import Config
from app.main import criar_app
from app.modelos import Analise, PapelAcesso, SessaoAcesso, Trabalhador
from app.usuarios import hash_token


def config_teste(tmp_path):
    return replace(Config.ambiente(), dados=tmp_path, limite_bytes=16, limite_fila=1)


def previsao(_config, video, _saida):
    assert video.read_bytes() == b"video"
    return {
        "video": video.name, "duracao_segundos": 11, "janelas_com_sinal_por_classe": {"sem_luva": 1},
        "janelas": [
            {"inicio_segundos": 0, "fim_segundos": 10, "quadros_analisados": 20,
             "possiveis_ausencias": [{"classe": "sem_luva", "quadros_com_sinal": 2,
                                     "confianca": 0.9, "instante_segundos": 2, "caixa_xyxy": [1, 2, 20, 22]}]},
            {"inicio_segundos": 10, "fim_segundos": 11, "quadros_analisados": 2,
             "possiveis_ausencias": []},
        ],
    }


def autenticar(cliente):
    token = f"teste-{uuid4()}"
    with Session(cliente.app.state.engine) as banco:
        usuario = Trabalhador(
            id=str(uuid4()), nome="Admin Teste", email=f"{uuid4()}@example.com",
            embeddings="", consentimento_em="2026-01-01T00:00:00.000Z",
            criado_em="2026-01-01T00:00:00.000Z", ativo=True, acesso_sistema=True,
            papel=PapelAcesso.administrador.value,
        )
        banco.add(usuario)
        banco.commit()
        banco.add(SessaoAcesso(
            token_hash=hash_token(token), trabalhador_id=usuario.id,
            criado_em="2026-01-01T00:00:00.000Z", expira_em="2099-01-01T00:00:00.000Z",
        ))
        banco.commit()
    cliente.headers.update({"Authorization": f"Bearer {token}"})


def esperar(cliente, caminho, status):
    limite = monotonic() + 5
    while monotonic() < limite:
        resposta = cliente.get(caminho)
        if resposta.status_code == 200 and resposta.json()["status"] == status:
            return resposta.json()
        sleep(0.025)
    raise AssertionError(resposta.text)


def test_relatorio_fila_painel_revisao_e_persistencia(tmp_path):
    config = config_teste(tmp_path)
    iniciar = Event()

    def analisar(*args):
        assert iniciar.wait(timeout=5)
        return previsao(*args)

    with TestClient(criar_app(config, analisar)) as cliente:
        autenticar(cliente)
        parametros = {"nome": "Inspeção da linha 1", "arquivo": "gravacao.mp4", "setor": "Produção",
                      "local": "Linha 1", "gravado_em": "2026-11-20"}

        def enviar(conteudo, tipo):
            return cliente.post("/api/analises", params=parametros, content=conteudo,
                                headers={"content-type": tipo})

        try:
            assert cliente.get("/api/saude").json() == {"status": "ok"}
            assert cliente.get("/openapi.json").status_code == 200
            assert enviar(b"x", "text/plain").status_code == 415
            assert enviar(b"x" * 17, "video/mp4").status_code == 413
            assert enviar(b"", "video/mp4").status_code == 400
            assert list((tmp_path / "videos").iterdir()) == []
            resposta = enviar(b"video", "video/mp4")
            assert resposta.status_code == 202, resposta.text
            caminho = resposta.headers["location"]
            esperar(cliente, caminho, "processando")
            assert enviar(b"video", "video/mp4").status_code == 429
            assert cliente.get(f"{caminho}/relatorio").status_code == 409
            assert cliente.delete(caminho).status_code == 409
        finally:
            iniciar.set()
        esperar(cliente, caminho, "concluida")
        relatorio = cliente.get(f"{caminho}/relatorio?baixar=1")
        assert relatorio.status_code == 200, relatorio.text
        assert relatorio.headers["content-disposition"].startswith("attachment")
        assert relatorio.json()["relatorio"]["video"] == "gravacao.mp4"
        video = cliente.get(f"{caminho}/arquivo")
        assert video.status_code == 200 and video.content == b"video"
        assert "gravacao.mp4" in video.headers["content-disposition"]
        assert cliente.get("/api/analises").json()["total"] == 1

        sinais = cliente.get("/api/ocorrencias?classe=sem_luva").json()
        assert sinais["total"] == 1
        assert cliente.get("/api/ocorrencias?nome=linha%201").json()["total"] == 1
        assert cliente.get("/api/ocorrencias?nome=inexistente").json()["total"] == 0
        id_sinal = quote(sinais["itens"][0]["id"], safe="")
        detalhe = f"/api/ocorrencias/{id_sinal}"
        assert cliente.get(detalhe).json()["setor"] == "Produção"
        novembro = "/api/indicadores?inicio=2026-11-01&fim=2026-11-30"
        assert cliente.get(novembro).json()["por_dia"] == [{"chave": "2026-11-20", "total": 1}]
        assert cliente.get("/api/indicadores?fim=2026-11-19").json()["total_de_sinais"] == 0
        assert cliente.patch(detalhe, json={"status": "falso_positivo"}).status_code == 422
        assert cliente.patch(detalhe, json={
            "status": "falso_positivo", "observacao": "Mão fora de foco",
        }).status_code == 200
        assert cliente.get(novembro).json()["total_de_sinais"] == 0

    with TestClient(criar_app(config, analisar)) as cliente:
        autenticar(cliente)
        assert cliente.get(detalhe).json()["status"] == "falso_positivo"
        assert cliente.patch(caminho, json={}).status_code == 422
        atualizada = cliente.patch(caminho, json={
            "nome": "Inspeção do laboratório", "arquivo": "demonstracao.mp4", "setor": "Laboratório",
            "local": "Bancada 2", "gravado_em": "2026-11-21",
        })
        assert atualizada.status_code == 200, atualizada.text
        assert atualizada.json()["arquivo"] == "demonstracao.mp4"
        assert atualizada.json()["setor"] == "Laboratório"
        assert atualizada.json()["gravado_em"] == "2026-11-21"
        assert cliente.delete(caminho).status_code == 204
        assert cliente.get(caminho).status_code == 404
        assert cliente.get(detalhe).status_code == 404
        assert cliente.get(f"{caminho}/arquivo").status_code == 404


def test_recupera_analise_interrompida(tmp_path):
    config = config_teste(tmp_path)
    engine = abrir_banco(tmp_path / "vigia.sqlite")
    identificador = "dc2fd28c-e946-482e-957a-7480746c5b4f"
    with Session(engine) as banco:
        banco.add(Analise(id=identificador, arquivo="gravacao.mp4", extensao=".mp4", setor="QA", local="Teste",
                          status="processando", criado_em="2026-11-20", atualizado_em="2026-11-20"))
        banco.commit()
    engine.dispose()
    (tmp_path / "videos").mkdir()
    (tmp_path / "videos" / f"{identificador}.mp4").write_bytes(b"video")
    with TestClient(criar_app(config, previsao)) as cliente:
        autenticar(cliente)
        esperar(cliente, f"/api/analises/{identificador}", "concluida")
