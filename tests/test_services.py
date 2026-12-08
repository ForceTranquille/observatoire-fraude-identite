import socket

from utils import mod_services as services


def test_kafka_absent_detecte_sans_attendre():
    # Un port libre sur la machine : personne n'écoute dessus.
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    assert services.kafka_disponible(f"127.0.0.1:{port}", delai=0.5) is False
    assert services.port_ouvert(f"127.0.0.1:{port}", delai=0.5) is False


def test_port_ouvert_mais_pas_kafka():
    """Un port qui accepte la connexion sans parler Kafka (Docker qui démarre) n'est pas un broker."""
    with socket.socket() as serveur:
        serveur.bind(("127.0.0.1", 0))
        serveur.listen()
        port = serveur.getsockname()[1]
        assert services.port_ouvert(f"127.0.0.1:{port}") is True
        assert services.kafka_disponible(f"127.0.0.1:{port}", delai=0.5) is False


def test_aws_sans_identifiants(monkeypatch, tmp_path):
    for nom in ("AWS_ACCESS_KEY_ID", "AWS_SECRET_ACCESS_KEY", "AWS_SESSION_TOKEN", "AWS_PROFILE"):
        monkeypatch.delenv(nom, raising=False)
    monkeypatch.setenv("AWS_SHARED_CREDENTIALS_FILE", str(tmp_path / "absent"))
    monkeypatch.setenv("AWS_CONFIG_FILE", str(tmp_path / "absent"))
    monkeypatch.setenv("AWS_EC2_METADATA_DISABLED", "true")
    arn, message = services.aws_identite()
    assert arn is None and "identifiant" in message


def test_scripts_aws_importables():
    for nom in ("mod_s3", "mod_glue", "mod_athena"):
        module = services.module_aws(nom)
        assert callable(module.executer)
    assert callable(services.module_aws("mod_athena").executer_tout)


def test_parametres_de_la_sonde_kafka_reconnus():
    """kafka-python refuse les paramètres inconnus : la sonde renverrait toujours False sans erreur visible."""
    from kafka import KafkaConsumer

    assert set(services.PARAMS_SONDE) <= set(KafkaConsumer.DEFAULT_CONFIG)
