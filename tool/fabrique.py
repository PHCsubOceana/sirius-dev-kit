#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""fabrique.py — la Fabrique de regards et l'éditeur d'actions.

Studio 360 pour Sirius — projet indépendant, sans lien avec Hengbot.

Deux ateliers, un même principe : on dessine dans le navigateur, le kit écrit
un fichier que le robot sait déjà lire, et on le dépose dans son dossier.

  · un REGARD est un GIF de 240 x 284, affiché par le service d'écran
    `play_gif` (voie prouvée le 01/09/2026). Écran seulement, aucun moteur.
  · une ACTION est un conteneur .avi à 100 images par seconde, écrit par
    `forge.py` et joué par le lecteur du robot sans compilation (prouvé le
    02/09/2026). Elle fait BOUGER le robot.

CE QUI REND UNE ACTION RAISONNABLE
Les quatre pieds restent plantés à la station officielle, et chaque axe reste
dans un domaine relevé le 30/12/2026 sur SEIZE actions du constructeur de la
même famille (pieds plantés, sauts exclus) : on ne va que là où au moins deux
de ses actions vont déjà. Le mouvement part de la pose de repos et y revient.
Une transition trop rapide n'est pas tronquée : elle est ALLONGÉE, et le
rapport le dit.

Ce que ce n'est pas : une garantie d'équilibre. Des axes extrêmes combinés
n'ont pas été éprouvés. Premier essai au sol, dégagé, à portée de main.

