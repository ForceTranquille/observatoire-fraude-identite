import socket

from fraude import services


def test_kafka_absent_detecte_sans_attendre():
    # Un port libre sur la machine : personne n'écoute dessus.
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    assert services.kafka_disponible(f"127.0.0.1:{port}", delai=0.5) is False


def test_kafka_present_detecte():
    with socket.socket() as serveur:
        serveur.bind(("127.0.0.1", 0))
        serveur.listen()
        port = serveur.getsockname()[1]
        assert services.kafka_disponible(f"127.0.0.1:{port}") is True


def test_aws_sans_identifiants(monkeypatch, tmp_path):
    for nom in ("AWS_ACCESS_KEY_ID", "AWS_SECRET_ACCESS_KEY", "AWS_SESSION_TOKEN", "AWS_PROFILE"):
        monkeypatch.delenv(nom, raising=False)
    monkeypatch.setenv("AWS_SHARED_CREDENTIALS_FILE", str(tmp_path / "absent"))
    monkeypatch.setenv("AWS_CONFIG_FILE", str(tmp_path / "absent"))
    monkeypatch.setenv("AWS_EC2_METADATA_DISABLED", "true")
    arn, message = services.aws_identite()
    assert arn is None and "identifiant" in message


def test_scripts_aws_importables():
    for nom in ("envoyer_s3", "glue_catalogue", "athena_executer"):
        module = services.module_aws(nom)
        assert callable(module.executer)
    assert callable(services.module_aws("athena_executer").executer_tout)
