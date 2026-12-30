#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""miroir.py — le robot imite, en direct, la posture de qui se tient devant lui.

Studio 360 pour Sirius — projet indépendant, sans lien avec Hengbot.

Le robot publie un squelette de dix-neuf points une trentaine de fois par
seconde ; `attitude_control` tourne et incline son corps en temps réel (vérifié
en aveugle le 02/09/2026). Ce module relie les deux, dix fois par seconde.

CE QUI PASSE, ET CE QUI NE PASSE PAS
  · se pencher de côté   -> le corps tourne du même côté de la pièce que vous,
    comme un reflet (`body_yaw`) ;
  · se pencher en avant  -> il plonge (`body_pitch`). Le squelette est plat : on
    lit des épaules qui grossissent plus que le torse ne s'allonge. Vu depuis le
    sol, l'effet est trois fois plus faible que robot à hauteur de poitrine :
    les épaules s'approchent autant qu'elles descendent ;
  · la tête, sur demande seulement : le SENS de `head_yaw` n'est pas établi
    sur la machine, d'où la case à part et l'inversion.
Le robot ne marche jamais ici : aucune commande de pas n'est envoyée.

TOUT SE MESURE DE LA PERSONNE À ELLE-MÊME, JAMAIS DANS L'IMAGE. La caméra est
sur le robot. La première version suivait la place des épaules dans l'image :
dès que le robot tournait vers la personne, elle « revenait au centre », et il
revenait aussi. Relevé le 30/12/2026 : 23 inversions en 78 s. Les épaules par
rapport aux hanches, elles, ne bougent pas quand la caméra tourne.

LES GARDE-FOUS, ET ILS SONT ICI, PAS DANS LA PAGE
  · amplitude et vitesse bornées ;
  · un point trop peu sûr, ou collé au bord de l'image, est traité comme ABSENT
    (le modèle rend toujours ses dix-neuf points, même devinés hors cadre) ;
  · le robot ne rend que trois ou quatre squelettes par seconde, avec des
    trous : on tient la pose 1,5 s, puis retour lent au repos ;
  · la page ne donne plus signe de vie pendant 5 s : arrêt ;
  · trois commandes sans réponse, sécurité déclenchée, bouton Arrêt : arrêt ;
  · cinq minutes au plus.

