# -*- coding: utf-8 -*-
"""
La Boîte noire — enregistrement et rejeu des flux poussés par le robot.

Studio 360 pour Sirius — projet indépendant, sans lien avec Hengbot.

Le robot pousse douze flux d'événements sur son WebSocket 8765. Ils passent
tous par `apply_event()` du helper, qui les relaie au navigateur. Ce module
s'intercale à cet endroit précis, en lecture : il note ce qui passe, et sait
le rejouer plus tard.

    connection_info   gait-trajectory   battery-status    motor-load
    motor-temperature emotion-update    behavior-status   system_metrics
    network-status    lifecycle_update  vision-detection

**Le rejeu ne parle jamais au robot.** Il ne fait que réémettre vers le
navigateur des trames déjà enregistrées, marquées `rejeu: true`, pour que
l'interface ne puisse pas les confondre avec l'instant présent. Rien dans ce
fichier n'ouvre de connexion vers le robot, et c'est volontaire : une boîte
noire qui pourrait rejouer *vers* la machine serait un automate de commande
déguisé.

Format du fichier — du JSON par lignes (`.jsonl`), une ligne par événement,
la première étant le manifeste :

    {"boite_noire": 1, "nom": "...", "debut": "2026-09-02T18:00:00",
     "version": "2.9.2", "pistes": [...], "note": "..."}
    {"t": 12,   "e": "battery-status",  "d": {...}}
    {"t": 45,   "e": "vision-detection","d": {...}}

`t` est en millisecondes depuis le début de l'enregistrement. Choisir un
temps relatif plutôt qu'un horodatage absolu rend le fichier rejouable tel
quel, et évite d'écrire 30 fois par seconde une date qui ne sert à rien.
"""

from __future__ import annotations

import asyncio
import json
import re
import time
from datetime import datetime
from pathlib import Path
from typing import Awaitable, Callable, Optional

# Les flux connus, dans l'ordre où ils apparaissent dans le helper. Sert à
# proposer une liste stable dans l'interface — un flux inconnu est accepté
# quand même : la liste décrit ce qu'on a vu, elle n'interdit rien. C'est ce
# choix qui a permis, le 06/09, de découvrir `hotspot-status` en comptant les
# événements réellement reçus : le helper n'en connaissait que onze, le robot
# en pousse au moins douze.
PISTES_CONNUES = (
    "connection_info", "gait-trajectory", "battery-status", "motor-load",
    "motor-temperature", "emotion-update", "behavior-status",
    "system_metrics", "network-status", "lifecycle_update",
    "vision-detection", "hotspot-status",
)

DOSSIER = Path(__file__).resolve().parent / "enregistrements"
TAILLE_MAX_MO = 200          # au-delà, on arrête et on le dit
DUREE_MAX_S = 3600           # une heure : garde-fou, pas une limite de principe
VERSION_FORMAT = 1

_NOM_VALIDE = re.compile(r"^[A-Za-z0-9_-]{1,60}$")


def _dossier() -> Path:
    DOSSIER.mkdir(exist_ok=True)
    return DOSSIER


def _chemin(nom: str) -> Path:
    """Chemin d'un enregistrement, en refusant tout nom qui sortirait du dossier."""
    if not _NOM_VALIDE.match(nom or ""):
        raise ValueError("nom d'enregistrement invalide : lettres, chiffres, "
                         "tiret et souligné seulement")
    return _dossier() / (nom + ".jsonl")


# ════════════════════════════ enregistrement ════════════════════════════