Les fichiers de l'utilisateur vivent HORS du kit (`~/Studio360_Sirius/`), pour
survivre à une mise à jour et ne jamais partir dans une archive publiée.
"""

import base64
import binascii
import json
import os
import re
import tempfile
from pathlib import Path

from fastapi import HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel

import forge

DOSSIER = Path(os.environ.get("STUDIO360_DONNEES",
                              str(Path.home() / "Studio360_Sirius")))
ACTIONS = DOSSIER / "actions"
PREFIXE = "s360_"
ROBOT_ACTIONS = "/root/material/actions"
ROBOT_GIF = "/userdata/gif"
NOM = re.compile(r"^[a-z0-9][a-z0-9_-]{0,38}$")

LARGEUR, HAUTEUR = 240, 284          # l'écran du robot
GIF_MAX = 1_500_000

# ── Pose de repos : première image d'une action officielle « debout ».
REPOS = {"tran_x": -19.852, "tran_y": 0.0, "tran_z": 164.768,
         "roll": 0.0, "pitch": 0.05, "yaw": 0.0,
         "tete_pitch": 0.0, "tete_yaw": 0.0}
AXES = tuple(REPOS)
PIEDS = {"FrontLeftLeg": {"x": 80.0, "y": 70.0, "z": 0.0},
         "FrontRightLeg": {"x": 80.0, "y": -70.0, "z": 0.0},
         "BackLeftLeg": {"x": -80.0, "y": 70.0, "z": 0.0},
         "BackRightLeg": {"x": -80.0, "y": -70.0, "z": 0.0}}

# ── Domaine, en ÉCART à la pose de repos (mm et radians). Bornes : la deuxième
# valeur la plus extrême parmi les seize actions, puis un arrondi vers
# l'intérieur. Les axes gauche/droite sont rendus symétriques, le robot l'est.
DOMAINE = {
    "tran_x": (-8.0, 10.0), "tran_y": (-9.0, 9.0), "tran_z": (-27.0, 8.0),
    "roll": (-0.27, 0.27), "pitch": (-0.42, 0.45), "yaw": (-0.30, 0.30),
    "tete_pitch": (-0.55, 0.55), "tete_yaw": (-0.60, 0.60),
}
# ── Vitesse maximale par image de 10 ms : troisième quartile des pointes
# relevées sur les mêmes actions, abaissé pour la tête.
VITESSE = {"tran_x": 0.83, "tran_y": 0.90, "tran_z": 2.10,
           "roll": 0.022, "pitch": 0.028, "yaw": 0.017,
           "tete_pitch": 0.060, "tete_yaw": 0.050}
PAS_MS = 10
DUREE_MAX_S = 60.0
CLES_MAX = 60
COULEUR_ORIGINE = (194, 0, 0)

UI_REPOS = ('{"eye_iris": {"pos_y": 0, "pos_z": 0, "scale_y": 1.0, "scale_z": '
            '1.0, "rot_x": 0}, "eye_pupil": {"pos_y": 0, "pos_z": 0, "scale_y":'
            ' 1.0, "scale_z": 1.0, "rot_x": 0}, "eye_upper": {"pos_z": -90, '
            '"scale_z": 1.0}, "eye_lower": {"pos_z": 90, "scale_z": 1.0}}')


def nom_sur(nom: str) -> str:
    """Le nom part dans une commande SSH : liste blanche stricte."""
    n = (nom or "").strip().lower()
    if n.startswith(PREFIXE):
        n = n[len(PREFIXE):]
    if not NOM.match(n):
        raise HTTPException(422, "Nom attendu : minuscules sans accent, chiffres, "
                                 "tiret ou souligné, 39 caractères au plus.")
    return PREFIXE + n


def _couleur(c, defaut=COULEUR_ORIGINE):
    try:
        v = [max(0, min(255, int(x))) for x in list(c)[:3]]
        return tuple(v) if len(v) == 3 else defaut
    except (TypeError, ValueError):
        return defaut


def _doux(f: float) -> float:
    return f * f * (3.0 - 2.0 * f)          # départ et arrivée à vitesse nulle


def calculer(cles: list) -> dict:
    """Images clés -> suite d'images à 100 Hz, plus ce qu'il a fallu corriger.

    Chaque clé : {duree_ms (pour l'atteindre), tenue_ms, pose {axe: écart},
    tete [r,v,b], dos [r,v,b]}. On part du repos et on y revient toujours.
    """
    if not cles:
        raise HTTPException(422, "Aucune image clé.")
    if len(cles) > CLES_MAX:
        raise HTTPException(422, "Trop d'images clés (%d au plus)." % CLES_MAX)
    bornes, allongees = {}, []
    prec = {a: 0.0 for a in AXES}
    pc = (COULEUR_ORIGINE, COULEUR_ORIGINE)
    images = [(dict(prec), pc)]
    suite = list(cles) + [{"duree_ms": 600, "tenue_ms": 200, "pose": {},
                           "tete": COULEUR_ORIGINE, "dos": COULEUR_ORIGINE,
                           "_retour": True}]
    for i, c in enumerate(suite):
        pose = {}
        for a in AXES:
            try:
                v = float((c.get("pose") or {}).get(a, 0.0) or 0.0)
            except (TypeError, ValueError):
                raise HTTPException(422, "Valeur illisible sur l'axe %s." % a)
            if v != v or v in (float("inf"), float("-inf")):
                raise HTTPException(422, "Valeur illisible sur l'axe %s." % a)
            lo, hi = DOMAINE[a]
            w = max(lo, min(hi, v))
            if abs(w - v) > 1e-9:
                bornes[a] = bornes.get(a, 0) + 1
            pose[a] = w
        try:
            voulu = max(0, int(c.get("duree_ms") or 0))
            tenue = max(0, int(c.get("tenue_ms") or 0))
        except (TypeError, ValueError):
            raise HTTPException(422, "Durée illisible.")
        # La courbe douce culmine à 1,5 fois la vitesse moyenne.
        n_min = max([1] + [int(-(-1.5 * abs(pose[a] - prec[a]) // VITESSE[a]))
                           for a in AXES])
        n = max(1, voulu // PAS_MS)
        if n < n_min:
            allongees.append({"cle": None if c.get("_retour") else i + 1,
                              "de_ms": n * PAS_MS, "a_ms": n_min * PAS_MS})
            n = n_min
        coul = (_couleur(c.get("tete")), _couleur(c.get("dos")))
        if (len(images) + n + tenue // PAS_MS) * PAS_MS > DUREE_MAX_S * 1000:
            raise HTTPException(422, "Action trop longue : %d s au plus."
                                % DUREE_MAX_S)
        for k in range(1, n + 1):
            f = _doux(k / n)
            images.append((
                {a: prec[a] + (pose[a] - prec[a]) * f for a in AXES},
                tuple(tuple(int(round(x + (y - x) * f)) for x, y in zip(u, v))
                      for u, v in zip(pc, coul))))
        images.extend([(dict(pose), coul)] * (tenue // PAS_MS))
        prec, pc = pose, coul
    return {"images": images, "bornes": bornes, "allongees": allongees}


def ecrire_avi(chemin: Path, images: list) -> int:
    motion, led = [], []
    for ecart, (tete, dos) in images:
        v = {a: round(REPOS[a] + ecart[a], 3) for a in AXES}
        motion.append(json.dumps({
            "cmd": "Play_Keyframe", "acc": "Fastest", "speed": "Fastest",
            # la période d'image, PAS zéro : un zéro ici avait faussé une
            # soirée de mesures le 03/09/2026
            "time": PAS_MS,
            "Body": {k: v[k] for k in ("tran_x", "tran_y", "tran_z",
                                       "roll", "pitch", "yaw")},
            "FootPoint": PIEDS,
            "Head": {"pitch": v["tete_pitch"], "yaw": v["tete_yaw"]}},
            separators=(", ", ": ")))
        led.append(json.dumps({"head_led": [list(tete)] * 2,
                               "body_led": [list(dos)] * 6},
                              separators=(", ", ": ")))
    return forge.ecrire(str(chemin), {"Motion": motion, "Led": led,
                                      "Ui": [UI_REPOS] * len(images)},
                        signature=b"Studio360 editeur\x00")


def verifier_gif(brut: bytes) -> int:
    """Contrôle de forme. Rend le nombre d'images annoncées."""
    if len(brut) > GIF_MAX:
        raise HTTPException(413, "GIF trop lourd (%d Ko au plus)."
                            % (GIF_MAX // 1000))
    if brut[:6] not in (b"GIF89a", b"GIF87a") or len(brut) < 14 \
            or not brut.endswith(b"\x3b"):
        raise HTTPException(422, "Ce n'est pas un GIF complet.")
    l, h = int.from_bytes(brut[6:8], "little"), int.from_bytes(brut[8:10], "little")
    if (l, h) != (LARGEUR, HAUTEUR):
        raise HTTPException(422, "Le GIF doit mesurer %d x %d, pas %d x %d."
                            % (LARGEUR, HAUTEUR, l, h))
    return brut.count(b"\x21\xf9\x04")


class RegardIn(BaseModel):
    nom: str
    gif: str                 # base64, sans préfixe data:
    boucle: bool = True


class ActionProjetIn(BaseModel):
    nom: str
    cles: list


class NomIn(BaseModel):
    nom: str


def brancher(app, ctx):
    """Pose les routes. `ctx` porte ce que la fabrique emprunte au helper."""

    # ───────────────────────── regards ─────────────────────────
    @app.post("/api/regards")
    async def regard_envoyer(p: RegardIn):
        """Dépose un GIF dans le dossier utilisateur du robot et l'affiche."""
        nom = nom_sur(p.nom)
        try:
            brut = base64.b64decode(p.gif, validate=True)
        except (binascii.Error, ValueError):
            raise HTTPException(422, "GIF illisible (base64).")
        n = verifier_gif(brut)
        ip = ctx.robot_ip()
        chemin = "%s/%s.gif" % (ROBOT_GIF, nom)
        await ctx.ssh_envoie(ip, brut, chemin)
        r = await ctx.visage_jouer(chemin, p.boucle)
        return {"ok": bool(r.get("ok")), "depose": True, "chemin": chemin,
                "images": n, "octets": len(brut), "voie": r.get("voie")}

    @app.delete("/api/regards/{nom}")
    async def regard_supprimer(nom: str):
        n = nom_sur(nom)
        await ctx.ssh(ctx.robot_ip(), "rm -f -- %s/%s.gif" % (ROBOT_GIF, n))
        return {"ok": True, "supprime": n}

    # ───────────────────────── actions ─────────────────────────
    @app.get("/api/editeur")
    async def editeur_etat():
        projets = []
        if ACTIONS.is_dir():
            for f in sorted(ACTIONS.glob(PREFIXE + "*.json")):
                projets.append({"nom": f.stem, "avi": f.with_suffix(".avi").is_file()})
        return {"domaine": DOMAINE, "vitesse": VITESSE, "repos": REPOS,
                "dossier": str(ACTIONS), "projets": projets,
                "duree_max_s": DUREE_MAX_S, "cles_max": CLES_MAX}

    @app.get("/api/editeur/projet/{nom}")
    async def editeur_projet(nom: str):
        f = ACTIONS / (nom_sur(nom) + ".json")
        if not f.is_file():
            raise HTTPException(404, "Projet introuvable.")
        return json.loads(f.read_text(encoding="utf-8"))

    @app.delete("/api/editeur/projet/{nom}")
    async def editeur_supprimer(nom: str):
        n = nom_sur(nom)
        for ext in (".json", ".avi"):
            (ACTIONS / (n + ext)).unlink(missing_ok=True)
        return {"ok": True, "supprime": n, "ou": "pc"}

    @app.post("/api/editeur/fabriquer")
    async def editeur_fabriquer(p: ActionProjetIn):
        """Écrit l'action sur le PC. Ne parle pas au robot."""
        nom = nom_sur(p.nom)
        r = calculer(p.cles)
        ACTIONS.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(suffix=".avi", dir=str(ACTIONS))
        os.close(fd)
        try:
            octets = ecrire_avi(Path(tmp), r["images"])
            # relire ce qu'on vient d'écrire : un conteneur muet ne lève rien
            relu = forge.lire(tmp)
            if relu["images"] != len(r["images"]) or \
                    set(relu["pistes"]) != {"Motion", "Led", "Ui"}:
                raise HTTPException(500, "Le conteneur relu ne correspond pas.")
            os.replace(tmp, ACTIONS / (nom + ".avi"))
        finally:
            if os.path.exists(tmp):
                os.unlink(tmp)
        (ACTIONS / (nom + ".json")).write_text(
            json.dumps({"nom": nom, "cles": p.cles}, ensure_ascii=False, indent=1),
            encoding="utf-8")
        return {"ok": True, "nom": nom, "images": len(r["images"]),
                "duree_s": round(len(r["images"]) * PAS_MS / 1000, 2),
                "octets": octets, "bornes": r["bornes"],
                "allongees": r["allongees"]}

    @app.get("/api/editeur/telecharger/{nom}")
    async def editeur_telecharger(nom: str):
        f = ACTIONS / (nom_sur(nom) + ".avi")
        if not f.is_file():
            raise HTTPException(404, "Action pas encore fabriquée.")
        return FileResponse(str(f), media_type="video/x-msvideo", filename=f.name)

    @app.post("/api/editeur/deposer")
    async def editeur_deposer(p: NomIn):
        """Copie l'action dans la bibliothèque du robot. Ne la joue pas."""
        nom = nom_sur(p.nom)
        f = ACTIONS / (nom + ".avi")
        if not f.is_file():
            raise HTTPException(404, "Action pas encore fabriquée.")
        chemin = "%s/%s.avi" % (ROBOT_ACTIONS, nom)
        await ctx.ssh_envoie(ctx.robot_ip(), f.read_bytes(), chemin)
        return {"ok": True, "chemin": chemin}

    @app.post("/api/editeur/retirer")
    async def editeur_retirer(p: NomIn):
        nom = nom_sur(p.nom)
        await ctx.ssh(ctx.robot_ip(), "rm -f -- %s/%s.avi %s/%s.avi.sact"
                      % (ROBOT_ACTIONS, nom, ROBOT_ACTIONS, nom))
        return {"ok": True, "retire": nom, "ou": "robot"}
