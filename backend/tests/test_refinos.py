from contextlib import closing
from sqlite3 import connect

import av
from PIL import Image
from pydantic import ValidationError
from sqlmodel import Session

from app.banco import abrir_banco, concluir
from app.configuracao import ConfigEmail
from app.evidencias import salvar_evidencias
from app.main import criar_app
from app.migracoes import REVISOES
from app.modelos import Analise, NotificacaoEmail, Relatorio, Revisao
from app.notificacoes import enviar_proxima
from app.indicadores import indicadores
from app.ocorrencias import ocorrencias, revisar


def test_openapi_e_validacao():
    schema = criar_app().openapi()
    for rota in ("analises", "ocorrencias", "indicadores"):
        resposta = schema["paths"][f"/api/{rota}"]["get"]["responses"]["200"]
        assert "$ref" in resposta["content"]["application/json"]["schema"]
    try:
        Revisao.model_validate({"status": "aberta", "desconhecido": True})
    except ValidationError as erro:
        assert erro.errors()[0]["type"] == "extra_forbidden"
    else:
        raise AssertionError("Campo desconhecido aceito.")


def test_migracao_preserva_dados(tmp_path):
    caminho = tmp_path / "vigia.sqlite"
    with closing(connect(caminho)) as db, db:
        for script in REVISOES[0]:
            db.execute(script)
        db.execute("""
            INSERT INTO analises
                (id, arquivo, extensao, setor, local, criado_em, atualizado_em, status)
            VALUES ('anterior', 'a.mp4', '.mp4', 'QA', 'Linha', '2026-11-28', '2026-11-28', 'pendente')
        """)
    for _ in range(2):
        engine = abrir_banco(caminho)
        try:
            with engine.connect() as db:
                assert db.exec_driver_sql("PRAGMA user_version").scalar_one() == len(REVISOES)
                assert db.exec_driver_sql("SELECT setor FROM analises").scalar_one() == "QA"
                assert db.exec_driver_sql("SELECT count(*) FROM notificacoes_email").scalar_one() == 0
        finally:
            engine.dispose()


def test_email_por_setor_anexa_jpeg_e_evitar_reenvio(tmp_path):
    videos = tmp_path / "videos"
    videos.mkdir()
    video = videos / "qa.mp4"
    with av.open(str(video), "w") as arquivo:
        fluxo = arquivo.add_stream("mpeg4", rate=2)
        fluxo.width, fluxo.height, fluxo.pix_fmt = 64, 48, "yuv420p"
        for _ in range(4):
            quadro = av.VideoFrame.from_image(Image.new("RGB", (64, 48), "white"))
            for pacote in fluxo.encode(quadro):
                arquivo.mux(pacote)
        for pacote in fluxo.encode():
            arquivo.mux(pacote)
    setores = tmp_path / "setores.txt"
    setores.write_text("Produção = qa@example.invalid\n", encoding="utf8")
    config = ConfigEmail("smtp.example.invalid", 465, "vigia@example.invalid", setores)
    engine = abrir_banco(tmp_path / "vigia.sqlite")
    try:
        with Session(engine) as db:
            item = Analise(id="qa", arquivo="qa.mp4", extensao=".mp4", setor="PRODUCAO",
                           local="Linha", criado_em="2026-11-28", atualizado_em="2026-11-28")
            db.add(item)
            db.commit()
            sinal = {"classe": "sem_luva", "quadros_com_sinal": 2, "confianca": .92,
                     "instante_segundos": .5, "caixa_xyxy": [5, 5, 25, 25],
                     "trabalhador_id": "ana", "trabalhador_nome": "Ana",
                     "trabalhador_email": "ana@example.invalid", "similaridade_facial": .81}
            relatorio = Relatorio.model_validate({
                "video": "qa.mp4", "duracao_segundos": 2,
                "janelas_com_sinal_por_classe": {"sem_luva": 1},
                "janelas": [{"inicio_segundos": 0, "fim_segundos": 2,
                             "quadros_analisados": 4, "possiveis_ausencias": [sinal]}],
            })
            evidencias = salvar_evidencias(video, item.id, relatorio, tmp_path)
            concluir(db, item, relatorio, notificar=True, evidencias=evidencias)
        mensagens = []

        def transporte(_, mensagem):
            mensagens.append(mensagem)

        assert enviar_proxima(engine, tmp_path, config, transporte)
        assert not enviar_proxima(engine, tmp_path, config, transporte)
        assert len(mensagens) == 2
        email, trabalhador = mensagens
        assert email["To"].addresses[0].addr_spec == "qa@example.invalid"
        assert trabalhador["To"].addresses[0].addr_spec == "ana@example.invalid"
        anexo_trabalhador, = trabalhador.iter_attachments()
        assert anexo_trabalhador.get_filename() == "evidencia-sem_luva.jpg"
        assert anexo_trabalhador.get_payload(decode=True).startswith(b"\xff\xd8")
        assert "Curiosus" in trabalhador["Subject"]
        anexo, = email.iter_attachments()
        assert anexo.get_filename() == "sem_luva.jpg"
        assert anexo.get_payload(decode=True).startswith(b"\xff\xd8")
        with Session(engine) as db:
            assert db.get(NotificacaoEmail, "qa").estado == "enviada"
            assert indicadores(db, [])["total_de_sinais"] == 1
            sinal = ocorrencias(db, [])["itens"][0]
            assert sinal.evidencia_url and next((tmp_path / "evidencias" / "qa").iterdir()).is_file()
            resposta = revisar(sinal.id, Revisao(status="falso_positivo", observacao="QA"), db)
            assert resposta.id == sinal.id and resposta.status.value == "falso_positivo"
            assert indicadores(db, [])["total_de_sinais"] == 0
    finally:
        engine.dispose()