Aucun squelette n'est enregistré ni renvoyé : on n'expose que deux angles.
"""

import asyncio
import math
import time
from collections import deque

from fastapi import HTTPException
from pydantic import BaseModel

NEZ, EP_G, EP_D, HA_G, HA_D = 0, 5, 6, 11, 12
# Seuils mesurés le 30/12/2026, personne immobile, 543 squelettes : entre 0,35
# et 0,70 de confiance les points sont AUSSI précis qu'au-dessus. Exiger 0,70 /
# 0,50 jetait une image sur deux, et le mouvement devenait irrégulier.
SEUIL = 0.50
PAS_S = 0.05                # vingt consignes par seconde : à dix, les paliers se voyaient
SEUIL_HANCHES = 0.35
BORD = 6                    # px : au ras de l'image, un point est deviné
PERDU_S = 1.5
FENETRE = 24                # au plus ; on n'en garde que LISSE_S
LISSE_S = 0.45              # médiane sur cette durée : tue les points fous
DOUX_S = 0.22               # temps de réponse du mouvement
TREMBLE = 0.025             # rad : une cible qui bouge moins que ça ne bouge pas
PAGE_MUETTE_S = 5.0
DUREE_MAX_S = 300.0
ETALON_N = 15               # images valables pour connaître la pose neutre…
ETALON_S = 2.0              # …étalées sur au moins cette durée : un tiers de
                            # seconde donnait un « droit » différent à chaque fois
ETALON_MAX_S = 25.0
VMAX = 1.5                  # rad/s, la plus grande vitesse demandée
MORTE = {"cote": 0.07, "avant": 0.07, "tete": 0.08}   # sous ce seuil : du bruit
PLEINE = {"cote": 0.32, "avant": 0.20, "tete": 0.40}
VLENTE = 0.25               # rad/s, retour au repos quand on ne voit plus personne


class MiroirIn(BaseModel):
    confirme: bool = False        # au sol, dégagé, à portée de main
    delai_s: float = 5.0          # le temps d'aller se placer
    amplitude: float = 1.0        # 0,2 à 1
    inverse_cote: bool = False
    inverse_avant: bool = False
    tete: bool = False
    inverse_tete: bool = False


def _pt(pts, i, seuil=SEUIL):
    if i >= len(pts):
        return None
    p = pts[i] or {}
    try:
        if float(p.get("score") or 0) < seuil:
            return None
        return float(p["x"]), float(p["y"])
    except (KeyError, TypeError, ValueError):
        return None


def mesurer(pts, bas=360.0):
    """Rapports sans unité d'un squelette, ou None si le buste n'est pas vu.

    Tout est rapporté au torse de la même image : ni la distance, ni l'endroit
    de l'image, ni donc les mouvements du robot n'y entrent.
    """
    a, b = _pt(pts, EP_G), _pt(pts, EP_D)
    c, d = _pt(pts, HA_G, SEUIL_HANCHES), _pt(pts, HA_D, SEUIL_HANCHES)
    if not (a and b and c and d) or max(c[1], d[1]) > bas - BORD:
        return None
    ex, ey = (a[0] + b[0]) / 2, (a[1] + b[1]) / 2
    hx, hy = (c[0] + d[0]) / 2, (c[1] + d[1]) / 2
    torse = math.hypot(ex - hx, ey - hy)
    largeur = math.hypot(a[0] - b[0], a[1] - b[1])
    if torse < 20 or largeur < 8 or hy <= ey:
        return None
    m = {"cote": (ex - hx) / torse, "carrure": largeur / torse, "taille": torse}
    n = _pt(pts, NEZ)
    if n:
        m["tete"] = (n[0] - ex) / largeur
    return m


def _reduit(x, axe):
    morte, pleine = MORTE[axe], PLEINE[axe]
    if abs(x) < morte:
        return 0.0
    v = (abs(x) - morte) / (pleine - morte)
    return math.copysign(min(1.0, v), x)


def cibles(m, neutre, o, limites):
    """Mesure -> angles visés. Repère de sortie : celui du robot."""
    # Des épaules à droite des hanches dans l'IMAGE sont à la droite du robot :
    # l'imiter, c'est tourner vers sa droite, lacet négatif.
    cote = _reduit(m["cote"] - neutre["cote"], "cote")
    # Vers l'avant seulement : une carrure qui RÉTRÉCIT, c'est presque toujours
    # quelqu'un qui pivote, pas quelqu'un qui se cambre.
    avant = max(0.0, _reduit(m["carrure"] / neutre["carrure"] - 1, "avant"))
    r = {"body_yaw": -cote * limites["yaw"] * o.amplitude
         * (-1 if o.inverse_cote else 1),
         "body_pitch": avant * limites["pitch"] * o.amplitude
         * (-1 if o.inverse_avant else 1)}
    if o.tete:
        t = 0.0
        if "tete" in m and "tete" in neutre:
            t = _reduit(m["tete"] - neutre["tete"], "tete")
        r["head_yaw"] = -t * limites["yaw"] * o.amplitude * (-1 if o.inverse_tete else 1)
    return r


class Miroir:
    def __init__(self):
        self.tache = None
        self.phase = "arret"          # arret|delai|etalonnage|suivi|perdu
        self.raison = None
        self.sortie = {}
        self.vu_page = 0.0
        self._mesures = deque(maxlen=FENETRE)
        self._quand = 0.0
        self.piste = None
        self._arret = False
        self._net = False
        self.debut = 0.0
        self.restant = None

    @property
    def actif(self):
        return self.tache is not None and not self.tache.done()

    def noter(self, d):
        """Appelé à chaque trame de vision. Ne lève jamais."""
        if not self.actif:
            return
        try:
            haut = float(d.get("image_height") or 360)
            t = time.monotonic()
            vus = []
            for q in d.get("skeletons") or []:
                x = mesurer(q.get("points") or [], haut)
                if x:
                    vus.append((x.pop("taille"), q.get("track_id"), x))
            # Une seule personne à la fois. Choisir la mieux notée à chaque
            # image faisait sauter le robot de l'une à l'autre dès qu'il y avait
            # du monde. On garde la même tant qu'on la voit ; perdue pour de
            # bon, on prend la plus grande, donc la plus proche.
            m = next((x for _, p, x in vus if p == self.piste), None)
            if m is None and vus and (self.piste is None
                                      or t - self._quand > PERDU_S):
                _, self.piste, m = max(vus, key=lambda v: v[0])
            if m:
                if t - self._quand > PERDU_S:
                    self._mesures.clear()       # rien de périmé dans la médiane
                self._mesures.append((t, m))
                self._quand = t
        except Exception:
            pass

    def lisse(self):
        """Médiane des dernières mesures, grandeur par grandeur."""
        r = {}
        for k in ("cote", "carrure", "tete"):
            v = sorted(m[k] for t, m in self._mesures
                       if k in m and self._quand - t <= LISSE_S)
            if v:
                r[k] = v[len(v) // 2]
        return r

    def couper(self, raison):
        """Arrêt NET : plus aucune commande ne part. Pour l'arrêt d'urgence."""
        if self.actif:
            self._net = True
            self._arret = True
            self.raison = raison

    def arreter(self, raison="demande"):
        """Arrêt doux : retour au repos, puis silence."""
        if self.actif:
            self._arret = True
            self.raison = self.raison or raison

    def etat(self):
        return {"actif": self.actif, "phase": self.phase, "raison": self.raison,
                "sortie": {k: round(v, 3) for k, v in self.sortie.items()},
                "restant_s": self.restant}


miroir = Miroir()


def _mediane(suite, cle):
    v = sorted(m[cle] for m in suite if cle in m)
    return v[len(v) // 2] if len(v) >= ETALON_N // 2 else None


async def _boucle(ctx, o, rendre_plateau):
    M = miroir
    echecs = 0
    try:
        M.phase = "delai"
        fin = time.monotonic() + o.delai_s
        while time.monotonic() < fin and not M._arret:
            M.restant = round(fin - time.monotonic(), 1)
            await asyncio.sleep(0.1)
        M.phase, M.restant = "etalonnage", None
        suite, vu, t0, t1 = [], 0.0, time.monotonic(), None
        M.piste = None                # on choisit la personne à cet instant
        M._mesures.clear()
        while not M._arret and (len(suite) < ETALON_N
                                or time.monotonic() - t1 < ETALON_S):
            if time.monotonic() - t0 > ETALON_MAX_S:
                M.raison = "personne"
                return
            if M._quand > max(vu, t0):
                vu = M._quand
                t1 = t1 or vu
                suite.append(M._mesures[-1][1])
            await asyncio.sleep(0.03)
        if M._arret:
            return
        neutre = {k: _mediane(suite, k) for k in ("cote", "carrure", "tete")}
        neutre = {k: v for k, v in neutre.items() if v is not None}
        M.sortie = {"body_yaw": 0.0, "body_pitch": 0.0}
        if o.tete:
            M.sortie["head_yaw"] = 0.0
        M.debut = time.monotonic()
        envoye, but, vit = None, {k: 0.0 for k in M.sortie}, {k: 0.0 for k in M.sortie}
        while not M._net:
            t = time.monotonic()
            if ctx.securite():
                M._net, M.raison = True, "securite"
                break
            if t - M.debut > DUREE_MAX_S:
                M.arreter("duree")
            if t - M.vu_page > PAGE_MUETTE_S:
                M.arreter("page")
            frais = t - M._quand <= PERDU_S
            if M._arret or not frais:
                but = {k: 0.0 for k in M.sortie}
            else:
                neuf = cibles(M.lisse(), neutre, o, ctx.limites)
                but = {k: neuf[k] if abs(neuf[k] - but[k]) > TREMBLE
                       or neuf[k] == 0.0 else but[k] for k in M.sortie}
            M.phase = "suivi" if frais else "perdu"
            # Ressort amorti sans dépassement : la vitesse est continue, donc
            # le corps ne marque pas un arrêt à chaque nouvelle mesure.
            w = 2.0 / (DOUX_S if frais and not M._arret else 0.6)
            vmax = VMAX if frais else VLENTE
            for k in M.sortie:
                x = M.sortie[k] - but[k]
                e = math.exp(-w * PAS_S)
                c = vit[k] + w * x
                nx = (x + c * PAS_S) * e
                v = max(-vmax, min(vmax, (nx - x) / PAS_S))
                M.sortie[k] += v * PAS_S
                vit[k] = max(-vmax, min(vmax, (vit[k] - w * c * PAS_S) * e))
                if abs(M.sortie[k] - but[k]) < 0.002 and abs(vit[k]) < 0.02:
                    M.sortie[k], vit[k] = but[k], 0.0
            charge = {k: round(v, 4) for k, v in M.sortie.items()}
            if M._net:
                break
            # Réémettre même sans changement : une action qui se joue réécrit
            # la posture, et seule une consigne répétée l'emporte.
            if await ctx.attitude(charge):
                echecs, envoye = 0, charge
            else:
                echecs += 1
                if echecs >= 3:
                    M._net, M.raison = True, "robot"
                    break
            if M._arret and envoye == charge and not any(charge.values()):
                break
            await asyncio.sleep(max(0.0, PAS_S - (time.monotonic() - t)))
    except asyncio.CancelledError:
        raise
    except Exception as e:
        M.raison = "erreur"
        print("[miroir] arrêt sur erreur : %s: %s" % (type(e).__name__, e))
    finally:
        M.phase, M.sortie, M.restant = "arret", {}, None
        if rendre_plateau:
            try:
                await ctx.plateau(False)
            except Exception as e:
                print("[miroir] plateau non restitué : %s" % e)


def brancher(app, ctx):
    @app.get("/api/miroir")
    async def miroir_etat():
        # La page interroge cette route pendant qu'elle est ouverte : c'est
        # son signe de vie. Page fermée, le miroir s'arrête de lui-même.
        miroir.vu_page = time.monotonic()
        return miroir.etat()

    @app.post("/api/miroir")
    async def miroir_demarrer(p: MiroirIn):
        if not p.confirme:
            raise HTTPException(422, "Confirme d'abord que le robot est au sol, "
                                     "dégagé et à portée de main.")
        if miroir.actif:
            raise HTTPException(409, "Le miroir est déjà en marche.")
        if ctx.securite():
            raise HTTPException(423, "Sécurité déclenchée — réarmer d'abord.")
        if not ctx.connecte():
            raise HTTPException(409, "Robot non connecté.")
        if ctx.repos():
            raise HTTPException(409, "Le robot est en Repos : réveille-le d'abord.")
        p.amplitude = max(0.2, min(1.0, p.amplitude))
        p.delai_s = max(3.0, min(20.0, p.delai_s))   # le temps de se mettre debout
        deja = ctx.plateau_actif()
        if not deja:
            await ctx.plateau(True)       # silence l'autonomie, met debout
        else:
            await ctx.preparer()          # debout, vision allumée
        miroir.__init__()
        miroir.vu_page = time.monotonic()
        miroir.phase = "delai"
        miroir.tache = asyncio.create_task(_boucle(ctx, p, not deja))
        return miroir.etat()

    @app.post("/api/miroir/arreter")
    async def miroir_arreter():
        miroir.arreter("demande")
        return miroir.etat()