class Enregistreur:
    """Écrit les événements qui passent, sans rien demander au robot."""

    def __init__(self):
        self.actif = False
        self.nom: Optional[str] = None
        self.debut: float = 0.0
        self.fichier = None
        self.compteurs: dict[str, int] = {}
        self.octets = 0
        self.pistes: Optional[set[str]] = None    # None = tout
        self.raison_arret: Optional[str] = None
        self.raison_code: Optional[str] = None

    # -- cycle de vie ----------------------------------------------------
    def demarrer(self, nom: Optional[str] = None, pistes: Optional[list] = None,
                 note: str = "", version: str = "") -> dict:
        if self.actif:
            raise RuntimeError("un enregistrement est déjà en cours")
        nom = nom or ("bn_" + datetime.now().strftime("%Y%m%d_%H%M%S"))
        chemin = _chemin(nom)
        if chemin.exists():
            raise RuntimeError("« %s » existe déjà" % nom)
        self.pistes = set(pistes) if pistes else None
        self.fichier = chemin.open("w", encoding="utf-8", newline="\n")
        manifeste = {
            "boite_noire": VERSION_FORMAT,
            "nom": nom,
            "debut": datetime.now().isoformat(timespec="seconds"),
            "version": version,
            "pistes": sorted(self.pistes) if self.pistes else "toutes",
            "note": note,
        }
        ligne = json.dumps(manifeste, ensure_ascii=False) + "\n"
        self.fichier.write(ligne)
        self.octets = len(ligne.encode("utf-8"))
        self.compteurs = {}
        self.debut = time.time()
        self.nom = nom
        self.raison_arret = None
        self.raison_code = None
        self.actif = True
        return self.etat()

    def arreter(self, raison: str = "demandé", code: str = "demande") -> dict:
        if not self.actif:
            return self.etat()
        # on fige la mesure AVANT de couper, mais on rend l'etat d'apres :
        # une reponse d'arret qui dirait « actif: true » serait un mensonge.
        secondes = round(time.time() - self.debut, 1)
        etat = self.etat()
        self.actif = False
        self.raison_arret = raison
        self.raison_code = code
        etat.update({"actif": False, "secondes": secondes, "raison": raison,
                     "raison_code": code})
        try:
            self.fichier.close()
        except Exception:
            pass
        self.fichier = None
        return etat

    # -- le point chaud ---------------------------------------------------
    def noter(self, event_type: str, data) -> None:
        """Appelé pour CHAQUE événement, jusqu'à 30 fois par seconde.

        Doit rester bref et ne jamais lever : une boîte noire qui casse la
        boucle de lecture du robot serait pire que pas de boîte noire du tout.
        L'écriture est bufferisée par Python ; on ne force pas de `flush` à
        chaque ligne, ce qui coûterait un appel système à chaque trame vision.
        """
        if not self.actif:
            return
        if self.pistes is not None and event_type not in self.pistes:
            return
        try:
            ligne = json.dumps(
                {"t": int((time.time() - self.debut) * 1000),
                 "e": event_type, "d": data},
                ensure_ascii=False, separators=(",", ":")) + "\n"
            self.fichier.write(ligne)
            self.octets += len(ligne.encode("utf-8"))
            self.compteurs[event_type] = self.compteurs.get(event_type, 0) + 1
            if self.octets > TAILLE_MAX_MO * 1024 * 1024:
                self.arreter("taille maximale atteinte (%d Mo)" % TAILLE_MAX_MO,
                             "taille")
            elif time.time() - self.debut > DUREE_MAX_S:
                self.arreter("durée maximale atteinte (%d min)" % (DUREE_MAX_S // 60),
                             "duree")
        except Exception as e:                       # jamais fatal
            self.arreter("erreur d'écriture : %s" % e, "erreur")

    def etat(self) -> dict:
        return {
            "actif": self.actif,
            "nom": self.nom,
            "secondes": round(time.time() - self.debut, 1) if self.actif else 0,
            "octets": self.octets,
            "evenements": sum(self.compteurs.values()),
            "compteurs": dict(self.compteurs),
            "raison_arret": self.raison_arret,
            "raison_code": self.raison_code,
            "taille_max_mo": TAILLE_MAX_MO,
            "duree_max_s": DUREE_MAX_S,
        }


# ═══════════════════════════════ rejeu ═══════════════════════════════════

class Rejeu:
    """Réémet un enregistrement vers le navigateur, à la cadence choisie.

    Aucune trame ne part vers le robot. Chaque trame rejouée porte
    `rejeu: true` : c'est ce drapeau qui permet à l'interface d'afficher un
    bandeau et de ne jamais faire passer un souvenir pour le présent.
    """

    def __init__(self):
        self.tache: Optional[asyncio.Task] = None
        self.nom: Optional[str] = None
        self.position_ms = 0
        self.duree_ms = 0
        self.vitesse = 1.0
        self.en_pause = False

    @property
    def actif(self) -> bool:
        return self.tache is not None and not self.tache.done()

    async def demarrer(self, nom: str, diffuser: Callable[[dict], Awaitable[None]],
                       vitesse: float = 1.0, depart_ms: int = 0,
                       fin_ms: Optional[int] = None,
                       pistes: Optional[list] = None,
                       boucle: bool = False) -> dict:
        await self.arreter()
        lignes = charger(nom)["evenements"]
        garde = set(pistes) if pistes else None
        selection = [l for l in lignes
                     if l["t"] >= depart_ms
                     and (fin_ms is None or l["t"] <= fin_ms)
                     and (garde is None or l["e"] in garde)]
        self.nom = nom
        self.vitesse = max(0.1, min(16.0, float(vitesse)))
        self.duree_ms = (selection[-1]["t"] - depart_ms) if selection else 0
        self.position_ms = 0
        self.en_pause = False
        self.tache = asyncio.create_task(
            self._jouer(selection, depart_ms, diffuser, boucle))
        return self.etat()

    async def _jouer(self, selection, depart_ms, diffuser, boucle):
        try:
            while True:
                debut = time.monotonic()
                for evt in selection:
                    while self.en_pause:
                        await asyncio.sleep(0.1)
                        debut = time.monotonic() - (self.position_ms / 1000.0
                                                    / self.vitesse)
                    cible = (evt["t"] - depart_ms) / 1000.0 / self.vitesse
                    retard = cible - (time.monotonic() - debut)
                    if retard > 0:
                        await asyncio.sleep(retard)
                    self.position_ms = evt["t"] - depart_ms
                    await diffuser({"type": "event", "event_type": evt["e"],
                                    "data": evt["d"], "rejeu": True,
                                    "rejeu_t": self.position_ms})
                await diffuser({"type": "rejeu", "etat": "fin",
                                "nom": self.nom})
                if not boucle:
                    break
        except asyncio.CancelledError:
            raise
        except Exception as e:
            await diffuser({"type": "rejeu", "etat": "erreur", "message": str(e)})
        finally:
            self.tache = None

    async def arreter(self) -> dict:
        t = self.tache
        self.tache = None
        if t and not t.done():
            t.cancel()
            try:
                await t
            except (asyncio.CancelledError, Exception):
                pass
        return self.etat()

    def etat(self) -> dict:
        return {"actif": self.actif, "nom": self.nom, "vitesse": self.vitesse,
                "position_ms": self.position_ms, "duree_ms": self.duree_ms,
                "pause": self.en_pause}


# ═══════════════════════════ fichiers ════════════════════════════════════

def charger(nom: str) -> dict:
    """Lit un enregistrement complet. Une ligne illisible est comptée, pas fatale."""
    chemin = _chemin(nom)
    if not chemin.is_file():
        raise FileNotFoundError("enregistrement « %s » introuvable" % nom)
    manifeste, evenements, abimees = {}, [], 0
    with chemin.open(encoding="utf-8") as f:
        for i, ligne in enumerate(f):
            ligne = ligne.strip()
            if not ligne:
                continue
            try:
                obj = json.loads(ligne)
            except ValueError:
                abimees += 1
                continue
            if i == 0 and "boite_noire" in obj:
                manifeste = obj
            elif "t" in obj and "e" in obj:
                evenements.append(obj)
            else:
                abimees += 1
    return {"manifeste": manifeste, "evenements": evenements,
            "lignes_abimees": abimees}


def resumer(nom: str) -> dict:
    """Manifeste + statistiques, sans rendre les données : de quoi dresser la
    table de montage sans transférer des dizaines de mégaoctets au navigateur."""
    contenu = charger(nom)
    evts = contenu["evenements"]
    compteurs: dict[str, int] = {}
    premier: dict[str, int] = {}
    dernier: dict[str, int] = {}
    for e in evts:
        n = e["e"]
        compteurs[n] = compteurs.get(n, 0) + 1
        premier.setdefault(n, e["t"])
        dernier[n] = e["t"]
    duree = evts[-1]["t"] if evts else 0
    pistes = []
    for n in sorted(compteurs, key=lambda k: -compteurs[k]):
        etendue = max(1, dernier[n] - premier[n])
        pistes.append({
            "nom": n, "evenements": compteurs[n],
            "premier_ms": premier[n], "dernier_ms": dernier[n],
            "hz": round(compteurs[n] * 1000.0 / etendue, 2),
        })
    return {
        "nom": nom,
        "manifeste": contenu["manifeste"],
        "duree_ms": duree,
        "evenements": len(evts),
        "lignes_abimees": contenu["lignes_abimees"],
        "octets": _chemin(nom).stat().st_size,
        "pistes": pistes,
    }


def densite(nom: str, colonnes: int = 240) -> dict:
    """Une piste = une bande de `colonnes` cases, chacune portant le nombre
    d'événements tombés dans sa tranche de temps. C'est ce que dessine la table
    de montage : la forme du flux, pas son contenu."""
    contenu = charger(nom)
    evts = contenu["evenements"]
    duree = evts[-1]["t"] if evts else 0
    pas = max(1, duree // max(1, colonnes))
    bandes: dict[str, list] = {}
    for e in evts:
        b = bandes.setdefault(e["e"], [0] * (colonnes + 1))
        i = min(colonnes, e["t"] // pas)
        b[i] += 1
    return {"nom": nom, "duree_ms": duree, "pas_ms": pas,
            "colonnes": colonnes + 1, "bandes": bandes}


def lister() -> list:
    """Les enregistrements présents, du plus récent au plus ancien."""
    out = []
    for p in sorted(_dossier().glob("*.jsonl"),
                    key=lambda q: q.stat().st_mtime, reverse=True):
        entree = {"nom": p.stem, "octets": p.stat().st_size,
                  "modifie": datetime.fromtimestamp(p.stat().st_mtime)
                  .isoformat(timespec="seconds")}
        try:
            with p.open(encoding="utf-8") as f:
                tete = json.loads(f.readline() or "{}")
            if "boite_noire" in tete:
                entree["debut"] = tete.get("debut")
                entree["note"] = tete.get("note", "")
                entree["version"] = tete.get("version", "")
        except Exception:
            entree["note"] = "manifeste illisible"
        out.append(entree)
    return out


def supprimer(nom: str) -> dict:
    chemin = _chemin(nom)
    if not chemin.is_file():
        raise FileNotFoundError("enregistrement « %s » introuvable" % nom)
    chemin.unlink()
    return {"supprime": nom}


def couper(nom: str, vers: str, depart_ms: int = 0, fin_ms: Optional[int] = None,
           pistes: Optional[list] = None) -> dict:
    """Écrit un NOUVEL enregistrement à partir d'un extrait — la sortie de la
    table de montage. L'original n'est jamais modifié : une boîte noire qu'on
    peut réécrire ne prouve plus rien."""
    contenu = charger(nom)
    cible = _chemin(vers)
    if cible.exists():
        raise RuntimeError("« %s » existe déjà" % vers)
    garde = set(pistes) if pistes else None
    gardees = [e for e in contenu["evenements"]
               if e["t"] >= depart_ms and (fin_ms is None or e["t"] <= fin_ms)
               and (garde is None or e["e"] in garde)]
    manifeste = dict(contenu["manifeste"])
    manifeste.update({
        "nom": vers,
        "coupe_depuis": nom,
        "coupe_ms": [depart_ms, fin_ms],
        "pistes": sorted(garde) if garde else manifeste.get("pistes", "toutes"),
    })
    with cible.open("w", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps(manifeste, ensure_ascii=False) + "\n")
        for e in gardees:
            f.write(json.dumps({"t": e["t"] - depart_ms, "e": e["e"], "d": e["d"]},
                               ensure_ascii=False, separators=(",", ":")) + "\n")
    return {"nom": vers, "evenements": len(gardees),
            "octets": cible.stat().st_size}


enregistreur = Enregistreur()
rejeu = Rejeu()
