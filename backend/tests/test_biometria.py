from dataclasses import replace

from cryptography.fernet import Fernet
from fastapi.testclient import TestClient
from sqlmodel import Session, select

from app.biometria import CofreBiometrico
from app.configuracao import Config, ConfigBiometria
from app.main import criar_app
from app.modelos import Trabalhador


class ReconhecedorFalso:
    def extrair_referencia(self, conteudo):
        assert conteudo.startswith(b"foto")
        return [1.0, 0.0, 0.0, 0.0]

    def extrair_autenticacao(self, conteudo):
        return self.extrair_referencia(conteudo)


def config_biometria(tmp_path):
    chave = Fernet.generate_key().decode()
    config = replace(
        Config.ambiente(), dados=tmp_path,
        biometria=ConfigBiometria(chave=chave, modelo="teste"),
    )
    return config, chave


def arquivos(quantidade=3):
    return [
        ("fotos", (f"foto-{indice}.jpg", f"foto-{indice}".encode(), "image/jpeg"))
        for indice in range(quantidade)
    ]


def configurar_admin(cliente):
    resposta = cliente.post("/api/autenticacao/configuracao-inicial", json={
        "nome": "Administrador", "email": "admin@example.com", "senha": "senha-segura",
    })
    assert resposta.status_code == 201, resposta.text
    cabecalho = {"Authorization": f"Bearer {resposta.json()['token']}"}
    cliente.headers.update(cabecalho)
    return cabecalho


def test_cadastro_cifra_lista_e_exclui_sem_salvar_fotos(tmp_path):
    config, chave = config_biometria(tmp_path)
    with TestClient(criar_app(config, reconhecedor=ReconhecedorFalso())) as cliente:
        configurar_admin(cliente)
        admin = cliente.get("/api/autenticacao/eu").json()
        assert cliente.patch(
            f"/api/trabalhadores/{admin['id']}", json={"ativo": False},
        ).status_code == 400
        assert cliente.delete(f"/api/trabalhadores/{admin['id']}").status_code == 400
        dados = {"nome": "Ana Silva", "email": "ANA@example.com", "consentimento": "true",
                 "acesso_sistema": "true", "papel": "operador", "senha": "senha-da-ana"}
        resposta = cliente.post("/api/trabalhadores", data=dados, files=arquivos())
        assert resposta.status_code == 201, resposta.text
        item = resposta.json()
        assert item["email"] == "ana@example.com" and item["referencias"] == 3
        assert resposta.headers["location"].endswith(item["id"])
        assert item["papel"] == "operador" and item["tem_senha"] is True
        assert item["id"] in {pessoa["id"] for pessoa in cliente.get("/api/trabalhadores").json()}
        assert cliente.post("/api/trabalhadores", data=dados, files=arquivos()).status_code == 409
        assert cliente.post(
            "/api/trabalhadores", data={**dados, "email": "outra@example.com"}, files=arquivos(2)
        ).status_code == 400
        assert cliente.patch(f"/api/trabalhadores/{item['id']}", json={}).status_code == 422
        atualizada = cliente.patch(f"/api/trabalhadores/{item['id']}", json={
            "nome": "Ana Souza", "email": "ana.souza@example.com",
            "ativo": True, "acesso_sistema": True,
        })
        assert atualizada.status_code == 200, atualizada.text
        assert atualizada.json()["nome"] == "Ana Souza"
        assert atualizada.json()["email"] == "ana.souza@example.com"
        assert atualizada.json()["ativo"] is True
        assert atualizada.json()["acesso_sistema"] is True

        novas = cliente.put(f"/api/trabalhadores/{item['id']}/fotos", files=arquivos())
        assert novas.status_code == 200 and novas.json()["referencias"] == 3
        senha = cliente.post("/api/autenticacao/senha", json={
            "email": "ana.souza@example.com", "senha": "senha-da-ana",
        })
        assert senha.status_code == 200 and senha.json()["trabalhador"]["id"] == item["id"]

        login = cliente.post(
            "/api/autenticacao/facial",
            files={"foto": ("atual.jpg", b"foto-atual", "image/jpeg")},
        )
        assert login.status_code == 200, login.text
        assert login.json()["expira_em"] == "9999-12-31T23:59:59.999Z"
        token = login.json()["token"]
        assert login.json()["token_type"] == "bearer"
        cabecalho = {"Authorization": f"Bearer {token}"}
        assert cliente.get("/api/autenticacao/eu", headers=cabecalho).json()["id"] == item["id"]
        assert len(cliente.get("/api/trabalhadores?acesso_sistema=true").json()) == 2
        cliente.patch(f"/api/trabalhadores/{item['id']}", json={"acesso_sistema": False})
        assert cliente.get("/api/autenticacao/eu", headers=cabecalho).status_code == 401
        assert len(cliente.get("/api/trabalhadores?acesso_sistema=true").json()) == 1
        cliente.patch(f"/api/trabalhadores/{item['id']}", json={"acesso_sistema": True})
        login = cliente.post(
            "/api/autenticacao/facial",
            files={"foto": ("atual.jpg", b"foto-atual", "image/jpeg")},
        )
        cabecalho = {"Authorization": f"Bearer {login.json()['token']}"}
        assert cliente.post("/api/autenticacao/sair", headers=cabecalho).status_code == 204
        assert cliente.get("/api/autenticacao/eu", headers=cabecalho).status_code == 401

        with Session(cliente.app.state.engine) as db:
            interno = db.exec(select(Trabalhador).where(
                Trabalhador.email == "ana.souza@example.com",
            )).one()
            assert "1.0" not in interno.embeddings
            assert len(CofreBiometrico(chave).decifrar(interno.embeddings)) == 3
        assert not list(tmp_path.rglob("*.jpg"))
        assert cliente.delete(f"/api/trabalhadores/{item['id']}").status_code == 204
        assert len(cliente.get("/api/trabalhadores").json()) == 1


def test_biometria_exige_configuracao_e_consentimento(tmp_path):
    config = replace(Config.ambiente(), dados=tmp_path, biometria=None)
    with TestClient(criar_app(config, reconhecedor=ReconhecedorFalso())) as cliente:
        assert cliente.get("/api/trabalhadores").status_code == 401
        assert cliente.post("/api/autenticacao/configuracao-inicial", json={
            "nome": "Admin", "email": "admin@example.com", "senha": "senha-segura",
        }).status_code == 503

    config, _ = config_biometria(tmp_path / "ativo")
    with TestClient(criar_app(config, reconhecedor=ReconhecedorFalso())) as cliente:
        configurar_admin(cliente)
        resposta = cliente.post(
            "/api/trabalhadores",
            data={"nome": "Ana", "email": "ana@example.com", "consentimento": "false"},
            files=arquivos(),
        )
        assert resposta.status_code == 400
