from fraude import config
from fraude.streaming.consumer import Traitement
from fraude.streaming.producer import CHAMPS, charger_signalements


class FauxProducteur:
    def __init__(self):
        self.envois = []

    def send(self, topic, value):
        self.envois.append((topic, value))


def test_producer_et_consumer_parlent_le_meme_format():
    messages = [r._asdict() for r in charger_signalements().head(200).itertuples(index=False)]
    assert set(messages[0]) == set(CHAMPS)
    alertes = FauxProducteur()
    t = Traitement(alertes)
    for m in messages:
        t.recevoir(m)
    assert t.stats["signalements"] == 200
    assert t.stats["rejetes"] == 0
    identite = sum(m["categorie"] in config.CATEGORIES_IDENTITE for m in messages)
    assert t.stats["alertes_identite"] == identite == len(alertes.envois)
    assert all(topic == config.TOPIC_ALERTES for topic, _ in alertes.envois)


def test_message_incomplet_rejete_sans_planter():
    t = Traitement(None)
    t.recevoir({"identifiant": 1, "categorie": "Identity Fraud"})
    assert t.stats["rejetes"] == 1
    assert t.stats["signalements"] == 0
