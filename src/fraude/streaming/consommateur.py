"""Consommateur Kafka : triage en direct des signalements.

Il s'abonne aux topics du producteur, applique le modèle de triage entraîné
(modeles/triage.joblib) à chaque signalement, publie une alerte quand la
probabilité d'atteinte à l'identité dépasse le seuil, et écrit le tout en
lots JSON Lines dans data/flux/ (prêts à être envoyés dans S3).

    python -m fraude.streaming.consommateur --seuil 0.7 --max-messages 5000
"""

from __future__ import annotations

import argparse
import json
import logging
import os
import time
from collections import Counter
from datetime import datetime, timezone

import joblib
import pandas as pd
from kafka import KafkaConsumer, KafkaProducer

from fraude import config

log = logging.getLogger("fraude.consommateur")

SORTIE = config.DONNEES / "flux"


class Trieur:
    """Enveloppe le modèle de triage pour noter un lot de messages."""

    def __init__(self, chemin=config.RACINE / "modeles" / "triage.joblib"):
        paquet = joblib.load(chemin)
        self.pipeline, self.variables = paquet["pipeline"], paquet["variables"]

    def noter(self, messages: list[dict]) -> list[float]:
        df = pd.DataFrame(messages)
        df["mois"] = pd.to_datetime(df["date_recue"]).dt.month
        df["jour_semaine"] = pd.to_datetime(df["date_recue"]).dt.dayofweek
        x = df[self.variables].astype(str)
        return self.pipeline.predict_proba(x)[:, 1].round(4).tolist()


def _ecrire_lot(lignes: list[dict], prefixe: str) -> None:
    if not lignes:
        return
    maintenant = datetime.now(timezone.utc)
    dossier = SORTIE / prefixe / f"annee={maintenant:%Y}" / f"mois={maintenant:%m}" / f"jour={maintenant:%d}"
    dossier.mkdir(parents=True, exist_ok=True)
    chemin = dossier / f"lot_{maintenant:%H%M%S%f}.jsonl"
    with open(chemin, "w", encoding="utf-8") as f:
        for ligne in lignes:
            f.write(json.dumps(ligne, ensure_ascii=False, default=str) + "\n")


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s : %(message)s")
    p = argparse.ArgumentParser()
    p.add_argument("--serveur", default=os.getenv("KAFKA_BOOTSTRAP", config.KAFKA_BOOTSTRAP))
    p.add_argument("--seuil", type=float, default=0.7)
    p.add_argument("--taille-lot", type=int, default=500)
    p.add_argument("--max-messages", type=int, default=None, help="s'arrête après N signalements")
    p.add_argument("--attente-max", type=int, default=60, help="secondes sans message avant d'arrêter")
    args = p.parse_args()

    trieur = Trieur()
    consommateur = KafkaConsumer(
        config.TOPIC_SIGNALEMENTS, config.TOPIC_FUITES,
        bootstrap_servers=args.serveur, group_id="triage-identite",
        auto_offset_reset="earliest", enable_auto_commit=True,
        value_deserializer=lambda v: json.loads(v.decode()),
        consumer_timeout_ms=args.attente_max * 1000,
    )
    alertes = KafkaProducer(bootstrap_servers=args.serveur,
                            value_serializer=lambda v: json.dumps(v, ensure_ascii=False).encode())

    tampon, stats = [], Counter()
    debut = time.monotonic()
    for message in consommateur:
        if message.topic == config.TOPIC_FUITES:
            log.info("Nouvelle fuite reçue : %s (identité exposée : %s)",
                     message.value["nom"], message.value["expose_identite"])
            _ecrire_lot([message.value], "fuites")
            continue
        tampon.append(message.value)
        if len(tampon) >= args.taille_lot:
            stats.update(_traiter(tampon, trieur, alertes, args.seuil))
            tampon = []
        if args.max_messages and stats["signalements"] + len(tampon) >= args.max_messages:
            break
    stats.update(_traiter(tampon, trieur, alertes, args.seuil))
    alertes.flush()
    duree = time.monotonic() - debut
    bilan = {**stats, "duree_s": round(duree, 1),
             "debit_msg_s": round(stats["signalements"] / duree, 1) if duree else None}
    config.RAPPORTS.mkdir(exist_ok=True)
    (config.RAPPORTS / "bilan_streaming.json").write_text(json.dumps(bilan, indent=2), encoding="utf-8")
    log.info("Bilan : %s", bilan)


def _traiter(lot, trieur, alertes, seuil) -> Counter:
    stats = Counter()
    if not lot:
        return stats
    probabilites = trieur.noter(lot)
    for signalement, proba in zip(lot, probabilites):
        signalement["proba_identite"] = proba
        stats["signalements"] += 1
        if proba >= seuil:
            stats["alertes"] += 1
            alertes.send(config.TOPIC_ALERTES, value={
                "identifiant": signalement["identifiant"], "province": signalement["province"],
                "proba_identite": proba, "categorie_declaree": signalement["categorie"],
            })
            if signalement["categorie"] in config.CATEGORIES_IDENTITE:
                stats["alertes_confirmees"] += 1
    _ecrire_lot(lot, "signalements_notes")
    return stats


if __name__ == "__main__":
    main()
