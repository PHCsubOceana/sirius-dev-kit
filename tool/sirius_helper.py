#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
sirius_helper.py — Helper local de Studio 360 pour Sirius
=====================================================================
Forme courte : « Studio 360 ».

⚠️ PROJET INDÉPENDANT, SANS LIEN AVEC HENGBOT. Ce kit est un travail de
reverse engineering mené par explorations360 ; l'application officielle du
robot est celle de Hengbot, ce n'est pas celle-ci. Aucun partenariat, aucune
validation, aucun support du constructeur.

Le pont entre le navigateur et le robot Hengbot Sirius.

    navigateur  ──HTTP/WS──▶  helper (ce fichier)  ──WS──▶  robot :8765
     (front-end)               127.0.0.1:8787                 REST :8088

Pourquoi il existe : un navigateur ne peut pas ouvrir de socket brut ni de SSH,
et l'état du robot arrive **en flux poussé** (pas en polling). Le helper
maintient donc un cache alimenté par le flux, et expose au front une API
simple et stable (le contrat §8 du cahier des charges).

Lancer contre le SIMULATEUR (aucun robot, aucun risque) :
    python3 mock_robot.py                 # terminal 1
    python3 sirius_helper.py              # terminal 2  (--robot 127.0.0.1 par défaut)

Lancer contre le VRAI ROBOT :
    python3 sirius_helper.py --robot 192.168.1.42

    → API   : http://127.0.0.1:8787/docs
    → Flux  : ws://127.0.0.1:8787/ws

Dépendances : pip install fastapi uvicorn websockets httpx


SÉCURITÉ MOTEURS
----------------
Le robot pousse `motor-load` : 14 moteurs, en pour-mille de ±1000.
Relevé au repos sur le vrai robot : pic ~87 ‰. Un moteur en butée se
reconnaît à une charge élevée **et soutenue** (plateau, pas un pic).

Le helper surveille ce flux et, au-delà de SAFETY_LOAD_THRESHOLD tenu
SAFETY_SUSTAIN_S, il coupe le mouvement de lui-même et verrouille les
commandes jusqu'à réarmement explicite. C'est une protection que
l'interface officielle n'a pas.
"""

import argparse, asyncio, hashlib, json, os, re, socket, subprocess, sys, threading, time, types, uuid
import ipaddress
from collections import deque
from contextlib import asynccontextmanager
from pathlib import Path
from datetime import datetime, timezone
from typing import Any, Optional

import httpx
import websockets
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import JSONResponse, FileResponse, Response
from pydantic import BaseModel
from starlette.websockets import WebSocket, WebSocketDisconnect

# La Boîte noire vit dans son propre fichier. Import protégé : un kit dont
# `boite_noire.py` manquerait doit démarrer quand même, avec la fonction en
# moins et une raison affichée, plutôt que refuser de se lancer.
try:
    import boite_noire
except Exception as _e_bn:          # pragma: no cover
    boite_noire = None
    _BOITE_ERREUR = str(_e_bn)
else:
    _BOITE_ERREUR = ""

# v2.9.4 : la Fabrique (regards, actions), le Miroir et le Coffre. Même
# protection, module par module : il en manque un, les autres marchent.
_MODULES = {}
_MODULES_KO = {}
for _nom_mod in ("fabrique", "miroir", "coffre", "restaure"):
    try:
        _MODULES[_nom_mod] = __import__(_nom_mod)
    except Exception as _e_mod:     # pragma: no cover
        _MODULES_KO[_nom_mod] = str(_e_mod)
        print(f"[kit] module « {_nom_mod} » absent : {_e_mod}")


# ───────────────────────────── réglages ─────────────────────────────
# ── Identité du produit ─────────────────────────────────────────────────────
# Décision client (26/07) : l'outil s'appelle « Studio 360 pour
# Sirius », forme courte « Studio 360 ». On l'écrit UNE fois ici et on le
# réutilise partout (titre FastAPI, bannière console, snapshot) — pour qu'un
# futur changement de nom ne laisse pas traîner d'ancienne mention.
# La mention d'indépendance n'est pas décorative : le robot est un produit
# Hengbot, l'application officielle est la leur, et rien ici n'émane d'eux.
# Le dire explicitement évite toute confusion sur l'origine de cet outil.
APP_NAME = "Studio 360 pour Sirius"
APP_SHORT = "Studio 360"
APP_NOTICE = "Par explorations360 — projet indépendant, non affilié à Hengbot."

# Version du kit. Source unique de vérité : le fichier VERSION.txt à la racine
# du paquet. Le lanceur .bat le lit aussi, et le helper la publie dans
# /api/status — l'interface web l'affiche telle quelle. Rien ne peut diverger.
_VERSION_REPLI = "1.9"


def _lire_version() -> str:
    try:
        v = (Path(__file__).resolve().parent / "VERSION.txt").read_text(encoding="utf-8").strip()
        return v or _VERSION_REPLI
    except OSError:
        return _VERSION_REPLI


VERSION = _lire_version()

ROBOT_WS_PORT = 8765          # web_bridge_node  (vérifié)
ROBOT_REST_PORT = 8088        # unified_api_node (vérifié)

# ── Seuils de sécurité, CALIBRÉS SUR LE ROBOT RÉEL ──────────────────────────
# Campagne de mesures sur 192.168.1.42 (25/07), pic de charge par condition :
#   repos ..................................  120 – 162 ‰
#   marche avant  0,06 m/s .................  540 ‰
#   marche avant  0,24 m/s (maxi) ..........  530 ‰   (moyenne 265 ‰)
#   marche arrière 0,16 m/s (maxi) .........  490 ‰   (moyenne 302 ‰)
#   rotation      1,20 rad/s (maxi) ........  540 ‰   (moyenne 344 ‰)
#   moteur en butée (simulé) ...............  950 – 985 ‰ SOUTENUS
#
# Constat contre-intuitif : le pic NE dépend PAS de la vitesse (540 ‰ aussi bien
# à 0,06 qu'à 0,24 m/s). Il est imposé par la dynamique du pas — impulsions de
# levée et de pose — pas par la vitesse d'avance. Le plafond du fonctionnement
# normal est donc ~540 ‰, toutes allures confondues.
#
# D'où le seuil retenu : 850 ‰, soit 57 % au-dessus du plafond normal et bien
# en dessous du plateau de butée. Le vrai discriminant reste la DURÉE : la
# marche produit des pics isolés, une butée un plateau. À 1 relevé/s, exiger
# 0,8 s revient à demander deux relevés consécutifs au-dessus du seuil.
SAFETY_LOAD_THRESHOLD = 850   # ‰
SAFETY_SUSTAIN_S = 0.8        # s au-dessus du seuil avant de couper
SAFETY_ENABLED = True

# ── Domaine de validité, RELEVÉ SUR LE ROBOT ────────────────────────────────
# Source : ros2 param dump /sirius_motion_control_node (25/07).
# Ce sont les limites que la pile de mouvement du robot applique elle-même.
# Le helper les fait respecter EN AMONT : une consigne hors domaine est écrêtée
# avant d'être envoyée, plutôt que d'être corrigée après coup.
#
# Le robot dispose en outre de ses propres garde-fous, actifs :
#   joint_clamp_enabled: true   → écrêtage des angles articulaires
#   ws_clamp_enabled:    true   → écrêtage de l'espace de travail
#   joint_jump_thresh_rad: 0.5  → détection des sauts d'angle
#   joint_max_rpm: 200
LIMITS = {
    "vx": (-0.16, 0.24),    # max_backward_velocity / max_forward_velocity (m/s)
    "vy": (-0.20, 0.20),    # max_y_velocity (m/s)
    "wz": (-1.20, 1.20),    # max_yaw_rate (rad/s)
    "pitch": (-0.524, 0.524),   # max_pitch  ≈ ±30°
    "roll": (-0.524, 0.524),    # max_roll   ≈ ±30°
}
# Géométrie de référence (pour la future voie UDP Play_Keyframe)
GEOM = {
    "default_z_ref_m": -0.16,        # hauteur de corps de référence
    "delta_x_m": 0.080, "delta_y_m": 0.078,   # demi-écartement des appuis
    "front_leg_max_height_m": 0.08,  # hauteur de levée avant
    "back_leg_max_height_m": 0.05,   # hauteur de levée arrière
}


def clamp_cmd(vx: float, vy: float, wz: float):
    """Écrête une consigne au domaine du robot. Renvoie (valeurs, liste des écrêtages)."""
    out, notes = {}, []
    for nom, val in (("vx", vx), ("vy", vy), ("wz", wz)):
        lo, hi = LIMITS[nom]
        c = max(lo, min(hi, val))
        if abs(c - val) > 1e-9:
            notes.append(f"{nom} {val:+.3f} → {c:+.3f} (limite {lo:+.2f}…{hi:+.2f})")
        out[nom] = c
    return out, notes


def to_normalized(vx: float, vy: float, wz: float):
    """
    Convertit une consigne physique (m/s, rad/s) vers l'échelle du robot.

    ⚠️ POINT CRUCIAL, vérifié en capturant l'interface officielle :
    `gait_control` n'attend PAS des m/s mais une valeur NORMALISÉE dans [-1, 1],
    fraction de la vitesse maximale. Leur touche « avancer » envoie linear_x = 1.

    Envoyer 0,15 en croyant dire « 0,15 m/s » revient à demander 15 % de la
    vitesse maxi : la foulée devient minuscule et le robot **piétine sur place**
    sans avancer — symptôme trompeur, puisqu'il renvoie fidèlement la valeur
    reçue et que la charge moteur paraît normale.

    On divise donc par la borne du domaine correspondant au sens demandé.
    """
    def norme(val, lo, hi):
        ref = hi if val >= 0 else abs(lo)
        n = 0.0 if ref == 0 else val / ref
        return max(-1.0, min(1.0, n))

    return {
        "linear_x": round(norme(vx, *LIMITS["vx"]), 4),
        "linear_y": round(norme(vy, *LIMITS["vy"]), 4),
        "angular_z": round(norme(wz, *LIMITS["wz"]), 4),
    }


# ── Commandes VÉRIFIÉES sur le robot (25/07) ────────────────────────────────
CMD_PLAY = "play_motion"        # ✅ {action_name} ou {file_path, loop, priority, torque}
CMD_CANCEL = "cancel_motion"    # ✅ {} → {"status":"canceled"}
CMD_GAIT = "gait_control"       # ✅ {linear_x, linear_y, angular_z}
CMD_STEP = "gait_step_move"     # ✅ {linear_x, linear_y, angular_z, steps}
CMD_STOP_ALL = "stop_all_motions"  # ✅ {} → {"status":"canceled"}
CMD_RECOVER = "self_recover"    # signature {} confirmée dans le code de l'app
CMD_ATTITUDE = "attitude_control"  # ✅ {body_pitch, body_yaw, head_pitch, …}
# VÉRIFIÉE SUR LA MACHINE le 02/09/2026 (firmware 2.5.5), après avoir été
# « déduite du firmware, jamais éprouvée » depuis juillet.
# Ce qui est établi, et comment (docs/VERIF_MACHINE_20260902_attitude.md) :
#   · la variante CORPS bouge le corps — série en aveugle, 4 vrais détectés
#     sur 4, 0 faux positif sur 4 nuls ;
#   · les SIGNES du corps, sur six essais mélangés tous justes :
#         body_yaw   > 0  →  le robot tourne vers SA gauche
#         body_pitch > 0  →  il se penche vers L'AVANT
#     (repère du robot, comme un pilote : sa gauche est à la droite de qui lui
#      fait face) ;
#   · la variante TÊTE répond aussi, mais son lacet n'est visible qu'à partir
#     de ~0,30 rad — voir HEAD_SEUIL.
# Ce qui NE l'est PAS, et qu'il ne faut pas écrire comme acquis :
#   · le SIGNE de la tête (les deux essais se sont contredits) et son tangage,
#     jamais essayé ;
#   · la TENUE : la consigne était réémise en continu, on ne sait pas si la
#     posture reste quand on cesse d'émettre ;
#   · ce qui l'emporte quand une action joue en même temps.
# ⚠️ La réponse du firmware ne porte AUCUNE information : `ok` avec un écho de
# la requête, identique qu'il agisse ou non. C'est l'œil qui tranche.

# Seuils de VISIBILITÉ relevés à l'œil le 02/09 — ce ne sont pas des butées,
# mais le point en dessous duquel l'utilisateur ne voit rien et croit que la
# commande est morte. L'interface s'en sert pour prévenir plutôt que laisser
# croire à une panne.
HEAD_SEUIL = {
    "body": 0.20,   # imperceptible à 0,10 ; net à 0,20
    "head": 0.30,   # imperceptible à 0,20 ; net à 0,30
}

# ── Commandes de MODE, vérifiées le 25/07 ───────────────────────────────────
# Découverte importante : le protocole réseau utilise les clés en MAJUSCULES.
# Les noms en minuscules (play_motion, gait_control…) sont des alias hérités,
# encore acceptés ; mais les commandes de mode n'existent qu'en majuscules.
# L'interface officielle se connecte d'ailleurs à ws://<ip>:8765?audience=web
CMD_BEHAVIOR_PAUSE = "BEHAVIOR_SET_PAUSE"          # ✅ {paused: bool}
CMD_RANDOM_ACTION = "BEHAVIOR_SET_RANDOM_ACTION"   # ✅ {enabled: bool}
CMD_AI = "ENABLE_AI_INTERACTION"                   # ✅ {enabled: bool}
CMD_VOICE = "SET_VOICE_TRIGGER"                    # ✅ {enabled: bool}
CMD_VISION = "VISION_SET_DETECTION"           # ✅ {enabled: bool} → active le flux vidéo
CMD_GET_ROBOT_MODE = "USER_GET_ROBOT_MODE"         # ✅ {} → {robot_mode}
CMD_SET_ROBOT_MODE = "USER_SET_ROBOT_MODE"         # ✅ {robot_mode: "ground"|"desktop"}

# ── Commandes NON CONFIRMÉES sur le robot (table §2.3, jamais éprouvées) ─────
# Elles figurent dans la table des 59 commandes extraite du bundle officiel,
# donc le NOM RÉSEAU est sûr ; c'est la charge utile et l'effet qui ne le sont
# pas. Elles sont donc dans UNVERIFIED : `_wrap` attache son avertissement à
# chaque réponse, et l'interface peut le répercuter à l'utilisateur.
#
# Rappel du piège §2.2 : le fil réseau veut les MAJUSCULES.
# `enable_thermal_protection` et `face_tracking_control` sont les handlers
# INTERNES du firmware — les envoyer tels quels renvoie « Unknown request_type ».
CMD_THERMAL = "MOTOR_SET_THERMAL_PROTECTION"
# ⏳ {enabled: bool} — charge utile déduite du topic ROS
# /system/enable_thermal_protection (§12 bis), non confirmée sur le fil.

CMD_FACE_TRACK = "VISION_SET_FACE_TRACKING"
# ⏳ {enabled: bool} — charge utile non documentée, et surtout : le nœud
# `face_tracker` N'EST PAS ACTIF sur ce firmware. L'exécutable est présent, les
# topics existent, mais le nœud n'apparaît pas dans la liste des nœuds vivants
# (relevé du 25/07). La commande a donc de fortes chances d'être acceptée par le
# pont web… et de n'avoir AUCUN effet observable sur le robot. On l'expose quand
# même — c'est la seule façon de le vérifier en présence du matériel — mais on
# ne promet rien, et l'interface doit rester prudente sur le retour.

# MODE ROBOT — le réglage le plus important, et le moins évident :
#   "desktop" : bride la démarche et les mouvements amples pour que le robot
#               ne tombe pas d'une table. Les pattes bougent SUR PLACE.
#   "ground"  : démarche complète et déplacements amples.
# Un robot qui « piétine sans avancer » est presque toujours en mode desktop.
ROBOT_MODES = ("ground", "desktop")

# CMD_ATTITUDE est sortie de cette liste le 02/09/2026 : elle est vérifiée
# sur la machine. L'avertissement qu'attachait `_wrap` était devenu faux.
UNVERIFIED = {CMD_RECOVER, CMD_THERMAL, CMD_FACE_TRACK}

# ── TEMPÉRATURE CPU / SoC : la vérité, écrite en dur ────────────────────────
# ── TEMPÉRATURE CPU / SoC : corrigé le 31/08/2026 ──────────────────────────
# La température CPU/système EST publiée sur le WebSocket 8765, dans l'événement
# `system_metrics`, champ `temperature` (~61 °C mesuré sur le robot). L'ancienne
# note qui la disait introuvable était FAUSSE : on cherchait dans les commandes
# émises, pas dans le flux que le robot pousse tout seul. C'est aussi ce que la
# pastille de la barre du haut de la console constructeur affiche.
CPU_TEMP_SOURCE = "ws:8765/system_metrics.temperature"

# ── Vision : fenêtre de calcul de la cadence ────────────────────────────────
# L'événement `vision-detection` arrive à ~30 Hz. On estime la cadence sur une
# fenêtre glissante de 2 s (assez longue pour lisser la gigue, assez courte pour
# que l'affichage réagisse), et on considère le flux mort au-delà de 3 s sans
# trame — soit ~90 trames manquées, aucune ambiguïté possible.
VISION_HZ_FENETRE_S = 2.0
VISION_ACTIF_S = 3.0
VISION_IMAGE_DEFAUT = {"width": 640, "height": 360}   # repère du modèle (§9 bis)


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


# ═══════════════════════════ état du robot ═══════════════════════════
class State:
    """Cache alimenté par le flux poussé du robot. Aucune interrogation périodique."""

    def __init__(self):
        self.connected = False
        self.robot_ip: Optional[str] = None
        # Repos des servos : couple coupé sur les quatorze moteurs (§ Le repos).
        self.repos: dict = {"actif": False, "depuis": None,
                            "avant": {}, "inconnus": []}
        self.server_info: dict = {}
        self.last_event_at: Optional[float] = None

        self.battery = {"percent": None, "voltage": None, "current": None,
                        "temperature": None, "charge": None, "capacity": None}
        self.velocity = {"vx": 0.0, "vy": 0.0, "wz": 0.0}
        self.motors = {"loads": [], "peak": 0, "temps": {}, "unit": "pwm_permille"}
        self.emotion: dict = {}
        self.behavior: dict = {}
        self.system: dict = {}
        self.network: dict = {}
        self.nodes: list = []
        self.player = {"is_playing": False, "status": "unknown", "file_path": ""}

        # None = « on n'a jamais rien commandé, on ne sait pas ». C'est
        # volontaire : le robot ne publie l'état d'aucun de ces modes sur le
        # flux, on ne connaît donc que ce qu'on a soi-même demandé.
        self.modes = {"robot_mode": None, "autonomous": None,
                      "random_action": None, "ai": None, "voice": None,
                      "detection": None, "face_tracking": None,
                      "thermal_protection": None}

        # ── vision : compteurs alimentés par `vision-detection` (~30 Hz) ────
        # Ce dictionnaire est exposé TEL QUEL dans snapshot()["vision"] et dans
        # GET /api/system. `active`, `hz` et `last_s` sont recalculés au moment
        # de la lecture (voir rafraichir_vision) et non à la réception : sinon
        # ils resteraient figés sur leur dernière valeur quand le flux s'arrête,
        # et l'interface afficherait « 30 Hz » devant un flux mort.
        # ── plateau (mode scene) : ce qu'on a capture avant d'y entrer ─────
        # Tant que ce dictionnaire porte "avant", on SAIT quoi rendre au robot.
        self.plateau: dict = {"actif": False, "depuis": None,
                              "avant": {}, "inconnus": []}
        # Humeur de reference : la premiere vue pour CE robot. Elle survit aux
        # reconnexions du WebSocket — sinon la moindre coupure ferait passer
        # l'humeur du moment pour l'humeur d'origine, et le bouton « rendre »
        # ne rendrait plus rien. Vu le 02/09 : un helper fige a fait tomber la
        # liaison, et la reference s'est recalee sur la valeur deja modifiee.
        self.humeur_depart: dict = {}
        self.humeur_depart_ip: Optional[str] = None
        self.vision = {"active": False, "hz": 0.0, "counts": {}, "total": 0,
                       "skeletons": 0, "frames": 0, "last_s": None,
                       "image": dict(VISION_IMAGE_DEFAUT)}
        # horodatages des trames de la fenêtre glissante. deque = ajout en queue
        # et purge en tête en O(1) amorti : indispensable à 30 Hz.
        self._vision_stamps: deque[float] = deque()
        self._vision_last_at: Optional[float] = None
        self._hand_last_at: float = 0.0
        self.suivi = {"face": False, "hand": False}
        self._suivi_envoye: Optional[str] = None

        # posture : le robot NE LA PUBLIE PAS sur ce canal (elle vit sur ROS,
        # /action_player/current_posture). On la tient donc de deux façons, et
        # `posture_source` dit toujours laquelle :
        #   "commande" → posture demandée depuis l'interface
        #   "deduit"   → devinée d'après l'action observée (y compris autonome)
        #   None       → inconnue, on n'affirme rien
        self.posture: Optional[str] = None
        self.posture_source: Optional[str] = None
        self.head = {"yaw": 0.0, "pitch": 0.0, "cible": "head"}

        self.safety = {"enabled": SAFETY_ENABLED, "tripped": False, "reason": "",
                       "peak": 0, "since": None,
                       "threshold": SAFETY_LOAD_THRESHOLD, "sustain_s": SAFETY_SUSTAIN_S}

    def reset_vision(self):
        """Remet les compteurs vision à zéro : `frames` compte DEPUIS la connexion.

        Appelé à l'amorçage d'une nouvelle liaison — sans quoi le compteur de
        trames d'un robot précédent survivrait à un changement de cible.
        """
        self.vision.update({"active": False, "hz": 0.0, "counts": {}, "total": 0,
                            "skeletons": 0, "frames": 0, "last_s": None,
                            "image": dict(VISION_IMAGE_DEFAUT)})
        self._vision_stamps.clear()
        self._vision_last_at = None

    def rafraichir_vision(self) -> dict:
        """Recalcule les champs DÉPENDANTS DU TEMPS de `self.vision`, et le renvoie.

        Purge la fenêtre glissante puis en déduit la cadence. Le coût est celui
        des trames sorties de la fenêtre : O(1) amorti, quelle que soit la durée
        pendant laquelle le flux a tourné.
        """
        maintenant = time.time()
        stamps = self._vision_stamps
        while stamps and maintenant - stamps[0] > VISION_HZ_FENETRE_S:
            stamps.popleft()
        dernier = self._vision_last_at
        self.vision["hz"] = round(len(stamps) / VISION_HZ_FENETRE_S, 1)
        self.vision["active"] = bool(dernier and maintenant - dernier < VISION_ACTIF_S)
        self.vision["last_s"] = round(maintenant - dernier, 1) if dernier else None
        return self.vision

    def snapshot(self) -> dict:
        return {
            "app_version": VERSION,
            # nom du produit : le front n'a plus à le coder en dur
            "app_name": APP_NAME, "app_short": APP_SHORT, "app_notice": APP_NOTICE,
            "connected": self.connected, "robot_ip": self.robot_ip,
            "server_info": self.server_info,
            "stale_s": round(time.time() - self.last_event_at, 2) if self.last_event_at else None,
            "battery": self.battery, "velocity": self.velocity, "motors": self.motors,
            "emotion": self.emotion, "behavior": self.behavior, "system": self.system,
            "network": self.network, "nodes": self.nodes, "player": self.player,
            "modes": self.modes, "safety": self.safety,
            "vision": self.rafraichir_vision(),
            "posture": self.posture, "posture_source": self.posture_source,
            "head": self.head, "timestamp": now_iso(),
        }


state = State()
front_clients: set[WebSocket] = set()


async def broadcast(payload: dict):
    """Pousse vers les clients du front (le navigateur).

    On itère une COPIE de `front_clients`, et ce n'est pas de la prudence
    gratuite. `await ws.send_text(...)` est un point de suspension : quand un
    client n'absorbe plus assez vite (onglet qui vient de se fermer, tampon TCP
    plein), l'envoi rend la main à la boucle — et un autre onglet qui se
    connecte ou se déconnecte pendant ce temps fait un `add`/`discard` sur le
    set. L'itérateur casse alors sur un `RuntimeError: Set changed size during
    iteration`, levé PAR LA BOUCLE `for` : il passe donc à côté du `try` ci-
    dessous et remonte à l'appelant. Symptôme observé le 26/07 : cette
    exception, remontée depuis le `finally` de RobotLink.run(), a tué pour de
    bon la tâche de reconnexion — le helper continuait de servir l'interface
    en répondant « Impossible de joindre le robot, vérifiez qu'il est allumé »
    alors que le robot était parfaitement joignable.
    """
    dead = set()
    msg = json.dumps(payload)
    for ws in list(front_clients):
        try:
            await ws.send_text(msg)
        except Exception:
            dead.add(ws)
    front_clients.difference_update(dead)


# ═══════════════════════════ lien vers le robot ═══════════════════════════
class RobotLink:
    """Client WebSocket du robot : reconnexion automatique et appels requête/réponse."""

    def __init__(self, ip: str, port: int = ROBOT_WS_PORT):
        self.ip, self.port = ip, port
        self.ws = None
        self.pending: dict[str, asyncio.Future] = {}
        self._stop = False

    @property
    def url(self) -> str:
        return f"ws://{self.ip}:{self.port}?audience=web"

    async def retarget(self, ip: Optional[str]):
        """Change l'adresse du robot et force la reconnexion immédiate."""
        self.ip = ip
        state.robot_ip = ip
        ws = self.ws
        self.ws = None
        if ws is not None:
            try:
                await ws.close()          # la boucle run() rebouclera aussitôt
            except Exception:
                pass

    async def run(self):
        backoff = 1
        while not self._stop:
            if not self.ip:               # pas de cible : on attend /api/connect
                state.connected = False
                await asyncio.sleep(0.3)
                continue
            try:
                async with websockets.connect(self.url, ping_interval=20, open_timeout=6) as ws:
                    self.ws = ws
                    state.connected = True
                    state.robot_ip = self.ip
                    backoff = 1
                    print(f"[robot] connecté à {self.url}")
                    await broadcast({"type": "link", "connected": True, "robot": self.ip})
                    # Certains événements ne sont poussés que toutes les ~10 s : on amorce
                    # le cache tout de suite pour que le front ne démarre pas sur du vide.
                    asyncio.create_task(self._prime())
                    async for raw in ws:
                        await self._on_message(raw)
            except Exception as e:
                if self.ip:
                    print(f"[robot] déconnecté ({type(e).__name__}: {e}) — nouvelle tentative dans {backoff}s")
            finally:
                self.ws = None
                if state.connected:
                    state.connected = False
                    # Ceinture ET bretelles : ce qui est levé DANS un `finally`
                    # échappe au `except` d'au-dessus et sort de la boucle —
                    # donc de la tâche, qui meurt sans un mot. Le lien au robot
                    # ne se rétablirait plus jamais. Rien de ce qui se passe
                    # côté navigateur ne doit pouvoir coûter ça.
                    try:
                        await broadcast({"type": "link", "connected": False})
                    except Exception as e:
                        print(f"[robot] diffusion de la coupure ignorée ({type(e).__name__}: {e})")
            if self._stop:
                break
            await asyncio.sleep(backoff)
            backoff = min(backoff * 2, 15)

    async def _prime(self):
        """Remplit le cache dès la connexion, sans attendre les événements lents."""
        await asyncio.sleep(0.3)
        # nouvelle liaison = on ne sait plus dans quelle posture est le robot.
        # Mieux vaut « inconnu » qu'une affirmation périmée.
        state.posture = None
        state.posture_source = None
        state.reset_vision()      # `frames` compte depuis CETTE connexion
        # L'humeur de reference n'est effacee que si l'on change de ROBOT :
        # une reconnexion au meme robot doit la conserver.
        if state.humeur_depart_ip and state.humeur_depart_ip != state.robot_ip:
            state.humeur_depart = {}
            state.humeur_depart_ip = None
        await broadcast({"type": "posture", "posture": None, "source": None})
        for rt, apply in (("get_lifecycle_states", None), ("get_status", None),
                          (CMD_GET_ROBOT_MODE, None)):
            try:
                r = await self.request(rt, timeout=4)
                if r.get("success"):
                    d = r.get("data", {})
                    if rt == "get_lifecycle_states":
                        state.nodes = d.get("nodes", [])
                    elif rt == CMD_GET_ROBOT_MODE:
                        state.modes["robot_mode"] = d.get("robot_mode")
                    else:
                        state.player.update(d)
                        await maj_posture(deduire_posture(d.get("file_path") or ""), "deduit")
            except Exception as e:
                print(f"[robot] amorçage « {rt} » ignoré : {e}")

    async def _on_message(self, raw: str):
        try:
            msg = json.loads(raw)
        except Exception:
            return
        mtype = msg.get("type")

        if mtype == "response":
            fut = self.pending.pop(msg.get("request_id", ""), None)
            if fut and not fut.done():
                fut.set_result(msg)
            return

        if mtype == "event":
            state.last_event_at = time.time()
            await apply_event(msg)
            return

        # ── Signalisation WebRTC (caméra) ──────────────────────────────────
        # Le flux vidéo est du WebRTC : la négociation passe par ce WebSocket,
        # mais la VIDÉO circule ensuite en pair-à-pair entre le navigateur et le
        # robot. Le helper ne peut donc que relayer la signalisation — il ne voit
        # jamais les images. On transmet tout ce qui n'est ni réponse ni
        # événement : `welcome` (qui attribue le client_id WebRTC), la réponse
        # SDP, et les candidats ICE du robot.
        await broadcast({"type": "robot_signal", "payload": msg})

    async def request(self, request_type: str, data: dict | None = None, timeout: float = 6.0) -> dict:
        if not self.ws:
            raise HTTPException(503, "Robot non connecté")
        rid = uuid.uuid4().hex[:12]
        fut: asyncio.Future = asyncio.get_running_loop().create_future()
        self.pending[rid] = fut
        await self.ws.send(json.dumps({"type": "request", "request_type": request_type,
                                       "request_id": rid, "data": data or {}}))
        try:
            return await asyncio.wait_for(fut, timeout)
        except asyncio.TimeoutError:
            self.pending.pop(rid, None)
            raise HTTPException(504, f"Le robot n'a pas répondu à « {request_type} »")


link: Optional[RobotLink] = None


# ═══════════════════════════ traitement des événements ═══════════════════════════
# ═══════════════ posture : déduite des actions réellement jouées ═══════════════
#
# CONSTAT VÉRIFIÉ sur le protocole (mock_robot.py reproduit le robot) : aucun
# événement WebSocket ne porte la posture. Le seul signal d'action est
# `behavior-status` → `engine.running` (1 Hz) et il NE CONTIENT PAS le nom du
# fichier. Ce nom ne s'obtient que par `get_status`, et seulement PENDANT la
# lecture (`file_path` est vidé à la fin).
#
# La posture réelle existe sur ROS (`/action_player/current_posture`) mais ce
# pont parle WebSocket, pas ROS : on ne peut donc pas la LIRE, seulement la
# DÉDUIRE. D'où `posture_source`, diffusé avec la posture : on dit toujours
# d'où l'on sait.

POSTURE_COUCHE = frozenset(("lie", "lay", "prone", "ground", "crouch",
                            "down", "rest", "sit"))
POSTURE_DEBOUT = frozenset(("stand", "returnposition", "idle"))


def _mots_action(nom: str) -> set:
    """Découpe un nom d'action en mots : séparateurs ET casse chameau.

    Indispensable, pas cosmétique : « returnPosition » CONTIENT la sous-chaîne
    « sit » (po-SIT-ion), et TOUS les noms d'action du firmware commencent par
    « stand_ ». Une comparaison par sous-chaîne classerait donc
    `stand_default_returnPosition_brief` comme couché — l'exact contraire.
    """
    base = nom.rsplit("/", 1)[-1]
    if base.lower().endswith(".avi"):
        base = base[:-4]
    coupe = re.sub(r"(?<=[a-z0-9])(?=[A-Z])", " ", base)
    return {m.lower() for m in re.split(r"[^A-Za-z0-9]+", coupe) if m}


def deduire_posture(nom: str) -> Optional[str]:
    """« ground » / « stand » d'après un nom d'action, None si indécidable.

    L'ordre compte : la famille COUCHÉE est testée en premier, puisque chaque
    nom commence par « stand_ » — sans quoi tout serait « debout ».
    """
    if not nom:
        return None
    mots = _mots_action(nom)
    if mots & POSTURE_COUCHE:
        return "ground"
    if mots & POSTURE_DEBOUT:
        return "stand"
    return None


async def maj_posture(posture: Optional[str], source: str):
    """Publie la posture et sa provenance vers tous les clients, si ça change."""
    if posture is None:
        return
    # une déduction qui CONFIRME une posture commandée ne dégrade pas la source
    if (posture == state.posture and source == "deduit"
            and state.posture_source == "commande"):
        return
    if posture == state.posture and source == state.posture_source:
        return
    state.posture = posture
    state.posture_source = source
    await broadcast({"type": "posture", "posture": posture, "source": source})


_action_en_cours = False
_sonde_en_vol = False


async def sonder_action_en_cours():
    """Demande QUELLE action joue, pour en déduire la posture.

    Déclenché par le front montant de `engine.running` — ce n'est donc pas de
    la scrutation périodique : c'est le flux qui pose la question, une fois.
    """
    global _sonde_en_vol
    if _sonde_en_vol or link is None:
        return
    _sonde_en_vol = True
    try:
        r = await link.request("get_status", timeout=3)
        if not r.get("success"):
            return
        d = r.get("data", {}) or {}
        if isinstance(d, dict):
            state.player.update(d)
            await maj_posture(deduire_posture(d.get("file_path") or ""), "deduit")
    except Exception as e:
        print(f"[posture] sonde ignorée : {e}")
    finally:
        _sonde_en_vol = False


async def apply_event(msg: dict):
    # ── Tolérance d'enveloppe (26/07) ───────────────────────────────────────
    # Tous les événements relevés sur le robot portent leur nom sous la clé
    # `event_type` (§7). Mais la doc §9 bis montre `vision-detection` sous la
    # clé `event` — et jusqu'ici ce code ne lisait QUE `event_type`, donc une
    # trame de cette seconde forme serait tombée dans le vide : aucune erreur,
    # aucun log, juste des compteurs vision qui ne bougent jamais. Panne
    # silencieuse, la pire à diagnostiquer.
    # On ne sait pas laquelle des deux formes le firmware émet réellement (la
    # capture ayant servi à la doc peut avoir été normalisée à la main), alors
    # on accepte les deux et on renormalise sur `event_type` en sortie : le
    # front ne voit qu'une seule forme, quoi qu'envoie le robot.
    et = msg.get("event_type") or msg.get("event")
    d = msg.get("data") or {}

    if et == "connection_info":
        state.server_info = d.get("server_info", {})

    elif et == "gait-trajectory":
        fv = d.get("filtered_velocity", {})
        state.velocity = {"vx": fv.get("linear_x", 0.0), "vy": fv.get("linear_y", 0.0),
                          "wz": fv.get("angular_z", 0.0)}

    elif et == "battery-status":
        pct = d.get("percentage")
        state.battery = {
            # le robot renvoie un RATIO 0-1 → on normalise en % pour le front
            "percent": round(pct * 100, 1) if isinstance(pct, (int, float)) else None,
            "voltage": d.get("voltage"), "current": d.get("current"),
            "temperature": d.get("temperature"), "charge": d.get("charge"),
            "capacity": d.get("capacity"), "status": d.get("power_supply_status"),
        }

    elif et == "motor-load":
        loads = d.get("loads", [])
        peak = max((abs(v) for v in loads), default=0)
        state.motors.update({"loads": loads, "peak": peak,
                             "unit": d.get("unit", "pwm_permille"),
                             "range": d.get("range", {"min": -1000, "max": 1000})})
        await check_safety(peak)

    elif et == "motor-temperature":
        # ⚠ Sur CE firmware, les quatre sondes renvoient 0 — elles sont muettes.
        # Et 0 ne veut pas dire « 0 °C » : ça veut dire « pas de mesure ». Le
        # helper transmet donc la valeur BRUTE, sans la filtrer ni la remplacer
        # par None : c'est au front de décider comment le dire (« sonde muette »).
        # Traduire ici reviendrait à masquer une donnée réelle si un firmware
        # ultérieur se met à publier de vraies températures.
        state.motors["temps"] = {k: d.get(k) for k in
                                 ("front_left", "front_right", "back_left", "back_right")}

    elif et == "emotion-update":
        state.emotion = {"state": d.get("emotion_state"), "valence": d.get("valence_value"),
                         "arousal": d.get("arousal_value"), "satiety": d.get("satiety_value"),
                         "fatigue": d.get("fatigue_status")}
        # La PREMIERE humeur recue fait foi : c'est l'etat d'avant nos
        # interventions, le seul qu'on puisse honnetement proposer de rendre.
        if not state.humeur_depart and state.emotion.get("valence") is not None:
            state.humeur_depart = dict(state.emotion)
            state.humeur_depart_ip = state.robot_ip

    elif et == "behavior-status":
        eng = d.get("engine", {})
        state.behavior = {"idle": eng.get("idle"), "intent": eng.get("intent"),
                          "running": eng.get("running"), "active_tree": eng.get("active_tree"),
                          "recent_events": eng.get("recent_events", [])}
        # une action démarre — la nôtre OU celle du comportement autonome :
        # on va demander laquelle, pour en déduire la posture
        global _action_en_cours
        tourne = bool(eng.get("running"))
        if tourne and not _action_en_cours:
            asyncio.create_task(sonder_action_en_cours())
        _action_en_cours = tourne

    elif et == "system_metrics":
        state.system = {"cpu_percent": d.get("cpu_percent"), "core_count": d.get("core_count"),
                        "load_avg": d.get("load_avg"), "disk": d.get("disk"),
                        "temperature": d.get("temperature"), "uptime": d.get("uptime"),
                        "wifi_signal": d.get("wifi_signal")}

    elif et == "network-status":
        state.network = {"ssid": d.get("ssid"), "ip": d.get("ip_address"),
                         "mac": d.get("mac_address"), "signal": d.get("signal_strength"),
                         "connected": d.get("is_connected")}

    elif et == "lifecycle_update":
        state.nodes = d.get("nodes", [])

    elif et == "vision-detection":
        # ── Chemin CHAUD : ~30 Hz. Tout ce qui est ici s'exécute 30 fois par
        # seconde, dans la boucle de lecture du WebSocket robot. Deux règles :
        #   1. O(1) — on écrase les compteurs de la dernière trame, on n'accumule
        #      rien qui grossirait avec le temps (seule la fenêtre de cadence
        #      garde des horodatages, et elle se purge d'elle-même sur 2 s).
        #   2. AUCUN broadcast supplémentaire, et surtout aucun `await` réseau :
        #      le relais générique en fin de fonction suffit déjà à pousser la
        #      trame au front, qui se charge du throttle d'affichage (§9 bis :
        #      stocker dans une ref, dessiner en requestAnimationFrame). Ajouter
        #      un second envoi doublerait le trafic pour rien, et attendre une
        #      réponse du robot ici bloquerait la boucle — même piège que trip().
        v = state.vision
        counts: dict[str, int] = {}
        for det in (d.get("detections") or []):
            # `class_name` est la nomenclature du modèle ; `type` est le repli
            # observé sur certaines trames. Une classe inconnue est comptée
            # telle quelle, sans liste blanche : c'est ainsi qu'on découvre ce
            # que le modèle embarqué sait vraiment détecter (§9 bis).
            nom = det.get("class_name") or det.get("type") or "inconnu"
            counts[nom] = counts.get(nom, 0) + 1
        v["counts"] = counts
        v["total"] = sum(counts.values())
        v["skeletons"] = len(d.get("skeletons") or [])
        v["frames"] += 1
        larg, haut = d.get("image_width"), d.get("image_height")
        if isinstance(larg, int) and larg > 0:
            v["image"]["width"] = larg
        if isinstance(haut, int) and haut > 0:
            v["image"]["height"] = haut
        # horodatage pour la cadence ; `active`/`hz`/`last_s` sont calculés à la
        # lecture (rafraichir_vision), pas ici.
        maintenant = time.time()
        if counts.get("hand"):
            state._hand_last_at = maintenant
        state._vision_last_at = maintenant
        state._vision_stamps.append(maintenant)
        while (state._vision_stamps
               and maintenant - state._vision_stamps[0] > VISION_HZ_FENETRE_S):
            state._vision_stamps.popleft()
        if "miroir" in _MODULES:              # O(1), ne lève jamais
            _MODULES["miroir"].miroir.noter(d)

    # La Boîte noire note ce qui passe, ici et nulle part ailleurs : un seul
    # point de captation, en aval du traitement et en amont du relais, donc
    # exactement ce que le navigateur reçoit. L'appel ne lève jamais (cf.
    # boite_noire.Enregistreur.noter) — la boucle de lecture du robot ne doit
    # pas pouvoir tomber à cause d'un enregistrement.
    if boite_noire is not None:
        boite_noire.enregistreur.noter(et, d)

    # relais normalisé vers le front
    await broadcast({"type": "event", "event_type": et, "data": d, "timestamp": msg.get("timestamp")})


# ═══════════════════════════ coupe-circuit moteurs ═══════════════════════════
_over_since: Optional[float] = None


async def check_safety(peak: int):
    """Coupe le mouvement si la charge reste au-dessus du seuil (signature d'une butée)."""
    global _over_since
    state.safety["peak"] = peak
    if not state.safety["enabled"] or state.safety["tripped"]:
        return

    if peak >= SAFETY_LOAD_THRESHOLD:
        if _over_since is None:
            _over_since = time.time()
        elif time.time() - _over_since >= SAFETY_SUSTAIN_S:
            await trip(f"Charge moteur {peak} ‰ maintenue plus de {SAFETY_SUSTAIN_S} s "
                       f"(seuil {SAFETY_LOAD_THRESHOLD} ‰)")
    else:
        _over_since = None


async def trip(reason: str):
    """
    Déclenchement du coupe-circuit.

    ⚠️ Cette fonction est appelée DEPUIS la boucle de lecture du WebSocket robot
    (motor-load → check_safety → trip). Il ne faut donc jamais y attendre une
    réponse du robot : la réponse transiterait par cette même boucle, qui est
    bloquée le temps de l'attente — interblocage, et alerte retardée de plusieurs
    secondes. On prévient donc le front d'abord, et on envoie l'arrêt dans une
    tâche séparée.
    """
    state.safety.update({"tripped": True, "reason": reason, "since": now_iso()})
    print(f"[SÉCURITÉ] {reason} → arrêt automatique")

    # 1) alerter immédiatement (aucun aller-retour réseau avant ceci)
    await broadcast({"type": "safety", "tripped": True, "reason": reason, "timestamp": now_iso()})

    # 2) couper le mouvement hors de la boucle de lecture
    asyncio.create_task(_emergency_stop())


async def robust_stop(tentatives: int = 6) -> bool:
    """
    Arrêt VÉRIFIÉ du robot.

    Constat terrain (25/07) : une commande d'arrêt unique ne suffit pas
    toujours — le robot a continué à reculer à 0,16 m/s plusieurs secondes
    après un `gait_control` à zéro. On répète donc l'ordre et on confirme
    l'arrêt sur la télémétrie (`gait-trajectory`, poussée à 10 Hz) avant de
    considérer le robot immobile.
    """
    if not (link and link.ws):
        return False
    for i in range(tentatives):
        try:
            await link.request(CMD_GAIT, {"linear_x": 0.0, "linear_y": 0.0, "angular_z": 0.0}, timeout=3)
            await link.request(CMD_STOP_ALL, {}, timeout=3)
        except Exception as e:
            print(f"[STOP] tentative {i+1}/{tentatives} : {e}")
        await asyncio.sleep(0.6)
        v = state.velocity
        if all(abs(float(v.get(k, 0.0))) < 0.005 for k in ("vx", "vy", "wz")):
            if i:
                print(f"[STOP] arrêt confirmé après {i+1} tentative(s)")
            return True
    print("[STOP] ⚠ vitesse toujours non nulle après "
          f"{tentatives} tentatives — vérifier le robot physiquement")
    await broadcast({"type": "safety", "tripped": True,
                     "reason": "Arrêt non confirmé par la télémétrie — vérifier le robot",
                     "timestamp": now_iso()})
    return False


async def _emergency_stop():
    ok = await robust_stop()
    print(f"[SÉCURITÉ] arrêt {'confirmé' if ok else 'NON CONFIRMÉ'}")


# ═══════════════════════════ API pour le front ═══════════════════════════
class MoveIn(BaseModel):
    vx: float = 0.0
    vy: float = 0.0
    wz: float = 0.0


class ActionIn(BaseModel):
    name: str


@asynccontextmanager
async def lifespan(app: FastAPI):
    task = asyncio.create_task(link.run())
    yield
    link._stop = True
    task.cancel()
    try:
        publieur.arreter()
    except Exception:
        pass


app = FastAPI(title=f"{APP_NAME} — Helper local", version=VERSION,
              description=(f"{APP_SHORT} — pont local entre le navigateur et le robot "
                           f"Hengbot Sirius.\n\n**{APP_NOTICE}** Travail de reverse "
                           f"engineering d'explorations360 ; l'application officielle "
                           f"du robot est celle de Hengbot."),
              lifespan=lifespan)
# v2.9.4 : les origines étaient ouvertes à TOUS (« * »). N'importe quel site
# ouvert dans le navigateur pouvait donc commander le robot par ce helper.
# L'interface est servie par le helper lui-même et n'a pas besoin de CORS ;
# on ne garde que les pages locales, pour le développement.
app.add_middleware(CORSMiddleware,
                   allow_origin_regex=r"https?://(localhost|127\.0\.0\.1)(:\d+)?",
                   allow_methods=["*"], allow_headers=["*"])


# Le CORS empêche un autre site de LIRE nos réponses ; il ne l'empêche pas
# d'ENVOYER. Une page quelconque pouvait encore déclencher les commandes sans
# corps (« debout », « annuler ») et ouvrir le WebSocket, que le CORS ne couvre
# pas. Ici on refuse à l'entrée, avant toute route :
#   · une origine qui n'est ni locale, ni la page que nous servons nous-mêmes
#     (le téléphone arrive par l'adresse du PC : origine et hôte concordent) ;
#   · un nom de domaine public dans Host : c'est la signature d'un « DNS
#     rebinding », un site qui fait pointer son propre nom vers 127.0.0.1.
# Un programme (le serveur MCP, un script) n'envoie pas d'origine : il passe.
_LOCAUX = ("localhost", "127.0.0.1", "::1")


def _hote(v: str) -> str:
    v = (v or "").strip().lower()
    if v.startswith("["):
        return v[1:].split("]")[0]
    return v.rsplit(":", 1)[0] if v.count(":") == 1 else v


def _hote_prive(h: str) -> bool:
    if h in _LOCAUX or "." not in h or h.endswith((".local", ".lan", ".home")):
        return True
    try:
        ipaddress.ip_address(h)
        return True
    except ValueError:
        return False


class GardeOrigine:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] in ("http", "websocket"):
            e = {k: v.decode("latin-1") for k, v in scope["headers"]
                 if k in (b"host", b"origin")}
            e = {(k.decode() if isinstance(k, bytes) else k): v for k, v in e.items()}
            hote, origine = e.get("host", ""), e.get("origin")
            bon = _hote_prive(_hote(hote))
            if bon and origine is not None:
                o = origine.split("://", 1)[-1]
                bon = "://" in origine and (_hote(o) in _LOCAUX
                                            or o.lower() == hote.lower())
            if not bon:
                if scope["type"] == "websocket":
                    await send({"type": "websocket.close", "code": 1008})
                else:
                    await JSONResponse(status_code=403, content={
                        "detail": "Origine refusée : seules les pages du Studio "
                                  "peuvent commander le robot."})(scope, receive, send)
                return
        await self.app(scope, receive, send)


# ═══════════════════════ pilotage par une IA (MCP) ═══════════════════════
# `sirius_mcp.py` traduit les demandes d'une IA en appels à cette API, et signe
# chaque appel d'un en-tête. Deux choses se décident ICI et pas chez lui, parce
# qu'un client se remplace : le MOUVEMENT est interdit tant qu'on ne l'a pas
# autorisé sur la page /pilote (et l'autorisation tombe avec le helper), et
# chaque appel est noté. L'arrêt, lui, n'est jamais refusé.
PILOTE_ENTETE = "x-studio360-outil"
PILOTE_MOUVEMENT = ("/api/move", "/api/step", "/api/action/play",
                    "/api/action/play_ex", "/api/posture", "/api/head",
                    "/api/reveil_debout", "/api/reset", "/api/recovery",
                    "/api/miroir", "/api/repos", "/api/head/center")
pilote = {"mouvement": False, "journal": deque(maxlen=40), "vu": None}


@app.middleware("http")
async def _pilote_filtre(request, suite):
    outil = request.headers.get(PILOTE_ENTETE)
    if not outil:
        return await suite(request)
    chemin = request.url.path
    pilote["vu"] = now_iso()
    refuse = (request.method != "GET" and chemin in PILOTE_MOUVEMENT
              and not pilote["mouvement"])
    # Une IA n'a rien à faire dans ces routes : ni s'autoriser elle-même, ni
    # lever la sécurité, ni toucher au Coffre.
    interdit = (request.method != "GET" and
                (chemin.startswith(("/api/pilote", "/api/safety", "/api/coffre"))))
    if refuse or interdit:
        code, r = 423, JSONResponse(status_code=423, content={"detail": (
            "Les mouvements ne sont pas autorisés. La personne doit cocher « Autoriser "
            "les mouvements » sur la page Pilotage par IA du Studio 360."
            if refuse else "Cette commande est réservée à la personne.")})
    else:
        r = await suite(request)
        code = r.status_code
    pilote["journal"].appendleft({"quand": now_iso(), "outil": outil[:40],
                                  "route": chemin, "code": code})
    return r


class ConnectIn(BaseModel):
    ip: str


@app.post("/api/connect")
async def connect(p: ConnectIn):
    """
    Change de robot À CHAUD. C'est ainsi que l'interface choisit l'adresse :
    on n'a plus besoin de la passer en ligne de commande au démarrage.
    """
    ip = p.ip.strip()
    if not ip:
        raise HTTPException(422, "Adresse IP vide")

    if link.ip == ip and link.ws is not None:
        return {"ok": True, "already": True, "robot_ip": ip, "connected": True}

    print(f"[robot] changement de cible → {ip}")
    await link.retarget(ip)

    # on laisse au lien le temps de s'établir avant de répondre
    for _ in range(30):                       # ~6 s max
        if state.connected:
            # …puis à l'amorçage d'aboutir, pour que l'interface ne s'ouvre pas
            # sur des champs vides (nœuds ROS, état du lecteur d'actions)
            for _ in range(12):               # ~2,4 s de plus, au plus
                if state.nodes:
                    break
                await asyncio.sleep(0.2)
            return {"ok": True, "robot_ip": ip, "connected": True,
                    "server_info": state.server_info, "nodes": len(state.nodes)}
        await asyncio.sleep(0.2)
    raise HTTPException(504, f"Impossible de joindre le robot {ip}. "
                             f"Vérifiez qu'il est allumé et sur le même réseau.")


@app.post("/api/disconnect")
async def disconnect():
    await link.retarget(None)
    return {"ok": True, "connected": False}


@app.get("/api/status")
async def get_status():
    return state.snapshot()


@app.get("/api/actions")
async def get_actions():
    r = await link.request("get_actions")
    if not r.get("success"):
        raise HTTPException(502, r.get("error", "échec"))
    d = r.get("data", {})
    return {"base_path": d.get("action_base_path"), "actions": d.get("actions", [])}


@app.get("/api/player")
async def get_player():
    r = await link.request("get_status")
    if r.get("success"):
        state.player = r.get("data", {})
    return state.player


@app.get("/api/nodes")
async def get_nodes():
    r = await link.request("get_lifecycle_states")
    return r.get("data", {}).get("nodes", state.nodes)


@app.post("/api/move")
async def move(p: MoveIn):
    if state.safety["tripped"]:
        raise HTTPException(423, f"Sécurité déclenchée : {state.safety['reason']}. "
                                 f"Réarmer via POST /api/safety/clear.")
    # 1) garde-fou a priori : jamais de consigne hors domaine physique
    v, notes = clamp_cmd(p.vx, p.vy, p.wz)
    # 2) conversion vers l'échelle normalisée attendue par le robot
    charge = to_normalized(v["vx"], v["vy"], v["wz"])
    r = await link.request(CMD_GAIT, charge)
    out = _wrap(r, CMD_GAIT)
    out["envoye"] = charge
    out["consigne_ms"] = v
    if notes:
        out["clamped"] = notes
    return out


@app.get("/api/limits")
async def limits():
    """Domaine de validité relevé sur le robot + géométrie de référence."""
    return {"limits": {k: {"min": a, "max": b} for k, (a, b) in LIMITS.items()},
            "geometry": GEOM,
            "robot_side_guards": {"joint_clamp_enabled": True, "ws_clamp_enabled": True,
                                  "joint_jump_thresh_rad": 0.5, "joint_max_rpm": 200},
            "attitude": {"bridage": HEAD_LIMITS, "seuil_visible": HEAD_SEUIL,
                         "verifie": "2026-09-02"},
            "source": "ros2 param dump /sirius_motion_control_node"}


# « RESET » — action et paramètres capturés sur l'interface officielle
ACTION_BASE_PATH = "/root/material/actions"
ACTION_RESET_FILE = ACTION_BASE_PATH + "/stand_default_returnPosition_brief.avi"
RESET_PRIORITY = 5      # priorité haute : sans elle l'action se fait écraser
RESET_TORQUE = 2047     # couple maximal, nécessaire pour se relever


@app.post("/api/reset")
async def reset():
    """
    Remet le robot debout (sortie de posture allongée).

    Reproduit exactement le bouton « Reset » du dashboard officiel : ce n'est
    pas `stand_default_idle` mais l'action `returnPosition`, jouée en priorité
    haute et à couple maximal — sinon le comportement en cours l'écrase et le
    robot reste couché.
    """
    r = await link.request(CMD_PLAY, {"file_path": ACTION_RESET_FILE, "loop": False,
                                      "priority": RESET_PRIORITY, "torque": RESET_TORQUE})
    if r.get("success"):
        # returnPosition remet debout : c'est une commande explicite, pas une déduction
        await maj_posture("stand", "commande")
    return _wrap(r, CMD_PLAY)


@app.post("/api/recovery")
async def recovery():
    """Redressement après chute."""
    r = await link.request(CMD_RECOVER, {})
    return _wrap(r, CMD_RECOVER)


@app.post("/api/reveil_debout")
async def reveil_debout():
    """
    Réveil + « figer debout », de façon ROBUSTE.

    Problème constaté (Phil) : au tout premier démarrage, après le réveil par
    balayage sur l'écran de la tête, un simple bouton « Debout » ne suffit pas —
    le robot se recouche ou se rendort. Deux causes, traitées ici dans l'ordre :

      1. le comportement autonome (priorité 1) rejoue ses propres actions et
         écrase le redressement → on le met en PAUSE et on coupe les actions
         aléatoires ;
      2. le balayage de l'écran bascule peut-être le robot en mode « desktop »
         (démarche bridée, posture instable) → on force le mode « ground ».

    Puis on joue returnPosition en priorité 5 / couple maxi, et on le REJOUE une
    fois après un court instant pour le tenir debout le temps que l'autonome soit
    bien retombé. Le tout premier réveil après mise sous tension exige, lui, le
    balayage physique — ça, aucune commande ne le remplace (cf. API §8).
    """
    etapes = []

    async def _tenter(cmd, data, cle):
        try:
            r = await link.request(cmd, data)
            etapes.append({"etape": cle, "ok": bool(r.get("success"))})
            return r
        except HTTPException as e:
            etapes.append({"etape": cle, "ok": False, "erreur": e.detail})
            return {}

    # 1. mode sol (au cas où le balayage aurait basculé en desktop)
    await _tenter(CMD_SET_ROBOT_MODE, {"robot_mode": "ground"}, "mode_ground")
    state.modes["robot_mode"] = "ground"
    # 2. couper l'autonome et les actions aléatoires qui écrasent le redressement
    await _tenter(CMD_BEHAVIOR_PAUSE, {"paused": True}, "autonome_pause")
    state.modes["autonomous"] = False
    await _tenter(CMD_RANDOM_ACTION, {"enabled": False}, "aleatoire_off")
    state.modes["random_action"] = False
    # 3. redressement tenu : returnPosition, priorité 5, couple maxi, rejoué
    debout = {"file_path": ACTION_RESET_FILE, "loop": False,
              "priority": RESET_PRIORITY, "torque": RESET_TORQUE}
    r = await _tenter(CMD_PLAY, debout, "debout")
    await asyncio.sleep(1.2)
    await _tenter(CMD_PLAY, debout, "debout_tenu")
    await maj_posture("stand", "commande")
    return {"ok": all(e["ok"] for e in etapes), "etapes": etapes,
            "note": "Si c'est le tout premier réveil après mise sous tension, "
                    "il faut d'abord balayer l'écran de la tête vers le haut — "
                    "aucune commande ne remplace ce geste."}


# ═══════════════════════════ posture debout / au sol ═══════════════════════════
#
# « Debout » est certain : c'est l'action du bouton Reset, capturée sur
# l'interface officielle (priorité 5, couple maxi — sinon le comportement en
# cours l'écrase).
#
# « Au sol » ne l'est pas : le nom du fichier d'action varie d'un firmware à
# l'autre et le nôtre est plus récent que le paquet dont on dispose. Plutôt que
# de coder en dur un nom qui n'existera peut-être pas, on CHERCHE dans la
# bibliothèque réelle du robot, par ordre de préférence, et on renvoie le nom
# retenu — ainsi l'interface peut l'afficher et on sait exactement ce qui a été
# joué.
GROUND_PREFERES = (          # noms exacts, essayés en premier
    "stand_default_lie_down", "stand_default_liedown", "lie_default_idle",
    "prone_default_idle", "stand_default_lay_down", "stand_default_down",
)
GROUND_MOTIFS = (            # sinon : motifs dans l'identifiant, du plus au moins sûr
    ("lie", "lay", "prone", "ground", "floor"),
    ("crouch", "down", "rest", "sleep"),
    ("sit",),
)


def _choisir_action_sol(actions: list[dict]) -> Optional[dict]:
    """Meilleure action « se coucher » disponible dans la bibliothèque du robot."""
    par_id: dict[str, dict] = {}
    for a in actions:
        for cle in ("id", "name"):
            v = a.get(cle)
            if isinstance(v, str) and v:
                par_id.setdefault(v.lower(), a)
    for nom in GROUND_PREFERES:
        if nom.lower() in par_id:
            return par_id[nom.lower()]
    for groupe in GROUND_MOTIFS:
        for ident, a in par_id.items():
            if any(m in ident for m in groupe):
                return a
    return None


class PostureIn(BaseModel):
    posture: str            # "stand" | "ground"


@app.post("/api/posture")
async def set_posture(p: PostureIn):
    """Bascule debout ↔ au sol, avec la même priorité que le bouton Reset."""
    cible = (p.posture or "").strip().lower()
    if cible not in ("stand", "ground"):
        raise HTTPException(422, "posture doit valoir 'stand' ou 'ground'.")

    if cible == "stand":
        r = await link.request(CMD_PLAY, {"file_path": ACTION_RESET_FILE, "loop": False,
                                          "priority": RESET_PRIORITY, "torque": RESET_TORQUE})
        out = _wrap(r, CMD_PLAY)
        await maj_posture("stand", "commande")
        out.update(posture="stand", action="stand_default_returnPosition_brief", verifie=True)
        return out

    # ── au sol : on cherche l'action dans la bibliothèque réelle
    lst = await link.request("get_actions")
    actions = lst.get("data", {}).get("actions", []) if lst.get("success") else []
    choix = _choisir_action_sol(actions)
    if choix is None:
        raise HTTPException(501, "Aucune action « se coucher » trouvée dans la bibliothèque du "
                                 "robot. Ouvre l'onglet Actions pour voir la liste complète : "
                                 "si tu repères la bonne, joue-la directement et dis-moi son nom.")
    chemin = choix.get("full_path") or choix.get("file") or choix.get("filename")
    charge: dict[str, Any] = {"loop": False, "priority": RESET_PRIORITY,
                              "torque": choix.get("torque") or RESET_TORQUE}
    if isinstance(chemin, str) and chemin.startswith("/"):
        charge["file_path"] = chemin
    else:
        charge["action_name"] = choix.get("name") or choix.get("id")
    r = await link.request(CMD_PLAY, charge)
    out = _wrap(r, CMD_PLAY)
    await maj_posture("ground", "commande")
    out.update(posture="ground", action=choix.get("id") or choix.get("name"),
               verifie=False,
               note="Action déduite de la bibliothèque du robot — à confirmer visuellement.")
    return out


# ═══════════════════════════════ tête ═══════════════════════════════
#
# `attitude_control` prend {body_pitch, body_yaw, head_pitch, …}. Les noms de
# champs sont désormais VÉRIFIÉS sur le robot (02/09/2026) : la variante corps
# bouge le corps, la variante tête bouge la tête. Voir le bloc de commentaire de
# CMD_ATTITUDE pour ce qui est établi et ce qui ne l'est pas.
#
# Le bridage reste volontairement plus étroit que le domaine déclaré
# (±0,524 rad) : les butées réelles de la machine ne sont pas connues, et on
# reste dans l'enveloppe relevée sur les actions du constructeur (tangage
# −0,335 à +0,261).
HEAD_LIMITS = {"yaw": 0.45, "pitch": 0.35}   # rad — ~26° et ~20°
HEAD_CHAMPS = {"head": ("head_yaw", "head_pitch"),
               "body": ("body_yaw", "body_pitch")}


class HeadIn(BaseModel):
    # Signes VÉRIFIÉS pour la cible « body » (02/09/2026, repère du robot) :
    #   yaw   > 0  →  le robot tourne vers SA gauche
    #   pitch > 0  →  il se penche vers L'AVANT
    # Pour la cible « head », le signe n'est PAS établi : les deux essais se
    # sont contredits, et le tangage de tête n'a jamais été essayé.
    yaw: float = 0.0        # rad
    pitch: float = 0.0      # rad
    cible: str = "head"     # "head" | "body"


@app.post("/api/head")
async def head(p: HeadIn):
    if state.safety["tripped"]:
        raise HTTPException(423, f"Sécurité déclenchée : {state.safety['reason']}.")
    cible = (p.cible or "head").strip().lower()
    if cible not in HEAD_CHAMPS:
        raise HTTPException(422, "cible doit valoir 'head' ou 'body'.")
    yaw = max(-HEAD_LIMITS["yaw"], min(HEAD_LIMITS["yaw"], float(p.yaw)))
    pitch = max(-HEAD_LIMITS["pitch"], min(HEAD_LIMITS["pitch"], float(p.pitch)))
    ky, kp = HEAD_CHAMPS[cible]
    charge = {ky: round(yaw, 4), kp: round(pitch, 4)}
    r = await link.request(CMD_ATTITUDE, charge)
    out = _wrap(r, CMD_ATTITUDE)
    state.head = {"yaw": yaw, "pitch": pitch, "cible": cible}
    out.update(envoye=charge, head=state.head, seuil_visible=HEAD_SEUIL[cible])
    # Sous le seuil relevé à l'œil, la commande PART mais ne se voit pas. On le
    # dit par un code que la page traduit, plutôt qu'une phrase française à
    # reconnaître : l'interface française lit le dictionnaire, jamais le HTML.
    if max(abs(yaw), abs(pitch)) > 0 and max(abs(yaw), abs(pitch)) < HEAD_SEUIL[cible]:
        out["avis_code"] = "sous_seuil_visible"
    return out


@app.post("/api/head/center")
async def head_center(p: Optional[HeadIn] = None):
    """Ramène la tête au neutre."""
    cible = (p.cible if p else "head") or "head"
    return await head(HeadIn(yaw=0.0, pitch=0.0, cible=cible))


@app.post("/api/action/play")
async def play(p: ActionIn):
    if state.safety["tripped"]:
        raise HTTPException(423, "Sécurité déclenchée — réarmer d'abord.")
    r = await link.request(CMD_PLAY, {"action_name": p.name})
    if r.get("success"):
        # on connaît le nom joué : la posture s'en DÉDUIT (elle n'est pas commandée)
        await maj_posture(deduire_posture(p.name), "deduit")
    return _wrap(r, CMD_PLAY)


class PlayExIn(BaseModel):
    name: str                       # nom de l'action (sans chemin ni extension)
    loop: bool = False              # boucler l'animation (l'éditeur d'enchaînements
                                    # boucle une anim le temps d'un bloc puis annule)
    priority: int = RESET_PRIORITY  # ≥5 : sinon écrasée par le comportement autonome
    torque: int = 0                 # 0 = laisse le couple par défaut de l'action


@app.post("/api/action/play_ex")
async def play_ex(p: PlayExIn):
    """
    Joue une action avec loop + priorité (forme file_path), pour l'éditeur
    d'enchaînements. `/api/action/play` classique ne transporte QUE le nom (pas
    de priorité), donc une action y est vite écrasée par l'autonome. Ici on
    reconstruit le chemin comme le bouton Reset et on force la priorité.
    """
    if state.safety["tripped"]:
        raise HTTPException(423, "Sécurité déclenchée — réarmer d'abord.")
    nom = (p.name or "").strip().strip("/")
    if not nom:
        raise HTTPException(422, "nom d'action vide.")
    data = {"file_path": "%s/%s.avi" % (ACTION_BASE_PATH, nom),
            "loop": bool(p.loop), "priority": int(p.priority)}
    if p.torque and p.torque > 0:
        data["torque"] = int(p.torque)
    r = await link.request(CMD_PLAY, data)
    if r.get("success"):
        await maj_posture(deduire_posture(nom), "deduit")
    return _wrap(r, CMD_PLAY)


@app.post("/api/action/cancel")
async def cancel():
    r = await link.request(CMD_CANCEL, {})
    return _wrap(r, CMD_CANCEL)


@app.post("/api/stop")
async def stop():
    """Arrêt immédiat et VÉRIFIÉ — autorisé même sécurité déclenchée."""
    if "miroir" in _MODULES:
        _MODULES["miroir"].miroir.couper("arret")
    ok = await robust_stop()
    return {"ok": ok, "confirmed": ok, "velocity": state.velocity,
            "message": "Arrêt confirmé par la télémétrie." if ok else
                       "⚠ Arrêt NON confirmé — vérifier le robot physiquement."}


# ═══════════════════════ modes & comportement ═══════════════════════
class BoolIn(BaseModel):
    enabled: bool


class RobotModeIn(BaseModel):
    mode: str


@app.get("/api/modes")
async def modes_get():
    """État courant des modes. `robot_mode` est relu sur le robot."""
    try:
        r = await link.request(CMD_GET_ROBOT_MODE, {}, timeout=4)
        if r.get("success"):
            state.modes["robot_mode"] = (r.get("data") or {}).get("robot_mode")
    except Exception:
        pass
    return state.modes


@app.post("/api/modes/autonomous")
async def mode_autonomous(p: BoolIn):
    """Mode autonome. Actif = le robot décide seul et peut annuler tes commandes."""
    r = await link.request(CMD_BEHAVIOR_PAUSE, {"paused": not p.enabled})
    out = _wrap(r, CMD_BEHAVIOR_PAUSE)
    state.modes["autonomous"] = p.enabled
    return out


@app.post("/api/modes/random")
async def mode_random(p: BoolIn):
    """Actions aléatoires au repos."""
    r = await link.request(CMD_RANDOM_ACTION, {"enabled": p.enabled})
    out = _wrap(r, CMD_RANDOM_ACTION)
    state.modes["random_action"] = p.enabled
    return out


@app.post("/api/modes/ai")
async def mode_ai(p: BoolIn):
    """Interaction IA (dialogue vocal)."""
    r = await link.request(CMD_AI, {"enabled": p.enabled})
    out = _wrap(r, CMD_AI)
    state.modes["ai"] = p.enabled
    return out


@app.post("/api/modes/voice")
async def mode_voice(p: BoolIn):
    """Déclenchement vocal (mot de réveil)."""
    r = await link.request(CMD_VOICE, {"enabled": p.enabled})
    out = _wrap(r, CMD_VOICE)
    state.modes["voice"] = p.enabled
    return out


@app.post("/api/modes/robot")
async def mode_robot(p: RobotModeIn):
    """
    Mode « sol » ou « bureau ».
    En mode bureau, le robot bride sa démarche : il piétine sans avancer.
    """
    if p.mode not in ROBOT_MODES:
        raise HTTPException(422, f"Mode inconnu : {p.mode}. Attendu : {' ou '.join(ROBOT_MODES)}")
    r = await link.request(CMD_SET_ROBOT_MODE, {"robot_mode": p.mode})
    out = _wrap(r, CMD_SET_ROBOT_MODE)
    state.modes["robot_mode"] = p.mode
    return out


@app.post("/api/camera")
async def camera(p: BoolIn):
    """
    Active/coupe le flux vidéo du robot.
    La négociation WebRTC se fait ensuite entre le NAVIGATEUR et le robot,
    relayée par le WebSocket du helper (voir ws_front).

    Conservée pour COMPATIBILITÉ : c'est exactement la même commande que
    POST /api/vision/detection (VISION_SET_DETECTION active d'un seul geste la
    vidéo ET la sortie du modèle de perception). Elle renseigne donc le même
    état — sans quoi couper la caméra par cette route laisserait l'interface
    croire que la détection tourne encore.
    """
    r = await link.request(CMD_VISION, {"enabled": p.enabled})
    out = _wrap(r, CMD_VISION)
    state.modes["detection"] = p.enabled
    return out


# ═══════════════════════ vision & protection thermique ═══════════════════════
#
# Note sur le coupe-circuit : ces trois routes NE sont volontairement PAS
# gardées par `state.safety["tripped"]`. La garde protège de ce qui FAIT BOUGER
# le robot (/api/move, /api/head, /api/action/play) ; couper une détection ou
# armer une protection thermique ne déplace rien, et interdire ces réglages
# pendant un déclenchement empêcherait justement de diagnostiquer la panne.
# Même politique que /api/modes/* et /api/camera, qui ne sont pas gardées non plus.

# ── suivi natif MAIN / VISAGE (bascule follow_hand / follow_face) ─────────────
# La bascule main<->visage est une commande ROS INTERNE (/face_tracker/control),
# non exposée par le WebSocket. On la déclenche en SSH avec une clé sans mot de
# passe (cf. README_suivi_cible.md). Le mode « tient » : un seul envoi suffit.
SSH_KEY = os.path.expanduser(os.environ.get("SIRIUS_SSH_KEY", "~/.ssh/sirius_key"))
_ROS_ENV = ("export ROS_DOMAIN_ID=33 ROS_LOCALHOST_ONLY=1 "
            "CYCLONEDDS_URI=file:///root/cyclonedds.xml "
            "RMW_IMPLEMENTATION=rmw_cyclonedds_cpp; "
            "source /opt/ros/humble/setup.bash; "
            "source /root/sirius_ros2/install/setup.bash")

class SuiviIn(BaseModel):
    mode: str                       # "hand" ou "face"
    ip: Optional[str] = None        # sinon l'IP du robot connecté

ROBOT_SCRIPT = """import sys,threading,time,rclpy
from std_msgs.msg import String
from ai_msgs.msg import Roi
flags={"hand":False,"face":False}
last=[0.0]
HOLD=1.2
def reader():
    for line in sys.stdin:
        w=line.strip()
        if w=="__quit__":
            rclpy.shutdown();return
        if w in ("hand_on","hand_off","face_on","face_off"):
            k,v=w.split("_");flags[k]=(v=="on")
rclpy.init()
node=rclpy.create_node("studio360_suivi")
pub=node.create_publisher(String,"/face_tracker/control",10)
node.create_subscription(Roi,"/hand_detection/roi",lambda m:last.__setitem__(0,time.time()),10)
st={"m":None}
def tick():
    present=(time.time()-last[0])<HOLD
    if flags["hand"] and present:m="hand"
    elif flags["face"]:m="face"
    elif flags["hand"]:m="hand"
    else:m=None
    if m is None:
        if st["m"] is not None:
            st["m"]=None
            mm=String();mm.data="disable";pub.publish(mm)
            print("MODE disable",file=sys.stderr,flush=True)
        return
    d={"hand":"follow_hand","face":"follow_face"}[m]
    mm=String();mm.data=d;pub.publish(mm)
    if m!=st["m"]:
        st["m"]=m
        print("MODE",d,file=sys.stderr,flush=True)
node.create_timer(0.3,tick)
threading.Thread(target=reader,daemon=True).start()
print("READY",file=sys.stderr,flush=True)
rclpy.spin(node)
"""

class PublieurPersistant:
    """Tient un noeud ROS a bord via UNE connexion SSH ouverte : il publie sur
    /face_tracker/control et fait le repli main<->visage instantanement (il
    s abonne lui-meme a /hand_detection/roi). Le helper n envoie que des flags
    hand_on/off et face_on/off. Le noeud meurt a la fermeture du helper."""
    def __init__(self):
        self.proc=None; self.lock=threading.Lock(); self.pret=False; self.log=""
    def _demarrer(self, ip):
        if self.proc and self.proc.poll() is None:
            return
        if not os.path.exists(SSH_KEY):
            raise HTTPException(500, f"Cle SSH introuvable : {SSH_KEY} (voir README_suivi_cible.md).")
        remote = _ROS_ENV + "; python3 -u -c \'" + ROBOT_SCRIPT + "\'"
        args = ["ssh","-i",SSH_KEY,"-o","BatchMode=yes","-o","ConnectTimeout=6",
                "-o","StrictHostKeyChecking=accept-new","-o","ServerAliveInterval=15",
                f"root@{ip}", remote]
        self.pret=False
        self.proc=subprocess.Popen(args, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL,
                                   stderr=subprocess.PIPE, text=True, bufsize=1)
        threading.Thread(target=self._lire, daemon=True).start()
    def _lire(self):
        pr=self.proc
        try:
            for line in pr.stderr:
                self.log=line.strip()
                if "READY" in line: self.pret=True
        except Exception:
            pass
    def envoyer(self, flag, ip):
        with self.lock:
            try:
                self._demarrer(ip)
                self.proc.stdin.write(flag+"\n"); self.proc.stdin.flush()
                return True
            except HTTPException:
                raise
            except Exception as e:
                self.log=f"err:{e}"; return False
    def arreter(self):
        with self.lock:
            if self.proc and self.proc.poll() is None:
                try: self.proc.stdin.write("__quit__\n"); self.proc.stdin.flush()
                except Exception: pass
                try: self.proc.terminate()
                except Exception: pass

publieur = PublieurPersistant()


class SuiviConfigIn(BaseModel):
    face: Optional[bool] = None
    hand: Optional[bool] = None

@app.post("/api/vision/suivi/config")
async def vision_suivi_config(p: SuiviConfigIn):
    """Active/desactive les deux suivis (visage / main). Priorite main, repli visage.
    Le repli est fait a bord, en temps reel, par le noeud persistant."""
    if p.face is not None: state.suivi["face"]=bool(p.face)
    if p.hand is not None: state.suivi["hand"]=bool(p.hand)
    ip=(state.robot_ip or "").strip()
    if not ip:
        raise HTTPException(409,"IP du robot inconnue : connecte-toi d abord.")
    # actionnement du tracker (VISION_SET_FACE_TRACKING) : suit notre etat, pour
    # que le suivi reprenne toujours au clic (independamment de l ancien bouton app)
    actif = state.suivi["face"] or state.suivi["hand"]
    try:
        await link.request(CMD_FACE_TRACK, {"enabled": actif})
        state.modes["face_tracking"] = actif
    except Exception:
        pass
    def _push():
        publieur.envoyer("hand_on" if state.suivi["hand"] else "hand_off", ip)
        publieur.envoyer("face_on" if state.suivi["face"] else "face_off", ip)
    await asyncio.get_event_loop().run_in_executor(None, _push)
    return {"ok":True,"suivi":dict(state.suivi),"pret":publieur.pret,"log":publieur.log}

@app.post("/api/vision/suivi")
async def vision_suivi(p: SuiviIn):
    """Compat / bidouilleur : mode 'hand' | 'face' | 'off'."""
    mode=(p.mode or "").strip().lower()
    if mode not in ("hand","face","off"):
        raise HTTPException(422,"mode doit valoir 'hand', 'face' ou 'off'.")
    return await vision_suivi_config(SuiviConfigIn(hand=(mode=="hand"), face=(mode=="face")))

@app.get("/api/vision/suivi")
async def vision_suivi_get():
    return {"suivi":dict(state.suivi),"pret":publieur.pret,"log":publieur.log}


# ── v2.9.0 ── capteur de distance : disponibilité réelle ─────────────────────
# Le firmware 2.5.5 DÉSACTIVE le télémètre au démarrage (setAvoidOff, mode=OFF).
# La route REST existe et répond 200, mais les 16 canaux sont invalides. On ne
# devine pas : on lit, et on laisse l'interface dire la vérité à l'utilisateur.
# Vérifié le 01/09/2026 — voir docs/VERIF_MACHINE_20260901_tof_coupe.md

@app.get("/api/tof")
async def tof_etat():
    """Grille ToF 4x4 lue sur le REST du robot, avec un verdict de disponibilité.

    Renvoie toujours 200 : l'indisponibilité du capteur est une information,
    pas une erreur de l'outil.
    """
    if not state.robot_ip:
        return {"disponible": False, "motif": "robot_non_connecte",
                "explication": "Connecte-toi au robot d'abord.", "grille": None}
    url = f"http://{state.robot_ip}:{ROBOT_REST_PORT}/api/v1/sensor/tof"
    try:
        async with httpx.AsyncClient(timeout=6) as c:
            r = await c.get(url)
    except Exception as e:
        return {"disponible": False, "motif": "route_injoignable",
                "explication": f"La route /api/v1/sensor/tof est injoignable ({e}).",
                "grille": None}
    if r.status_code == 404:
        return {"disponible": False, "motif": "route_absente",
                "explication": ("Ce firmware n'expose pas /api/v1/sensor/tof. "
                                "Le capteur reste lisible a bord, sur ROS."),
                "grille": None}
    d = _json_or_text(r)
    grille = (d.get("data") or {}).get("distances_2d")
    valides = 0
    if isinstance(grille, list):
        for ligne in grille:
            for cell in (ligne or []):
                if isinstance(cell, dict) and cell.get("valid"):
                    valides += 1
    if valides == 0:
        return {
            "disponible": False, "motif": "telemetre_coupe", "valides": 0,
            "explication": (
                "Le capteur de distance est present et la route repond, mais il ne "
                "renvoie aucune mesure : les 16 canaux sont invalides. Sur firmware "
                "2.5.5, le pilote bas niveau desactive l'evitement ToF a chaque "
                "demarrage (setAvoidOff, mode=OFF), et aucun chemin de reactivation "
                "n'existe dans ce firmware. La Deambulation est donc SUSPENDUE par "
                "le firmware : elle n'est pas perimee, et remarcherait telle quelle "
                "si le capteur revenait. Verifie le 01/09/2026 sur firmware 2.5.5."),
            "grille": grille, "brut": d}
    return {"disponible": True, "motif": "ok", "valides": valides,
            "explication": "", "grille": grille, "brut": d}


# ── v2.9.0 ── visage : animations sur l'écran du robot ───────────────────────
# Les yeux ne sont PAS pilotables par le canal UDP (resultat negatif de juillet,
# toujours valable) et le rig de calques n'est plus consomme par le firmware.
# En revanche l'ecran joue un GIF ou un Lottie arbitraire, par service ROS.
# Verifie par essai reussi le 01/09/2026 — voir docs/CONTROLE_VISAGE_20260901.md

def _ssh_once(ip: str, commande: str, secondes: int = 25) -> str:
    """Execute une commande sur le robot en SSH et rend sa sortie.

    BLOQUANT. Ne JAMAIS appeler directement depuis une route `async def` :
    subprocess.run gele la boucle d'evenements pendant toute la duree du SSH
    (jusqu'a 25 s), et avec elle le relais WebSocket, les etats poussés et
    l'interface entiere. Symptome vu le 02/09 : le Studio se fige au clic.
    Depuis une route asynchrone, passer par `_ssh` ci-dessous.
    """
    if not os.path.exists(SSH_KEY):
        raise HTTPException(500, f"Cle SSH introuvable : {SSH_KEY} (voir README_suivi_cible.md).")
    args = ["ssh", "-i", SSH_KEY, "-o", "BatchMode=yes", "-o", "ConnectTimeout=6",
            "-o", "StrictHostKeyChecking=accept-new", f"root@{ip}", commande]
    try:
        r = subprocess.run(args, capture_output=True, text=True, timeout=secondes)
    except subprocess.TimeoutExpired:
        raise HTTPException(504, "Le robot n'a pas repondu (SSH).")
    return (r.stdout or "") + (r.stderr or "")


async def _ssh(ip: str, commande: str, secondes: int = 25) -> str:
    """La meme chose, sans geler la boucle : le SSH part dans un fil.

    C'est la forme a utiliser dans toute route `async def`. Le cout est le meme
    pour l'appelant ; ce qui change, c'est que le reste du helper continue de
    vivre pendant l'aller-retour.
    """
    return await asyncio.to_thread(_ssh_once, ip, commande, secondes)


def _ssh_args(ip: str) -> list:
    if not os.path.exists(SSH_KEY):
        raise HTTPException(500, f"Cle SSH introuvable : {SSH_KEY} (voir README_suivi_cible.md).")
    return ["ssh", "-i", SSH_KEY, "-o", "BatchMode=yes", "-o", "ConnectTimeout=6",
            "-o", "StrictHostKeyChecking=accept-new", f"root@{ip}"]


def _ssh_envoie_once(ip: str, contenu: bytes, chemin: str, secondes: int = 60):
    """Dépose un fichier sur le robot, et PROUVE qu'il est arrivé entier.

    Écriture à côté, empreinte relue sur le robot, puis renommage : un transfert
    coupé ne laisse jamais un fichier tronqué sous le vrai nom. `chemin` est
    construit par le kit à partir d'un nom en liste blanche, jamais reçu tel quel.
    """
    if not re.match(r"^/[A-Za-z0-9_./-]+$", chemin) or ".." in chemin:
        raise HTTPException(422, "Chemin de dépôt refusé.")
    distant = (f"mkdir -p {os.path.dirname(chemin)} && cat > {chemin}.part && "
               f"md5sum {chemin}.part")
    try:
        r = subprocess.run(_ssh_args(ip) + [distant], input=contenu,
                           capture_output=True, timeout=secondes)
    except subprocess.TimeoutExpired:
        raise HTTPException(504, "Le robot n'a pas repondu (SSH).")
    attendu = hashlib.md5(contenu).hexdigest()
    if r.returncode != 0 or attendu not in r.stdout.decode("utf-8", "replace"):
        raise HTTPException(502, "Dépôt sur le robot échoué : "
                            + r.stderr.decode("utf-8", "replace").strip()[-200:])
    r = subprocess.run(_ssh_args(ip) + [f"mv -f {chemin}.part {chemin}"],
                       stdin=subprocess.DEVNULL, capture_output=True, timeout=25)
    if r.returncode != 0:
        raise HTTPException(502, "Dépôt sur le robot échoué au renommage.")


async def _ssh_envoie(ip: str, contenu: bytes, chemin: str):
    await asyncio.to_thread(_ssh_envoie_once, ip, contenu, chemin)


# `ros2 service call` IMPRIME sa reponse puis reste en vie plusieurs secondes
# avant de rendre la main (mesure du 02/09 : 13,5 s pour un appel dont la
# reponse etait la en une seconde). En sortant par `grep -m1`, le tube se ferme
# des la ligne utile et le processus est coupe net : l'appel passe de ~13 s a
# ~2 s. Le `timeout` reste en filet de securite.
_ROS_FIN = " 2>&1 | grep -m1 -E 'success=(True|False)|success: (true|false)'"

class VisageIn(BaseModel):
    chemin: str                      # chemin ABSOLU sur le robot
    boucle: bool = True
    masquer_calque: bool = True      # hide_eye_layer : allege la charge CPU


@app.get("/api/visage/animations")
async def visage_animations():
    """Liste les GIF et Lottie presents sur le robot (officiels + utilisateur)."""
    ip = (state.robot_ip or "").strip()
    if not ip:
        raise HTTPException(409, "IP du robot inconnue : connecte-toi d'abord.")
    sortie = await _ssh(ip, "ls -1 /root/material/gif/*.gif /root/material/lottie/*.json "
                           "/userdata/gif/*.gif /userdata/lottie/*.json 2>/dev/null")
    gifs, lotties = [], []
    for l in sortie.splitlines():
        l = l.strip()
        if l.endswith(".gif"):
            gifs.append(l)
        elif l.endswith(".json"):
            lotties.append(l)
    return {"ok": True, "gif": gifs, "lottie": lotties}


@app.post("/api/visage/jouer")
async def visage_jouer(p: VisageIn):
    """Affiche un GIF ou un Lottie sur le visage du robot.

    ECRAN SEULEMENT : aucun moteur, aucun son. Les services d'ecran ne sont pas
    exposes sur le reseau : on passe par SSH, comme pour le suivi de la main.
    """
    ip = (state.robot_ip or "").strip()
    if not ip:
        raise HTTPException(409, "IP du robot inconnue : connecte-toi d'abord.")
    chemin = (p.chemin or "").strip()
    if not chemin.startswith("/") or "'" in chemin or '"' in chemin or "$" in chemin:
        raise HTTPException(422, "Chemin absolu attendu, sans guillemet ni $.")
    masque = "true" if p.masquer_calque else "false"
    # Par le pont d'abord : 5 ms au lieu de 13 s (mesure du 02/09).
    if chemin.endswith(".gif"):
        par_pont = await _pont_appel(ip, "visage.gif", {
            "file_name": "", "absolute_path": chemin, "x": -1, "y": -1,
            "width": 0, "height": 0, "loop_count": 0 if p.boucle else 1,
            "hide_eye_layer": bool(p.masquer_calque)})
    elif chemin.endswith(".json"):
        par_pont = await _pont_appel(ip, "visage.lottie", {
            "file_path": chemin, "x": -1, "y": -1, "width": 0, "height": 0,
            "loop": bool(p.boucle), "bg_color": 0, "bg_opacity": 0,
            "hide_eye_layer": bool(p.masquer_calque)})
    else:
        par_pont = None
    if par_pont is not None:
        return {"ok": bool(par_pont.get("success")), "chemin": chemin,
                "voie": "pont", "sortie": json.dumps(par_pont, ensure_ascii=False)}

    guillemet = chr(34)
    if chemin.endswith(".gif"):
        req = ("{file_name: '', absolute_path: '" + chemin + "', x: -1, y: -1, "
               "width: 0, height: 0, loop_count: " + ("0" if p.boucle else "1")
               + ", hide_eye_layer: " + masque + "}")
        cmd = (_ROS_ENV + "; timeout 12 ros2 service call /lvgl_gui_node/play_gif "
               "lvgl_ros2_gui/srv/PlayGif " + guillemet + req + guillemet + _ROS_FIN)
    elif chemin.endswith(".json"):
        req = ("{file_path: '" + chemin + "', x: -1, y: -1, width: 0, height: 0, "
               "loop: " + ("true" if p.boucle else "false")
               + ", bg_color: 0, bg_opacity: 0, hide_eye_layer: " + masque + "}")
        cmd = (_ROS_ENV + "; timeout 12 ros2 service call /lvgl_gui_node/play_lottie "
               "lvgl_ros2_gui/srv/PlayLottie " + guillemet + req + guillemet + _ROS_FIN)
    else:
        raise HTTPException(422, "Seuls les fichiers .gif et .json (Lottie) sont acceptes.")
    sortie = await _ssh(ip, cmd)
    ok = "success=True" in sortie
    return {"ok": ok, "chemin": chemin, "voie": "ssh",
            "sortie": sortie.strip()[-600:]}


@app.post("/api/visage/stop")
async def visage_stop():
    """Arrete toute animation et rend l'ecran a l'animation d'attente du robot."""
    ip = (state.robot_ip or "").strip()
    if not ip:
        raise HTTPException(409, "IP du robot inconnue : connecte-toi d'abord.")
    a = await _pont_appel(ip, "visage.stop_gif", {"gif_id": ""})
    b = await _pont_appel(ip, "visage.stop_lottie", {})
    if a is not None or b is not None:
        return {"ok": True, "voie": "pont",
                "sortie": json.dumps({"gif": a, "lottie": b}, ensure_ascii=False)}
    g = chr(34)
    cmd = (_ROS_ENV
           + "; timeout 12 ros2 service call /lvgl_gui_node/stop_gif lvgl_ros2_gui/srv/StopGif "
           + g + "{gif_id: ''}" + g + _ROS_FIN
           + "; timeout 12 ros2 service call /lvgl_gui_node/stop_lottie lvgl_ros2_gui/srv/StopLottie "
           + g + "{}" + g + _ROS_FIN)
    sortie = await _ssh(ip, cmd)
    return {"ok": True, "voie": "ssh", "sortie": sortie.strip()[-400:]}


# ── v2.9.2 ── perception : ce que le robot croit percevoir ───────────────────
# PIEGE VERIFIE LE 02/09/2026 : GET /api/v1/vision/faces rend 503 quand elle ne
# voit AUCUN visage, et 200 avec count:1 des qu'un visage entre dans le champ.
# Le 503 n'est donc PAS une indisponibilite de service : c'est un resultat vide
# mal code. Sa route soeur /vision/gestures rend, elle, 200 count:0 correctement.
# Le service s'abonne au topic a la demande, attend une trame, et rend
# l'expiration de l'attente en 503 (journal : "abonnement cree" / "libere").
# On neutralise ce defaut ici : le Studio ne doit jamais griser une fonction qui
# marche. Voir docs/VERIF_MACHINE_20260902_disponibilite_reelle.md

_VISION_ROUTES = (
    ("visages", "faces"),
    ("gestes", "gestures"),
    ("objets", "objects"),
)


async def _vision_une(c, ip: str, chemin: str) -> dict:
    """Lit une route de vision du robot. Rend toujours un dict, jamais d'exception.

    Le 503 est traduit en 'zero resultat' avec une note explicite : c'est le
    defaut du firmware, pas une panne.
    """
    url = f"http://{ip}:{ROBOT_REST_PORT}/api/v1/vision/{chemin}"
    try:
        r = await c.get(url)
    except Exception as e:
        return {"nombre": None, "etat": "injoignable", "note": str(e)[:160]}
    if r.status_code == 503:
        # Le helper ne renvoie plus une phrase francaise que la page devrait
        # reconnaitre : il renvoie un CODE, et la page le traduit. Regle posee
        # le 02/09, appliquee ici le 06/09 apres qu'une capture anglaise ait
        # montre cette phrase en francais.
        return {"nombre": 0, "etat": "vide", "note_code": "vision_503_vide"}
    if r.status_code != 200:
        return {"nombre": None, "etat": "erreur", "note": f"HTTP {r.status_code}"}
    d = _json_or_text(r)
    data = d.get("data") if isinstance(d, dict) else None
    data = data if isinstance(data, dict) else {}
    n = data.get("count")
    if not isinstance(n, int):
        for cle in ("faces", "gestures", "objects"):
            v = data.get(cle)
            if isinstance(v, list):
                n = len(v)
                break
    return {"nombre": n, "etat": ("vu" if (n or 0) > 0 else "vide"),
            "note": "", "brut": data}


# ── v2.9.2 ── le pont HTTP vers ROS ─────────────────────────────────────────
# Mesure du 02/09 sur le robot : `ros2 service call` coute 13 000 ms par appel
# (un processus Python complet qui refait la decouverte DDS), un client rclpy
# garde en vie coute 5 ms. D'ou `pont_ros.py`, a deposer sur le robot.
#
# Le kit N'EXIGE PAS le pont : s'il n'est pas la, on retombe sur le SSH, plus
# lent mais fonctionnel. C'est la meme politique que pour la Deambulation —
# une fonction qui demande un depot sur le robot doit le dire, pas le supposer.

PONT_PORT = 8791
_pont_vu: dict = {"ip": None, "present": False, "verifie_a": 0.0}


async def _pont_dispo(ip: str) -> bool:
    """Le pont tourne-t-il sur ce robot ? Reponse mise en cache 20 s."""
    maintenant = time.monotonic()
    if (_pont_vu["ip"] == ip and _pont_vu["verifie_a"]
            and maintenant - _pont_vu["verifie_a"] < 20):
        return bool(_pont_vu["present"])
    present = False
    try:
        async with httpx.AsyncClient(timeout=1.5) as c:
            r = await c.get(f"http://{ip}:{PONT_PORT}/sante")
            present = r.status_code == 200
    except Exception:
        present = False
    _pont_vu.update({"ip": ip, "present": present, "verifie_a": maintenant})
    return present


async def _pont_appel(ip: str, service: str, champs: dict) -> Optional[dict]:
    """Appelle un service ROS par le pont. Rend None si le pont n'est pas la."""
    if not await _pont_dispo(ip):
        return None
    try:
        async with httpx.AsyncClient(timeout=12) as c:
            r = await c.post(f"http://{ip}:{PONT_PORT}/appel",
                             json={"service": service, "champs": champs})
        return r.json()
    except Exception:
        # Le pont a repondu il y a moins de 20 s puis a disparu : on oublie ce
        # qu'on croyait savoir, et l'appelant retombera sur le SSH.
        _pont_vu.update({"present": False, "verifie_a": 0.0})
        return None


@app.get("/api/pont")
async def pont_etat():
    """Le pont ROS tourne-t-il sur le robot ? Renvoie toujours 200."""
    ip = (state.robot_ip or "").strip()
    if not ip:
        return {"present": False, "motif": "robot_non_connecte", "sante": None}
    try:
        async with httpx.AsyncClient(timeout=2) as c:
            r = await c.get(f"http://{ip}:{PONT_PORT}/sante")
        if r.status_code == 200:
            _pont_vu.update({"ip": ip, "present": True, "verifie_a": time.monotonic()})
            return {"present": True, "motif": "ok", "sante": r.json()}
    except Exception:
        pass
    _pont_vu.update({"ip": ip, "present": False, "verifie_a": time.monotonic()})
    return {"present": False, "motif": "absent",
            "explication": ("Le pont n'est pas lance sur le robot. Le kit fonctionne "
                            "quand meme, en passant par SSH — comptez une dizaine de "
                            "secondes par appel au lieu de quelques millisecondes. "
                            "Depot : scp pont_ros.py root@<IP>:/root/  puis  "
                            "python3 /root/pont_ros.py"),
            "sante": None}


# ── v2.9.2 ── le pont d'humeur ───────────────────────────────────────────────
# Le modele emotionnel du Sirius est adressable de l'exterieur : verifie le
# 02/09/2026 (voir docs/VERIF_MACHINE_20260902_humeur.md). On passe par la porte
# que le constructeur designe lui-meme comme la bonne, dans le commentaire de
# son propre service :
#
#   /character/adjust  (sirius_msg/srv/AdjustState)
#   « CharacterState est la source unique de verite ; le bornage, la semantique
#     de gel et les chaines de conversion sont entre les mains de
#     character_state. L'arbre ne fait que proposer ; c'est la source d'autorite
#     qui decide comment la valeur change. »
#
# Pourquoi celle-la et pas /emotion_manager/adjust_emotion, qui marche aussi :
# elle est BORNEE PAR LE FIRMWARE (50 par appel, mesure) et elle DIT quand elle
# borne. Un outil exterieur ne peut donc pas mettre le robot dans un etat
# aberrant, meme en cas de bug de notre cote.
#
# La lecture ne passe PAS par SSH : l'humeur arrive deja sur le WebSocket
# (evenement emotion-update) et vit dans state.emotion.

_HUMEUR_CLES = ("valence", "arousal", "satiety", "hunger", "thirst",
                "pee_desire", "poop_desire")

# Messages du firmware, en chinois. On traduit ce qu'on a RELEVE, et on laisse
# passer le reste tel quel plutot que d'inventer une traduction.
_HUMEUR_MSG = {
    "ok": "ok",
    "未知状态量": "clé inconnue",
    "已钳制到": "borné à",
    "单次上限": "plafond par appel",
}


def _humeur_traduit(msg: str) -> str:
    """Rend le message du robot lisible sans en perdre les chiffres."""
    if not msg:
        return ""
    sortie = msg
    for zh, fr in _HUMEUR_MSG.items():
        sortie = sortie.replace(zh, fr)
    return sortie.replace("（", " (").replace("）", ")")


class HumeurIn(BaseModel):
    cle: str                       # valence / arousal / satiety / ...
    delta: float                   # borné par le firmware, pas par nous


@app.get("/api/humeur")
async def humeur_etat():
    """L'humeur courante, telle que le robot la pousse — aucune lecture SSH.

    `depart` est la valeur relevée à la connexion : c'est elle qu'on propose de
    rendre. Tant qu'elle est absente, le kit ne propose aucune restitution : il
    ne rend que ce qu'il a vraiment vu.
    """
    return {"courante": state.emotion or {},
            "depart": state.humeur_depart or {},
            "cles": list(_HUMEUR_CLES)}


@app.post("/api/humeur/depart")
async def humeur_depart_redefinir():
    """Prend l'humeur courante comme nouvelle référence à rendre.

    Utile quand on veut repartir d'un état choisi plutôt que de celui qui se
    trouvait là au premier contact.
    """
    if not state.emotion or state.emotion.get("valence") is None:
        raise HTTPException(409, "Aucune humeur reçue du robot pour l'instant.")
    state.humeur_depart = dict(state.emotion)
    state.humeur_depart_ip = state.robot_ip
    return {"ok": True, "depart": state.humeur_depart}


@app.post("/api/humeur")
async def humeur_ajuste(p: HumeurIn):
    """Ajuste une grandeur de l'état du personnage, par la porte du firmware.

    Aucun moteur, aucun son : que des valeurs internes. Le bornage est fait par
    le robot, et son message est rendu tel quel (traduit, chiffres intacts).
    """
    ip = (state.robot_ip or "").strip()
    if not ip:
        raise HTTPException(409, "IP du robot inconnue : connecte-toi d'abord.")
    cle = (p.cle or "").strip()
    if cle not in _HUMEUR_CLES:
        raise HTTPException(422, f"Clé inconnue : {cle}. Attendu : {', '.join(_HUMEUR_CLES)}")
    try:
        delta = float(p.delta)
    except (TypeError, ValueError):
        raise HTTPException(422, "Delta numérique attendu.")
    if not (-100.0 <= delta <= 100.0):
        raise HTTPException(422, "Delta hors de [-100, 100].")

    # Par le pont si le robot le fait tourner (quelques ms), par SSH sinon
    # (une dizaine de secondes). Le resultat est le meme ; seul le delai change.
    voie, ok, msg, valeur = "pont", False, "", None
    par_pont = await _pont_appel(ip, "character.adjust", {"key": cle, "delta": delta})
    if par_pont is not None:
        ok = bool(par_pont.get("success"))
        msg = _humeur_traduit(str(par_pont.get("message") or ""))
        v = par_pont.get("new_value")
        valeur = float(v) if isinstance(v, (int, float)) else None
        sortie = json.dumps(par_pont, ensure_ascii=False)
    else:
        voie = "ssh"
        g = chr(34)
        requete = "{key: '" + cle + "', delta: " + repr(delta) + "}"
        cmd = (_ROS_ENV + "; timeout 12 ros2 service call /character/adjust "
               "sirius_msg/srv/AdjustState " + g + requete + g + _ROS_FIN)
        sortie = await _ssh(ip, cmd, secondes=25)
        ok = "success=True" in sortie
        m = re.search(r"message='([^']*)'", sortie)
        if m:
            msg = _humeur_traduit(m.group(1))
        m = re.search(r"new_value=(-?\d+(?:\.\d+)?)", sortie)
        if m:
            valeur = float(m.group(1))
    borne = "borné à" in msg
    return {"ok": ok, "cle": cle, "delta": delta, "valeur": valeur,
            "message": msg, "borne": borne, "voie": voie,
            "explication": ("Le firmware borne chaque appel (50 mesuré le 02/09) : "
                            "répète l'ajustement pour aller plus loin.") if borne else "",
            "sortie": sortie.strip()[-300:] if not ok else ""}


# ── v2.9.2 ── « Plateau » : le mode scène ────────────────────────────────────
# Toute seance serieuse commence par les memes gestes : mettre le comportement
# autonome en pause, couper les actions aleatoires et le declenchement vocal,
# allumer la detection. La console officielle les eparpille sur trois pages, et
# nos propres releves des 30/08 et 01/09 ont buté dessus — robot qui fretille,
# tete qui bouge, batterie qui fond.
#
# Ce mode les applique d'un geste ET RESTITUE L'ETAT D'AVANT en sortant. C'est
# le point important : un outil qui change l'etat du robot doit savoir le lui
# rendre. On capture donc AVANT d'appliquer, et on ne restitue que ce qu'on a
# reellement capture — pas de valeur inventee.
#
# La posture de reference n'est PAS incluse par defaut : elle fait bouger le
# robot, et une bascule d'interface ne doit pas surprendre celui qui la clique.
# Elle se demande explicitement (posture=true).

_PLATEAU_MODES = ("autonomous", "random_action", "ai", "voice")

# Ce que le plateau impose. Rien d'autre n'est touche.
_PLATEAU_CIBLE = {
    "autonomous": False,      # le robot ne decide plus seul
    "random_action": False,   # plus de gigotage au repos
    "voice": False,           # le mot de reveil ne coupe plus une prise
    "ai": False,              # pas de dialogue intempestif
}

_PLATEAU_ROUTE = {
    "autonomous": (CMD_BEHAVIOR_PAUSE, lambda v: {"paused": not v}, "autonomous"),
    "random_action": (CMD_RANDOM_ACTION, lambda v: {"enabled": v}, "random_action"),
    "ai": (CMD_AI, lambda v: {"enabled": v}, "ai"),
    "voice": (CMD_VOICE, lambda v: {"enabled": v}, "voice"),
}


class PlateauIn(BaseModel):
    actif: bool
    detection: bool = True     # allumer la vision pendant la scene
    posture: bool = False      # revenir a la posture de reference — FAIT BOUGER


async def _plateau_applique(cle: str, valeur: bool) -> dict:
    cmd, corps, champ = _PLATEAU_ROUTE[cle]
    r = await link.request(cmd, corps(valeur))
    ok = bool((r or {}).get("success"))
    if ok:
        state.modes[champ] = valeur
    return {"mode": cle, "valeur": valeur, "ok": ok}


@app.get("/api/plateau")
async def plateau_etat():
    """Le robot est-il « sur le plateau » ? Et que restituera-t-on en sortant ?"""
    return {
        "actif": bool(state.plateau.get("actif")),
        "depuis": state.plateau.get("depuis"),
        "restitue": state.plateau.get("avant") or {},
        "non_restituable": state.plateau.get("inconnus") or [],
        "modes": state.modes,
    }


@app.post("/api/plateau")
async def plateau_regle(p: PlateauIn):
    """Entre ou sort du mode scène, en restituant l'état capturé à la sortie."""
    if not state.connected:
        raise HTTPException(409, "Robot non connecté.")
    actions = []

    if p.actif:
        # 1. CAPTURER avant de changer quoi que ce soit. Une valeur inconnue
        #    (None) n'est pas capturee : on ne restituera pas ce qu'on ignore.
        avant = {k: state.modes.get(k) for k in _PLATEAU_MODES
                 if state.modes.get(k) is not None}
        if state.modes.get("detection") is not None:
            avant["detection"] = state.modes.get("detection")
        # Ce qu'on va changer SANS savoir le rendre : le robot ne nous a jamais
        # dit sa valeur d'avant. On le dit franchement plutot que d'inventer un
        # retour a false, qui serait une affirmation gratuite.
        inconnus = [k for k in list(_PLATEAU_CIBLE) + ["detection"]
                    if k not in avant]
        state.plateau = {"actif": True, "depuis": now_iso(),
                         "avant": avant, "inconnus": inconnus}
        # 2. Appliquer la configuration de scene.
        for cle, valeur in _PLATEAU_CIBLE.items():
            actions.append(await _plateau_applique(cle, valeur))
        if p.detection:
            r = await link.request(CMD_VISION, {"enabled": True})
            ok = bool((r or {}).get("success"))
            if ok:
                state.modes["detection"] = True
            actions.append({"mode": "detection", "valeur": True, "ok": ok})
        if p.posture:
            # Meme chemin que /api/reset : returnPosition en priorite haute et
            # couple maximal, sinon le comportement en cours l'ecrase.
            r = await link.request(CMD_PLAY, {"file_path": ACTION_RESET_FILE,
                                              "loop": False,
                                              "priority": RESET_PRIORITY,
                                              "torque": RESET_TORQUE})
            ok = bool((r or {}).get("success"))
            if ok:
                await maj_posture("stand", "commande")
            actions.append({"mode": "posture", "valeur": True, "ok": ok})
    else:
        avant = (state.plateau.get("avant") or {})
        for cle in _PLATEAU_MODES:
            if cle in avant:
                actions.append(await _plateau_applique(cle, bool(avant[cle])))
        if "detection" in avant:
            r = await link.request(CMD_VISION, {"enabled": bool(avant["detection"])})
            ok = bool((r or {}).get("success"))
            if ok:
                state.modes["detection"] = bool(avant["detection"])
            actions.append({"mode": "detection", "valeur": bool(avant["detection"]),
                            "ok": ok})
        rendu = dict(avant)
        state.plateau = {"actif": False, "depuis": None, "avant": {}, "inconnus": []}

    rates = [a for a in actions if not a["ok"]]
    return {"actif": bool(state.plateau.get("actif")),
            "depuis": state.plateau.get("depuis"),
            "restitue": (rendu if not p.actif else (state.plateau.get("avant") or {})),
            "non_restituable": state.plateau.get("inconnus") or [],
            "actions": actions,
            "complet": not rates,
            "modes": state.modes}


# ── v2.9.2 ── disponibilité RÉELLE des routes de lecture ─────────────────────
# L'openapi-map du robot declare ses 125 routes "availability: ready" — les 125,
# sans exception, champ jamais renseigne. Ce n'est pas un diagnostic, c'est un
# gabarit : /sensor/tof y est declaree prete depuis que le firmware l'a eteinte.
# Un client ne peut donc pas s'y fier. Cette route eprouve les lectures une par
# une et rend ce qu'elles font vraiment.
# Verifie le 02/09/2026 — voir docs/VERIF_MACHINE_20260902_disponibilite_reelle.md

# Ecartees VOLONTAIREMENT : elles ne sont pas dangereuses pour le robot, mais
# elles ont un effet hors de lui, et une sonde de diagnostic ne doit pas en
# avoir. On les affiche quand meme, marquees "non sondee", pour que personne ne
# croie a un oubli.
# Chaque motif porte une CLE : le texte francais reste ici pour les clients qui
# lisent l'API directement, la cle permet a l'interface de le traduire.
_DISPO_ECARTEES = {
    "/ota/check": ("ecartee.ota", "contacterait le serveur du constructeur"),
    "/network/scan": ("ecartee.scan", "declencherait un balayage Wi-Fi"),
    "/action-file/download": ("ecartee.telecharge", "telechargerait un fichier"),
}

# Les routes de vision codent "aucun resultat" en 503 (defaut verifie le
# 02/09). Pour elles, un 503 n'est pas une indisponibilite.
_DISPO_503_VIDE = {"/vision/faces", "/vision/gestures", "/vision/objects",
                   "/gait-trajectory/query"}

_DISPO_ROUTES = [
    "/system/ping", "/battery/status", "/battery/charging",
    "/vision/faces", "/vision/gestures", "/vision/objects",
    "/motor/status", "/motor/temperature", "/motor/mode",
    "/material/local-list", "/feedback/config",
    "/user/theme", "/user/language", "/user/mbti", "/user/robot-mode",
    "/user/ritual-status", "/user/node-parameter",
    "/emotion/history",
    "/network/scan", "/network/hotspot/status", "/network/saved",
    "/ota/check", "/ota/status", "/ota/config",
    "/action/list", "/action/metadata", "/action/status", "/action-file/download",
    "/factory-test/record/status", "/factory-test/files",
    "/hardware/audio/record/status",
    "/skill/list", "/ai/credentials/status", "/ai/character",
    "/lifecycle/states", "/logs",
    "/gait-trajectory/query", "/sync/time", "/sync/chrony/status",
    "/sensor/tof", "/sensor/imu",
    "/transform/status", "/transform/body", "/transform/head",
    "/transform/foot-point/front-left", "/transform/foot-point/front-right",
    "/transform/foot-point/back-left", "/transform/foot-point/back-right",
    "/tree/list",
]


def _dispo_creuse(brut: str):
    """La reponse est-elle structurellement vide ? On SIGNALE, on ne conclut pas.

    Rend (cle, texte francais) ou ("", "").
    """
    if not brut or len(brut) <= 2:
        return ("creux.corpsVide", "corps vide")
    if '"valid": false' in brut or '"valid":false' in brut:
        if '"valid": true' not in brut and '"valid":true' not in brut:
            return ("creux.validFalse", "tous les champs valid=false")
    nombres = re.findall(r"-?\d+(?:\.\d+)?", brut)
    if len(nombres) >= 4 and all(float(x) == 0 for x in nombres):
        return ("creux.zeros", "toutes les valeurs numeriques a zero")
    if re.search(r'"(data|items|list|results)"\s*:\s*\[\s*\]', brut):
        return ("creux.listeVide", "liste vide")
    return ("", "")


@app.get("/api/disponibilite")
async def disponibilite():
    """Eprouve les routes de LECTURE du robot et rend leur etat reel.

    Que des GET, aucun service appele, aucun moteur, aucun son.
    Renvoie toujours 200 : l'indisponibilite d'une route est une information.
    """
    ip = (state.robot_ip or "").strip()
    if not ip:
        return {"disponible": False, "motif": "robot_non_connecte",
                "explication": "Connecte-toi au robot d'abord.", "routes": []}

    base = f"http://{ip}:{ROBOT_REST_PORT}/api/v1"
    verrou = asyncio.Semaphore(6)     # on ne noie pas le petit serveur du robot

    async def une(client, chemin: str) -> dict:
        if chemin in _DISPO_ECARTEES:
            cle, txt = _DISPO_ECARTEES[chemin]
            return {"route": chemin, "code": None, "ms": None,
                    "verdict": "non_sondee", "signal_cle": cle, "signal": txt}
        async with verrou:
            t0 = time.monotonic()
            try:
                r = await client.get(base + chemin)
            except Exception as e:
                return {"route": chemin, "code": None,
                        "ms": int((time.monotonic() - t0) * 1000),
                        "verdict": "muette", "signal_cle": "", "signal": str(e)[:120]}
            ms = int((time.monotonic() - t0) * 1000)
        code = r.status_code
        if code == 503 and chemin in _DISPO_503_VIDE:
            # Le verdict decrit la SANTE de la route, pas le contenu du champ.
            # Un 503 ici veut dire "rien a voir en ce moment" : la route marche.
            # C'est exactement ce qu'il ne faut pas compter comme une panne.
            return {"route": chemin, "code": code, "ms": ms, "verdict": "repond",
                    "signal_cle": "creux.vision503",
                    "signal": "503 = aucun resultat sur ce firmware, pas une panne"}
        if code != 200:
            return {"route": chemin, "code": code, "ms": ms,
                    "verdict": "erreur", "signal_cle": "", "signal": ""}
        cle, txt = _dispo_creuse(r.text or "")
        return {"route": chemin, "code": code, "ms": ms,
                "verdict": "vide" if cle else "repond",
                "signal_cle": cle, "signal": txt}

    async with httpx.AsyncClient(timeout=8) as c:
        routes = await asyncio.gather(*[une(c, x) for x in _DISPO_ROUTES])

    compte = {"repond": 0, "vide": 0, "erreur": 0, "muette": 0, "non_sondee": 0}
    for x in routes:
        compte[x["verdict"]] = compte.get(x["verdict"], 0) + 1
    return {"disponible": True, "motif": "ok", "explication": "",
            "routes": list(routes), "compte": compte,
            "total": len(routes), "horodatage": now_iso()}


@app.get("/api/perception")
async def perception_etat():
    """Ce que le robot voit a l'instant : visages, gestes, objets.

    Lecture seule, par le REST du robot. Aucun moteur, aucun son.
    Renvoie toujours 200 : une camera qui ne voit rien est une information.
    """
    ip = (state.robot_ip or "").strip()
    if not ip:
        return {"disponible": False, "motif": "robot_non_connecte",
                "explication": "Connecte-toi au robot d'abord.", "vision": {}}
    sortie = {}
    async with httpx.AsyncClient(timeout=6) as c:
        for nom, chemin in _VISION_ROUTES:
            sortie[nom] = await _vision_une(c, ip, chemin)
    injoignables = [k for k, v in sortie.items() if v.get("etat") == "injoignable"]
    return {
        "disponible": len(injoignables) < len(_VISION_ROUTES),
        "motif": "ok" if not injoignables else "partiel",
        "explication": "",
        "vision": sortie,
        "horodatage": now_iso(),
    }


@app.get("/api/perception/faits")
async def perception_faits():
    """La memoire de travail du robot : /perception/state, avec la peremption.

    Chaque fait porte sa date d'apparition et sa duree de vie (ttl_s). Passe par
    SSH : ce topic n'est pas expose sur le REST. Lecture seule.
    """
    ip = (state.robot_ip or "").strip()
    if not ip:
        raise HTTPException(409, "IP du robot inconnue : connecte-toi d'abord.")
    cmd = (_ROS_ENV + "; timeout 8 ros2 topic echo --once /perception/state 2>/dev/null")
    sortie = await _ssh(ip, cmd, secondes=20)
    faits = []
    courant = {}
    maintenant = None
    for ligne in sortie.splitlines():
        t = ligne.strip()
        if t.startswith("- key:"):
            if courant:
                faits.append(courant)
            courant = {"cle": t.split(":", 1)[1].strip().strip("'\"")}
        elif t.startswith("value:") and courant:
            courant["valeur"] = t.split(":", 1)[1].strip().strip("'\"")
        elif t.startswith("ttl_s:") and courant:
            try:
                courant["ttl_s"] = float(t.split(":", 1)[1].strip())
            except ValueError:
                pass
        elif t.startswith("sec:"):
            try:
                v = int(t.split(":", 1)[1].strip())
            except ValueError:
                continue
            if maintenant is None:
                maintenant = v          # le premier "sec:" est l'estampille de la trame
            elif courant is not None and "depuis_s" not in courant:
                courant["depuis_s"] = max(0, maintenant - v)
    if courant:
        faits.append(courant)
    # PRUDENCE : "since" est la date du dernier CHANGEMENT de valeur, pas celle
    # de la derniere observation. Mesure du 02/09 : un visage bien present dans
    # le champ affichait since = t-40 s avec ttl_s = 6 s. Comparer les deux et
    # en conclure "perime" serait donc FAUX. On expose les deux nombres et on
    # laisse l'utilisateur lire, sans verdict que nous ne pouvons pas etayer.
    return {"ok": bool(faits), "faits": faits,
            "explication": ("Chaque fait porte la date de son dernier changement de "
                            "valeur (inchange depuis) et une duree de vie declaree par "
                            "le firmware. Les deux ne se comparent pas : un fait vrai en "
                            "continu garde une date ancienne sans etre perime pour "
                            "autant. Semantique exacte du ttl : a confirmer."),
            "sortie": sortie.strip()[-400:] if not faits else ""}


@app.post("/api/vision/detection")
async def vision_detection(p: BoolIn):
    """
    Active/coupe la détection visuelle (personnes : body / head / face).

    Même commande que /api/camera : sur ce firmware, `VISION_SET_DETECTION`
    ouvre à la fois le flux WebRTC et l'événement `vision-detection` poussé à
    ~30 Hz sur le canal principal. Les détections sont donc lisibles SANS
    afficher la vidéo — c'est ce qui alimente les compteurs de `state.vision`.
    """
    r = await link.request(CMD_VISION, {"enabled": p.enabled})
    out = _wrap(r, CMD_VISION)
    state.modes["detection"] = p.enabled
    return out


@app.post("/api/vision/face_tracking")
async def vision_face_tracking(p: BoolIn):
    """
    Suivi de visage par la tête. ⏳ NON VÉRIFIÉ, et probablement sans effet.

    Le nom réseau vient de la table §2.3 ; la charge utile {enabled} est déduite
    par analogie avec les autres bascules. Surtout : le nœud `face_tracker`
    n'est pas actif sur ce firmware (binaire et topics présents, nœud absent de
    la liste des nœuds vivants). Le pont web acceptera très probablement la
    commande — et il ne se passera rien. `_wrap` attache l'avertissement, à
    l'interface de ne rien promettre.
    """
    r = await link.request(CMD_FACE_TRACK, {"enabled": p.enabled})
    out = _wrap(r, CMD_FACE_TRACK)
    state.modes["face_tracking"] = p.enabled
    return out


@app.post("/api/thermal/protection")
async def thermal_protection(p: BoolIn):
    """
    Protection thermique des moteurs. ⏳ NON VÉRIFIÉ.

    Nom réseau issu de la table §2.3, charge utile déduite du topic ROS
    `/system/enable_thermal_protection`. À ne pas confondre avec le coupe-circuit
    du helper (/api/safety) : celui-ci surveille la CHARGE moteur depuis le PC,
    celle-là est une protection interne au robot — et on ne sait pas encore ce
    qu'elle fait exactement, ni sur quel seuil elle agit.
    """
    r = await link.request(CMD_THERMAL, {"enabled": p.enabled})
    out = _wrap(r, CMD_THERMAL)
    state.modes["thermal_protection"] = p.enabled
    return out


@app.get("/api/system")
async def system_get():
    """
    Vue « Système » : métriques, températures, nœuds ROS, vision.

    Regroupe en un seul appel ce que l'onglet Système affiche, pour éviter au
    front trois requêtes et trois façons de gérer l'absence de donnée.

    ⚠️ `temperatures.cpu` vaut TOUJOURS None, et ce n'est pas un oubli : aucune
    température CPU n'existe sur le WebSocket ni sur le REST 8088 (voir la note
    CPU_TEMP_SOURCE en tête de fichier). `cpu_temp_source` dit où elle se trouve
    réellement — sur ROS — pour que l'interface puisse l'expliquer plutôt que
    d'afficher un tiret sans justification.
    """
    lst = state.nodes if isinstance(state.nodes, list) else []
    actifs = sum(1 for n in lst if isinstance(n, dict) and n.get("state") == "active")
    return {
        "system": state.system,
        "temperatures": {
            # seule température RÉELLEMENT publiée par le robot
            "battery": state.battery.get("temperature"),
            # 4 sondes de pattes ; renvoient 0 sur ce firmware (sondes muettes),
            # valeur transmise brute — l'interprétation appartient au front
            "motors": state.motors.get("temps") or {},
            "cpu": (state.system.get("temperature") if isinstance(state.system, dict) else None),
        },
        "cpu_temp_source": CPU_TEMP_SOURCE,
        "nodes": {"active": actifs, "total": len(lst)},
        "vision": state.rafraichir_vision(),
    }


@app.get("/api/safety")
async def safety_get():
    return state.safety


@app.post("/api/safety/clear")
async def safety_clear():
    global _over_since
    state.safety.update({"tripped": False, "reason": "", "since": None})
    _over_since = None
    await broadcast({"type": "safety", "tripped": False, "timestamp": now_iso()})
    return state.safety


@app.get("/api/ai/character")
async def ai_character():
    """Passe-plat vers l'API REST du robot (unified_api_node, port 8088)."""
    if not state.robot_ip:
        raise HTTPException(503, "Robot non connecté")
    url = f"http://{state.robot_ip}:{ROBOT_REST_PORT}/api/v1/ai/character"
    async with httpx.AsyncClient(timeout=6) as c:
        r = await c.get(url)
    return JSONResponse(status_code=r.status_code, content=_json_or_text(r))


def _json_or_text(r):
    try:
        return r.json()
    except Exception:
        return {"raw": r.text[:2000]}


def _wrap(r: dict, cmd: str) -> dict:
    out = {"ok": bool(r.get("success")), "code": r.get("code"),
           "data": r.get("data", {}), "error": r.get("error", "")}
    if cmd in UNVERIFIED:
        out["warning"] = ("Commande déduite du firmware, non encore vérifiée sur le robot réel. "
                          "À confirmer en présence du robot.")
    if not out["ok"]:
        raise HTTPException(502, json.dumps(out, ensure_ascii=False))
    return out


@app.websocket("/ws")
async def ws_front(ws: WebSocket):
    await ws.accept()
    front_clients.add(ws)
    await ws.send_text(json.dumps({"type": "snapshot", "data": state.snapshot()}))
    try:
        while True:
            brut = await ws.receive_text()
            # Le front peut pousser de la signalisation WebRTC : on la relaie
            # telle quelle vers le robot (offre SDP, candidats ICE).
            try:
                m = json.loads(brut)
            except Exception:
                continue
            if isinstance(m, dict) and str(m.get("type", "")).startswith("webrtc_"):
                if link and link.ws:
                    try:
                        await link.ws.send(json.dumps(m))
                    except Exception as e:
                        print(f"[webrtc] relais échoué : {e}")
    except WebSocketDisconnect:
        pass
    finally:
        front_clients.discard(ws)


# ═══════════════════════════ déambulation libre ═══════════════════════════
# Le nœud `deambulation.py` tourne À BORD du robot (le ToF n'existe que sur
# ROS) et expose un petit service HTTP. Le helper n'est qu'un passe-plat : il
# connaît déjà l'adresse du robot, le navigateur ne parle qu'au helper.
DEAMB_PORT = 8790


def _deamb_base() -> str:
    # On vise `link.ip` — l'adresse CIBLE — et non `state.robot_ip`, qui n'est
    # renseignée qu'une fois le WebSocket établi. C'est délibéré : si la liaison
    # WebSocket tombe pendant que le robot marche, le bouton « Arrêter » doit
    # continuer de fonctionner. Le service de déambulation est indépendant.
    ip = (link.ip if link else None) or state.robot_ip
    if not ip:
        raise HTTPException(409, "Aucune adresse de robot — connecte-le d'abord "
                                 "dans Studio 360.")
    return f"http://{ip}:{DEAMB_PORT}"


async def _deamb(methode: str, chemin: str, params: dict | None = None):
    # Délai COURT (1,2 s) : ce service est interrogé en continu par la page. S'il
    # n'est pas lancé à bord, un délai long faisait s'empiler les requêtes mortes
    # et engorgeait tout le helper (constaté le 28/07 : ~2,2 s par appel, 5 appels
    # par seconde). Mieux vaut échouer vite et laisser la page espacer ses essais.
    url = _deamb_base() + chemin
    try:
        async with httpx.AsyncClient(timeout=1.2) as c:
            r = await c.request(methode, url, params=params)
    except httpx.HTTPError:
        raise HTTPException(
            503, "Service de déambulation injoignable. Sur le robot : "
                 "python3 deambulation.py --service")
    if r.status_code >= 400:
        raise HTTPException(r.status_code, r.text[:200])
    return JSONResponse(r.json())


@app.get("/api/deambulation/etat")
async def deambulation_etat():
    """Grille ToF, décision en cours et contexte, relus sur le robot."""
    return await _deamb("GET", "/etat")


@app.post("/api/deambulation/demarrer")
async def deambulation_demarrer():
    """Arme la marche. Le nœud réapprend son fond EN MARCHANT (~5 s) puis erre."""
    return await _deamb("POST", "/demarrer")


@app.post("/api/deambulation/arreter")
async def deambulation_arreter():
    """Coupe la marche et remet les consignes à zéro."""
    return await _deamb("POST", "/arreter")


@app.post("/api/deambulation/vitesse")
async def deambulation_vitesse(v: float):
    """Règle la consigne d'avance (bornée côté robot entre 0,05 et 1,0)."""
    return await _deamb("POST", "/vitesse", {"v": v})


@app.get("/api/deambulation/animations")
async def deambulation_animations_get():
    """Mapping événement→animation d'évitement courant, relu sur le robot."""
    return await _deamb("GET", "/animations")


@app.post("/api/deambulation/animations")
async def deambulation_animations_set(mapping: dict):
    """Règle les animations d'évitement. Corps JSON {événement: action|null},
    ex. {"approche": "stand_default_peer_brief", "bloque": null}. Contrairement
    aux autres routes, on transmet un CORPS JSON (et non des paramètres), d'où ce
    passe-plat écrit à la main plutôt que via `_deamb`."""
    url = _deamb_base() + "/animations"
    try:
        async with httpx.AsyncClient(timeout=4) as c:
            r = await c.post(url, json=mapping)
    except httpx.HTTPError:
        raise HTTPException(
            503, "Service de déambulation injoignable. Sur le robot : "
                 "python3 deambulation.py --service")
    if r.status_code >= 400:
        raise HTTPException(r.status_code, r.text[:200])
    return JSONResponse(r.json())


# ═══════════════════════════ écran de la tête ═══════════════════════════
# lvgl_gui_node n'expose que des SERVICES ROS : injoignables depuis le helper,
# qui ne parle que WebSocket. On passe donc par le nœud embarqué (deambulation.py
# --service), qui tourne dans ROS et relaie. Le service doit être lancé à bord.
@app.get("/api/ecran/contenus")
async def ecran_contenus():
    """Animations installées sur le robot (Lottie et GIF)."""
    return await _deamb("GET", "/ecran/contenus")


async def _ecran_post(quoi: str, corps: dict):
    url = _deamb_base() + "/ecran/" + quoi
    try:
        async with httpx.AsyncClient(timeout=6) as c:
            r = await c.post(url, json=corps)
    except httpx.HTTPError:
        raise HTTPException(503, "Service embarqué injoignable. Sur le robot : "
                                 "python3 deambulation.py --service")
    if r.status_code >= 400:
        raise HTTPException(r.status_code, r.text[:200])
    return JSONResponse(r.json())


@app.post("/api/ecran/toast")
async def ecran_toast(corps: dict):
    """Affiche un message texte sur l'écran de la tête."""
    return await _ecran_post("toast", corps)


@app.post("/api/ecran/lottie")
async def ecran_lottie(corps: dict):
    """Joue une animation Lottie (bibliothèque /root/material/lottie)."""
    return await _ecran_post("lottie", corps)


@app.post("/api/ecran/gif")
async def ecran_gif(corps: dict):
    """Joue un GIF (bibliothèque /root/material/gif)."""
    return await _ecran_post("gif", corps)


# ═══════════════════════ enchaînements (Play Blocks) ═══════════════════════
# L'éditeur d'enchaînements enregistre ses séquences et groupes ICI, dans un
# fichier à côté du helper, plutôt que seulement dans le navigateur : ainsi ils
# survivent à un changement de navigateur, se partagent avec le kit, et se
# retrouvent depuis n'importe quel poste qui parle à ce helper. Le navigateur
# garde une copie locale comme cache hors-ligne.
ENCHAIN_DATA = Path(__file__).resolve().parent / "enchainements_data.json"


@app.get("/api/enchainements")
async def enchainements_get():
    """Séquences + groupes enregistrés sur le PC (vide si aucun)."""
    if not ENCHAIN_DATA.is_file():
        return JSONResponse({"groups": [], "sequence": [], "loop": False})
    try:
        return JSONResponse(json.loads(ENCHAIN_DATA.read_text(encoding="utf-8")))
    except (OSError, ValueError) as e:
        raise HTTPException(500, f"Lecture impossible : {e}")


@app.post("/api/enchainements")
async def enchainements_set(data: dict):
    """Enregistre séquences + groupes sur le PC (corps JSON)."""
    try:
        ENCHAIN_DATA.write_text(json.dumps(data, ensure_ascii=False, indent=2),
                                encoding="utf-8")
    except OSError as e:
        raise HTTPException(500, f"Écriture impossible ({ENCHAIN_DATA.name}) : {e}")
    return {"ok": True, "fichier": str(ENCHAIN_DATA)}


# La page elle-même. Elle est autonome (un seul fichier, aucun assemblage) et
# ═══════════════════════════ envoi UDP (LED) ═══════════════════════════
# v2.9.4 : le pilotage des yeux par UDP (/api/eyes) est RETIRÉ. Aucun firmware
# connu ne l'écoute, et une commande qui acquitte sans agir fait perdre du temps
# à qui la trouve. Le visage passe par /api/visage et /api/regards. Le dossier
# complet reste dans docs/CONTROLE_VISAGE_20260901.md.
def _robot_ip_ou_409() -> str:
    ip = (link.ip if link else None) or state.robot_ip
    if not ip:
        raise HTTPException(409, "Aucune adresse de robot — connecte-le d'abord "
                                 "dans Studio 360.")
    return ip


def _envoie_udp(ip: str, port: int, obj: dict):
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.sendto(json.dumps(obj).encode("utf-8"), (ip, port))
    finally:
        s.close()


# ═══════════════════════════════ LED ═══════════════════════════════
# Les LED ne sont accessibles NI par le WebSocket NI par le REST : la seule voie
# connue est le canal UDP 8768, dont le nœud republie sur
# /robot_led_controller/led_colors.
#   {"head_led": [[r,g,b] × N], "body_led": [[r,g,b] × 6]}
# L'add-on Blender officiel n'envoie que 2 entrées de tête (les 2 oreilles en
# bloc) et 6 de corps. MAIS le firmware accepte des tableaux head_led bien plus
# longs : cartographie relevée sur le robot (29/07) — les 12 mini-LED des
# oreilles sont adressables une par une avec head_led de longueur 12 :
#   head[0..5]  = oreille DROITE  D1..D6
#   head[6]=G1, head[7]=G6, head[8]=G5, head[9]=G4, head[10]=G3, head[11]=G2
# (oreille GAUCHE ; G1 = midi, puis sens horaire). body[0..5] = dos 1..6.
# Les 4 voyants des jonctions/queue ne sont PAS des LED RVB : ce sont les
# témoins de batterie (manuel officiel), non pilotables par ce canal.
# ⚠ L'UDP ne renvoie aucun accusé : un « ok » signifie que la trame est partie.
LED_UDP_PORT = 8768
LED_TETE = 12   # 12 mini-LED d'oreilles individuelles (l'add-on n'en pilotait que 2)
LED_CORPS = 6
# Couleur d'origine relevée dans l'add-on officiel (valeurs de repli de
# export_led_data) : un rouge profond, identique pour la tête et le corps.
LED_DEFAUT = [194, 0, 0]


class LedIn(BaseModel):
    couleur: Optional[list] = None   # [r,g,b] appliqué à toutes les LED
    head: Optional[list] = None      # 2 × [r,g,b] — prioritaire sur `couleur`
    body: Optional[list] = None      # 6 × [r,g,b] — idem


def _rvb(c) -> list:
    """Normalise une couleur en [r,g,b] entiers 0-255."""
    try:
        r, v, b = (int(x) for x in list(c)[:3])
    except Exception:
        raise HTTPException(422, "couleur attendue sous la forme [r, v, b] (0-255).")
    borne = lambda x: max(0, min(255, x))
    return [borne(r), borne(v), borne(b)]


def _serie(valeur, defaut, n) -> list:
    """n couleurs : soit la liste fournie (complétée), soit `defaut` répété."""
    if not valeur:
        return [list(defaut) for _ in range(n)]
    out = [_rvb(c) for c in valeur][:n]
    while len(out) < n:
        out.append(list(out[-1] if out else defaut))
    return out


@app.post("/api/led/defaut")
async def led_defaut():
    """Remet les LED à la couleur d'origine du constructeur (194, 0, 0)."""
    ip = _robot_ip_ou_409()
    trame = {"head_led": [list(LED_DEFAUT) for _ in range(LED_TETE)],
             "body_led": [list(LED_DEFAUT) for _ in range(LED_CORPS)]}
    _envoie_udp(ip, LED_UDP_PORT, trame)
    return {"ok": True, "couleur": LED_DEFAUT, "envoye": trame}


@app.post("/api/led")
async def led(p: LedIn):
    """Allume les LED (2 à la tête, 6 sur le corps) via le canal UDP 8768."""
    ip = _robot_ip_ou_409()
    base = _rvb(p.couleur) if p.couleur else [0, 0, 0]
    trame = {"head_led": _serie(p.head, base, LED_TETE),
             "body_led": _serie(p.body, base, LED_CORPS)}
    _envoie_udp(ip, LED_UDP_PORT, trame)
    return {"ok": True, "envoye": trame}


# ═══════════════════════════ Le repos des servos ═══════════════════════════
#
# POURQUOI CETTE SECTION EXISTE. Mesuré sur la machine le 06/09 : **couché, les
# quatorze servos travaillent toujours**. Charge commandée à 307 ‰ dans une
# posture « au sol », et l'arrière du robot chaud au toucher — ce sont les
# épaules qui portent. Un Sirius allumé chauffe en permanence, même immobile.
#
# `lie_default_idle` n'est pas une position de repos : c'est une pose
# ACTIVEMENT TENUE, pattes avant en l'air. La vraie position de repos est celle
# que la gravité donne quand plus rien ne tient.
#
# CE QUE ÇA FAIT. Coucher, puis couper le couple des quatorze moteurs. Mesuré :
# la charge commandée tombe de **307 ‰ à 5 ‰** et y reste. Le robot se pose,
# et il cesse de consommer pour ne rien faire.
#
# ⚠️ COUPER LE COUPLE DEBOUT FAIT S'EFFONDRER LE ROBOT. Cette route couche donc
# TOUJOURS avant de couper, et refuse de couper si le coucher a échoué.
#
# Deux notes matérielles, relevées à la main le 06/09 : il n'y a **aucun moteur
# au genou** — tout est à l'épaule, la jambe est menée par des tringles. Et le
# robot **n'a aucune sonde de température moteur** : sur toute la machine il
# n'existe qu'une zone thermique, celle du processeur.
#
# ⚠️ CE QUE CETTE ROUTE NE FAIT PAS, ET QU'ELLE CROYAIT FAIRE. Nous avions écrit
# ici qu'une patte restée raide après le couple 0 était « la timonerie et non
# l'électricité ». **C'est faux, et l'épreuve qui le montre est de Phil :**
# robot ÉTEINT, les pattes sont molles et pendent selon la façon dont on le
# tient ; robot allumé au couple 0, il reste raide dans sa position et il faut
# faire tourner les moteurs avec les pattes pour le bouger. Le réducteur est
# donc rétro-entraînable : la raideur est ÉLECTRIQUE.
#
# L'explication est le troisième mode d'un pont en H, celui qu'on oublie :
# asservi (dur, et ça ramène) · roue libre (mou, ça pend) · FREIN (enroulements
# court-circuités : ça résiste sans jamais ramener). Couple 0 met la LIMITE de
# couple à zéro — le robot n'a plus la force de se tenir — et laisse un frein
# PASSIF, qui explique la raideur.
#
# ★ ET LE FREIN NE COÛTE RIEN : ÉPROUVÉ À L'OREILLE, LE 06/09 AU SOIR. Le robot
# émet depuis toujours un sifflement très aigu. Aller-retour fait par de jeunes
# oreilles, celles qui l'entendent :
#
#     arrêt d'action ....... bruit        mise au repos ....... SILENCE
#     redémarrage .......... bruit        couple rendu ........ bruit
#
# Le sifflement suit donc le couple, dans les deux sens. Et il vient de
# l'AVANT, entre les deux épaules — c'est-à-dire du corps, pas des moteurs :
# la signature d'un convertisseur à découpage qui chante d'autant plus fort
# qu'on lui tire du courant. Cette machine n'a ni sonde de courant ni sonde de
# température moteur (vérifié) : son alimentation est donc le seul ampèremètre
# dont on dispose, et il dit que le couple 0 arrête la consommation.
#
# Cette route promet donc bien le repos — sans ouvrir les moteurs, mais en
# cessant de brûler de l'énergie. La raideur qui reste est un frein passif.
COUPLE_MAX = 2047        # la valeur qu'envoie l'application du constructeur
COUPLE_SERVICE = "/device_modbus/set_motor_torque"
COUPLE_TYPE = "sirius_msg/srv/SetMotorTorque"    # lu sur le robot, pas déduit


# ★ 06/09, observé par Phil : demandé depuis la station DEBOUT, le Repos part
# en boucle — couché, debout, couché, debout. La cause exacte n'est pas établie,
# mais un défaut certain l'est : cette route commandait une posture à un robot
# qui décide encore pour lui-même. Comportement autonome et actions aléatoires
# tournent, et ils REDÉCIDENT la posture pendant qu'on la lui impose. Une
# commande de posture sur un robot qui délibère n'est pas une commande, c'est
# un avis. On fait donc taire les deux commutateurs qui font bouger le corps —
# et seulement ceux-là : ni la voix ni l'IA ne déplacent une patte.
_REPOS_MODES = ("autonomous", "random_action")


class ReposIn(BaseModel):
    actif: bool
    coucher: bool = True     # coucher d'abord ; ne se désactive que sciemment
    silence: bool = True     # faire taire l'autonomie ; ne se lève que sciemment


async def _couple(ip: str, valeur: int) -> dict:
    """Écrit le même couple sur les quatorze moteurs."""
    requete = ('{motor_indices: [], torque_values: [%d], set_all: true}' % valeur)
    cmd = (_ROS_ENV + "; ros2 service call " + COUPLE_SERVICE + " " + COUPLE_TYPE
           + ' "' + requete + '"' + _ROS_FIN)
    sortie = (await _ssh(ip, cmd)).strip()
    return {"ok": ("success=True" in sortie or "success: true" in sortie),
            "couple": valeur, "sortie": sortie[:300]}


@app.get("/api/repos")
async def repos_etat():
    return {"actif": bool(state.repos.get("actif")),
            "depuis": state.repos.get("depuis"),
            "restitue": state.repos.get("avant") or {},
            "non_restituable": state.repos.get("inconnus") or [],
            "couple_max": COUPLE_MAX,
            "charge": (state.motors or {}).get("peak"),
            "robot_connecte": bool(link and link.ws)}


@app.post("/api/repos")
async def repos_regle(p: ReposIn):
    """Endort les servos, ou les réveille."""
    ip = _robot_ip_ou_409()
    actions = []

    if not p.actif:
        # Le couple d'abord : on ne rend pas l'autonomie à un robot mou.
        r = await _couple(ip, COUPLE_MAX)
        actions.append(r)
        rendu = {}
        if r["ok"]:
            avant = (state.repos.get("avant") or {})
            for cle in _REPOS_MODES:
                if cle in avant:
                    actions.append(await _plateau_applique(cle, bool(avant[cle])))
                    rendu[cle] = bool(avant[cle])
            state.repos = {"actif": False, "depuis": None,
                           "avant": {}, "inconnus": []}
        note = "Couple rendu aux quatorze moteurs. Le robot tient de nouveau ses postures."
        if rendu:
            note += " Autonomie restituée : %s." % ", ".join(sorted(rendu))
        return {"actif": bool(state.repos.get("actif")), "actions": actions,
                "complet": r["ok"], "rendu": rendu, "note": note}

    # ── 1. LE RÉVEIL S'ÉPROUVE AVANT L'ENDORMISSEMENT ───────────────────
    # Règle acquise le 02/09 sur l'humeur : le chemin de restitution se prouve
    # avant de s'autoriser l'aller, et par le même service. Un robot qu'on
    # endort sans savoir le réveiller est un robot qu'on a cassé.
    essai = await _couple(ip, COUPLE_MAX)
    actions.append(essai)
    if not essai["ok"]:
        raise HTTPException(502, "Le service de couple ne répond pas — on ne "
                                 "coupe rien tant que le réveil n'est pas prouvé.")

    # ── 1 bis. FAIRE TAIRE CE QUI DÉCIDE, AVANT DE COMMANDER ────────────
    # On capture d'abord ce qu'on va devoir rendre, et on ne rend que ce qu'on
    # a réellement lu : pas de valeur inventée. Ce que le robot ne nous a jamais
    # dit, on le déclare non restituable au lieu de le deviner.
    avant = {}
    inconnus = []
    if p.silence:
        avant = {k: state.modes.get(k) for k in _REPOS_MODES
                 if state.modes.get(k) is not None}
        inconnus = [k for k in _REPOS_MODES if k not in avant]
        for cle in _REPOS_MODES:
            actions.append(await _plateau_applique(cle, False))
        await asyncio.sleep(0.8)      # le temps que le robot cesse de décider

    # ── 2. coucher, et vérifier que ça a été accepté ────────────────────
    if p.coucher:
        try:
            couche = await set_posture(PostureIn(posture="ground"))
        except HTTPException as e:
            raise HTTPException(502, "Impossible de coucher le robot (%s) — on "
                                     "ne coupe pas le couple d'un robot debout."
                                     % e.detail)
        actions.append({"ok": bool(couche.get("ok")), "posture": "ground",
                        "action": couche.get("action")})
        if not couche.get("ok"):
            raise HTTPException(502, "Le coucher n'a pas été accepté — on ne "
                                     "coupe pas le couple d'un robot debout.")
        await asyncio.sleep(4.0)          # le temps que la posture s'établisse

    # ── 3. couper ───────────────────────────────────────────────────────
    r = await _couple(ip, 0)
    actions.append(r)
    if r["ok"]:
        state.repos = {"actif": True, "depuis": now_iso(),
                       "avant": avant, "inconnus": inconnus}
    note = ("Couple coupé sur les quatorze moteurs : le robot cesse de tenir "
            "ses postures et se pose comme la gravité le décide. Il reste "
            "raide au toucher — l'étage de puissance freine peut-être encore, "
            "ce n'est pas mesuré.")
    if inconnus:
        note += (" ⚠️ Non restituable au réveil : %s — le robot ne nous avait "
                 "jamais dit leur valeur d'avant." % ", ".join(sorted(inconnus)))
    return {"actif": bool(state.repos.get("actif")), "actions": actions,
            "complet": r["ok"], "inconnus": inconnus, "note": note}


# ═══════════════════════ L'orgue à 18 LED (audio-réactif) ═══════════════════════
# Le navigateur analyse le son (micro ou fichier) et envoie une trame de
# couleurs ; le helper la relaie sur le canal UDP des LED. Un WebSocket plutôt
# qu'une route HTTP par image : à 30 images par seconde, une requête HTTP par
# trame ferait dix fois le travail utile en poignées de main.
#
# Trois garde-fous, tous ici et pas dans la page — une page se contourne :
#   1. CADENCE : au-delà de ORGUE_HZ_MAX, la trame est ignorée (pas mise en
#      file : une file prendrait du retard et l'orgue jouerait le passé).
#   2. LED SEULEMENT : ce canal n'accepte que `head` et `body`. Aucun autre
#      champ n'est lu, donc rien ici ne peut faire bouger le robot.
#   3. EXTINCTION : à la fermeture, on rend les LED à la couleur d'origine du
#      constructeur. Le canal UDP ne se relit pas — on ne peut donc pas
#      restituer « ce qu'il y avait avant » ; on le dit plutôt que de le
#      laisser croire.
ORGUE_HZ_MAX = 40


class OrgueTrameIn(BaseModel):
    head: Optional[list] = None      # 12 × [r,v,b]
    body: Optional[list] = None      # 6 × [r,v,b]
    tenir_ms: int = 0                # 0 = une seule trame ; sinon on répète


def _orgue_ip() -> str:
    """La même résolution d'adresse que `/api/led`, et pas une autre.

    Défaut corrigé le 06/09 : cette section lisait `state.robot_ip` quand tout
    le reste du kit passe par `link.ip or state.robot_ip`. Deux chemins vers la
    même chose finissent toujours par diverger — celui-ci pouvait annoncer
    « aucun robot » alors que les LED répondaient parfaitement par l'autre.
    """
    return _robot_ip_ou_409()


@app.get("/api/orgue")
async def orgue_etat():
    ip = (link.ip if link else None) or state.robot_ip
    return {"hz_max": ORGUE_HZ_MAX, "tete": LED_TETE, "corps": LED_CORPS,
            "defaut": LED_DEFAUT, "robot_connecte": bool(link and link.ws),
            "robot_ip": ip, "udp": LED_UDP_PORT}


@app.post("/api/orgue/trame")
async def orgue_trame(p: OrgueTrameIn):
    """Une trame de LED, en HTTP.

    Pourquoi cette route existe à côté du WebSocket : pour SÉPARER LES COUCHES.
    Le flux audio a besoin d'un canal permanent, mais l'essai de câblage, lui,
    n'en a aucun besoin — et quand rien ne s'allume, il faut pouvoir dire si
    c'est le canal ou le chemin des LED. Celle-ci emprunte exactement le même
    chemin UDP que `/api/led`, sans WebSocket entre les deux.
    """
    ip = _orgue_ip()
    trame = {"head_led": _serie(p.head, LED_DEFAUT, LED_TETE),
             "body_led": _serie(p.body, LED_DEFAUT, LED_CORPS)}

    # ── TENIR, et pourquoi c'est nécessaire ─────────────────────────────
    # Mesuré le 06/09 sur le vrai robot : une trame unique ne donne au mieux
    # qu'un « flash très rapide », comportement autonome pourtant déjà à
    # l'arrêt. Quelque chose repeint les LED en continu — elles portent
    # l'humeur du robot, et ce n'est pas l'arbre de comportement qui le fait.
    # Pour qu'une couleur SE VOIE, il faut donc la réémettre, et c'est au
    # helper de le faire : à 25 Hz, un script PowerShell ne tient pas la
    # cadence, et l'on mesurerait sa lenteur en croyant mesurer le robot.
    duree = max(0, min(15000, int(p.tenir_ms or 0)))
    if duree == 0:
        _envoie_udp(ip, LED_UDP_PORT, trame)
        return {"ok": True, "ip": ip, "port": LED_UDP_PORT,
                "trames": 1, "tenu_ms": 0, "envoye": trame}

    intervalle = 1.0 / ORGUE_HZ_MAX
    fin = time.monotonic() + duree / 1000.0
    n = 0
    while time.monotonic() < fin:
        _envoie_udp(ip, LED_UDP_PORT, trame)
        n += 1
        await asyncio.sleep(intervalle)
    # L'UDP n'accuse rien : « envoyé » veut dire que les trames sont parties.
    return {"ok": True, "ip": ip, "port": LED_UDP_PORT,
            "trames": n, "tenu_ms": duree, "hz": round(n / (duree / 1000.0), 1),
            "envoye": trame}


@app.websocket("/ws/orgue")
async def ws_orgue(ws: WebSocket):
    await ws.accept()
    ip = (link.ip if link else None) or state.robot_ip
    if not ip:
        await ws.send_text(json.dumps({"ok": False, "code": "pas_de_robot",
                                       "erreur": "Aucun robot connecté."}))
        await ws.close()
        return
    await ws.send_text(json.dumps({"ok": True, "code": "pret", "ip": ip,
                                   "port": LED_UDP_PORT, "hz_max": ORGUE_HZ_MAX}))
    envoyees = ignorees = 0
    dernier = 0.0
    intervalle = 1.0 / ORGUE_HZ_MAX
    try:
        while True:
            brut = await ws.receive_text()
            try:
                m = json.loads(brut)
            except Exception:
                continue
            if m.get("stop"):
                break
            maintenant = time.monotonic()
            if maintenant - dernier < intervalle:
                ignorees += 1
                continue
            dernier = maintenant
            try:
                trame = {"head_led": _serie(m.get("head"), LED_DEFAUT, LED_TETE),
                         "body_led": _serie(m.get("body"), LED_DEFAUT, LED_CORPS)}
            except HTTPException as e:
                # une couleur mal formée ne doit pas tuer le canal : on le dit
                # et on continue, sinon la page se reconnecte en boucle sans
                # jamais savoir pourquoi.
                await ws.send_text(json.dumps({"ok": False, "code": "couleur",
                                               "erreur": str(e.detail)}))
                continue
            _envoie_udp(ip, LED_UDP_PORT, trame)
            envoyees += 1
            if envoyees % 30 == 0:                 # un accusé de temps en temps
                await ws.send_text(json.dumps({"ok": True, "envoyees": envoyees,
                                               "ignorees": ignorees}))
    except (WebSocketDisconnect, RuntimeError):
        pass
    except Exception as e:
        print(f"[orgue] {e}")
    finally:
        # on repose les LED sur la couleur du constructeur, quoi qu'il arrive
        try:
            _envoie_udp(ip, LED_UDP_PORT,
                        {"head_led": [list(LED_DEFAUT) for _ in range(LED_TETE)],
                         "body_led": [list(LED_DEFAUT) for _ in range(LED_CORPS)]})
        except Exception:
            pass
        try:
            await ws.close()
        except Exception:
            pass


# ═══════════════════════════ marche pas-à-pas ═══════════════════════════
# gait_step_move : le robot exécute un NOMBRE de foulées donné puis s'arrête de
# lui-même — plus sûr qu'un flux gait_control continu qu'il faut penser à couper.
# Vitesse NORMALISÉE [-1,1] comme gait_control (viser ~0,45, pas 0,10).
class StepIn(BaseModel):
    linear_x: float = 0.0
    linear_y: float = 0.0
    angular_z: float = 0.0
    steps: int = 1


@app.post("/api/step")
async def step(p: StepIn):
    """Avance/tourne d'un nombre borné de foulées (gait_step_move)."""
    if state.safety["tripped"]:
        raise HTTPException(423, f"Sécurité déclenchée : {state.safety['reason']}. "
                                 f"Réarmer via POST /api/safety/clear.")
    clamp = lambda v: max(-1.0, min(1.0, float(v)))
    charge = {"linear_x": clamp(p.linear_x), "linear_y": clamp(p.linear_y),
              "angular_z": clamp(p.angular_z), "steps": max(1, min(20, int(p.steps)))}
    r = await link.request(CMD_STEP, charge)
    out = _wrap(r, CMD_STEP)
    out["envoye"] = charge
    return out


# ═══════════════════ passe-plats REST (unified_api_node :8088) ═══════════════════
@app.get("/api/logs")
async def logs():
    """Journaux du robot, sans SSH (REST 8088)."""
    if not state.robot_ip:
        raise HTTPException(503, "Robot non connecté")
    url = f"http://{state.robot_ip}:{ROBOT_REST_PORT}/api/v1/logs/"
    try:
        async with httpx.AsyncClient(timeout=6) as c:
            r = await c.get(url)
    except httpx.HTTPError as e:
        raise HTTPException(502, f"Logs injoignables : {e}")
    return JSONResponse(status_code=r.status_code, content=_json_or_text(r))


@app.post("/api/ai/clear_history")
async def ai_clear_history():
    """Réinitialise la mémoire du dialogue IA (REST 8088)."""
    if not state.robot_ip:
        raise HTTPException(503, "Robot non connecté")
    url = f"http://{state.robot_ip}:{ROBOT_REST_PORT}/api/v1/ai/character/clear-history"
    try:
        async with httpx.AsyncClient(timeout=6) as c:
            r = await c.post(url)
    except httpx.HTTPError as e:
        raise HTTPException(502, f"Requête impossible : {e}")
    return JSONResponse(status_code=r.status_code, content=_json_or_text(r))


# ═══════════════════════════════ volume audio ═══════════════════════════════
# Le volume est un PARAMÈTRE ROS `audio_volume` (entier 0-100) du nœud
# `wmix_audio_player_node`, réglé par la commande USER_SET_NODE_PARAMETER.
# Trame capturée le 28/07 sur l'interface officielle Hengbot (WebSocket 8765) :
#   {"type":"request","request_type":"USER_SET_NODE_PARAMETER",
#    "data":{"node_name":"wmix_audio_player_node",
#            "parameter_name":"audio_volume","parameter_value":54}}
CMD_SET_NODE_PARAM = "USER_SET_NODE_PARAMETER"   # ✅ capturé sur l'appli officielle
CMD_GET_NODE_PARAM = "USER_GET_NODE_PARAMETER"   # ⏳ symétrique, non capturé
AUDIO_NODE = "wmix_audio_player_node"
AUDIO_PARAM = "audio_volume"


class VolumeIn(BaseModel):
    value: int                                   # 0-100


@app.get("/api/volume")
async def get_volume():
    """Lit le volume audio courant (0-100). Symétrique du set — non capturé,
    donc l'extraction de la valeur est tolérante à la forme de la réponse."""
    r = await link.request(CMD_GET_NODE_PARAM,
                           {"node_name": AUDIO_NODE, "parameter_name": AUDIO_PARAM})
    out = _wrap(r, CMD_GET_NODE_PARAM)
    d = r.get("data") or {}
    out["value"] = d.get("parameter_value", d.get("value"))
    return out


@app.post("/api/volume")
async def set_volume(p: VolumeIn):
    """Règle le volume audio (0-100). Commande vérifiée sur l'interface officielle."""
    v = max(0, min(100, int(p.value)))
    r = await link.request(CMD_SET_NODE_PARAM,
                           {"node_name": AUDIO_NODE, "parameter_name": AUDIO_PARAM,
                            "parameter_value": v})
    out = _wrap(r, CMD_SET_NODE_PARAM)
    out["value"] = v
    return out


# ═══════════════════════════ La Boîte noire ═══════════════════════════
# Enregistrement et rejeu des douze flux poussés par le robot.
#
# Deux principes tiennent toute cette section :
#   1. Le rejeu ne parle JAMAIS au robot. Il réémet vers le navigateur des
#      trames déjà écrites, marquées `rejeu: true`. Aucune route ci-dessous
#      n'appelle `link.request`, et c'est vérifiable d'un coup d'œil.
#   2. L'original ne se réécrit pas. « Couper » écrit un NOUVEL enregistrement ;
#      une boîte noire modifiable ne prouve plus rien.


class BoiteEnregistrerIn(BaseModel):
    actif: bool
    nom: Optional[str] = None
    pistes: Optional[list] = None
    note: str = ""


class BoiteRejeuIn(BaseModel):
    nom: str
    vitesse: float = 1.0
    depart_ms: int = 0
    fin_ms: Optional[int] = None
    pistes: Optional[list] = None
    boucle: bool = False


class BoiteCoupeIn(BaseModel):
    nom: str
    vers: str
    depart_ms: int = 0
    fin_ms: Optional[int] = None
    pistes: Optional[list] = None


def _boite_ou_503():
    if boite_noire is None:
        raise HTTPException(503, "boite_noire.py absent ou illisible : " + _BOITE_ERREUR)
    return boite_noire


@app.get("/api/boite")
async def boite_etat():
    if boite_noire is None:
        return {"disponible": False, "raison": _BOITE_ERREUR}
    return {
        "disponible": True,
        "enregistrement": boite_noire.enregistreur.etat(),
        "rejeu": boite_noire.rejeu.etat(),
        "pistes_connues": list(boite_noire.PISTES_CONNUES),
        "robot_connecte": bool(link and link.ws),
    }


@app.post("/api/boite/enregistrer")
async def boite_enregistrer(p: BoiteEnregistrerIn):
    bn = _boite_ou_503()
    try:
        if p.actif:
            # On n'exige pas que le robot soit connecté : enregistrer un
            # silence est une mesure comme une autre, et c'est ainsi qu'on
            # constate une coupure de flux.
            return bn.enregistreur.demarrer(p.nom, p.pistes, p.note, VERSION)
        return bn.enregistreur.arreter()
    except (RuntimeError, ValueError) as e:
        raise HTTPException(400, str(e))


@app.get("/api/boite/liste")
async def boite_liste():
    return {"enregistrements": _boite_ou_503().lister()}


@app.get("/api/boite/resume/{nom}")
async def boite_resume(nom: str):
    try:
        return _boite_ou_503().resumer(nom)
    except FileNotFoundError as e:
        raise HTTPException(404, str(e))
    except ValueError as e:
        raise HTTPException(400, str(e))


@app.get("/api/boite/densite/{nom}")
async def boite_densite(nom: str, colonnes: int = 240):
    """La FORME du flux, pas son contenu : de quoi dessiner la table de montage
    sans transférer l'enregistrement entier au navigateur."""
    try:
        return _boite_ou_503().densite(nom, max(20, min(2000, colonnes)))
    except FileNotFoundError as e:
        raise HTTPException(404, str(e))
    except ValueError as e:
        raise HTTPException(400, str(e))


@app.post("/api/boite/rejeu")
async def boite_rejeu(p: BoiteRejeuIn):
    bn = _boite_ou_503()
    try:
        return await bn.rejeu.demarrer(p.nom, broadcast, p.vitesse, p.depart_ms,
                                       p.fin_ms, p.pistes, p.boucle)
    except FileNotFoundError as e:
        raise HTTPException(404, str(e))
    except ValueError as e:
        raise HTTPException(400, str(e))


@app.post("/api/boite/rejeu/arreter")
async def boite_rejeu_arreter():
    bn = _boite_ou_503()
    etat = await bn.rejeu.arreter()
    await broadcast({"type": "rejeu", "etat": "arrete"})
    return etat


@app.post("/api/boite/rejeu/pause")
async def boite_rejeu_pause(p: BoolIn):
    bn = _boite_ou_503()
    bn.rejeu.en_pause = bool(p.enabled)
    return bn.rejeu.etat()


@app.post("/api/boite/couper")
async def boite_couper(p: BoiteCoupeIn):
    bn = _boite_ou_503()
    try:
        return bn.couper(p.nom, p.vers, p.depart_ms, p.fin_ms, p.pistes)
    except FileNotFoundError as e:
        raise HTTPException(404, str(e))
    except (RuntimeError, ValueError) as e:
        raise HTTPException(400, str(e))


@app.delete("/api/boite/{nom}")
async def boite_supprimer(nom: str):
    try:
        return _boite_ou_503().supprimer(nom)
    except FileNotFoundError as e:
        raise HTTPException(404, str(e))
    except ValueError as e:
        raise HTTPException(400, str(e))


# vit à côté de ce script ; le montage de l'interface React, plus bas, ne la
# voit pas puisque cette route est déclarée avant lui.
DEAMB_PAGE = Path(__file__).resolve().parent / "deambulation.html"


@app.get("/deambulation")
async def deambulation_page():
    if not DEAMB_PAGE.is_file():
        raise HTTPException(404, "deambulation.html absent du dossier du kit")
    return FileResponse(str(DEAMB_PAGE), media_type="text/html; charset=utf-8",
                        headers={"Cache-Control": "no-store"})


# L'éditeur d'enchaînements de comportement (« Play Blocks »), servi comme la
# page de déambulation : autonome, à côté de ce script.
ENCHAIN_PAGE = Path(__file__).resolve().parent / "enchainements.html"


@app.get("/enchainements")
async def enchainements_page():
    if not ENCHAIN_PAGE.is_file():
        raise HTTPException(404, "enchainements.html absent du dossier du kit")
    return FileResponse(str(ENCHAIN_PAGE), media_type="text/html; charset=utf-8",
                        headers={"Cache-Control": "no-store"})


BOITE_PAGE = Path(__file__).resolve().parent / "boite_noire.html"
ORGUE_PAGE = Path(__file__).resolve().parent / "orgue.html"
SIFFLEMENT_PAGE = Path(__file__).resolve().parent / "sifflement.html"
YEUX_PAGE = Path(__file__).resolve().parent / "yeux.html"
PERCEPTION_PAGE = Path(__file__).resolve().parent / "perception.html"
I18N_JS = Path(__file__).resolve().parent / "i18n.js"
TABLEAU_PAGE = Path(__file__).resolve().parent / "tableau.html"
ACCUEIL_PAGE = Path(__file__).resolve().parent / "accueil.html"


@app.get("/accueil")
async def accueil_page():
    if not ACCUEIL_PAGE.is_file():
        raise HTTPException(404, "accueil.html absent du dossier du kit")
    return FileResponse(str(ACCUEIL_PAGE), media_type="text/html; charset=utf-8",
                        headers={"Cache-Control": "no-store"})


@app.get("/yeux")
async def yeux_page():
    if not YEUX_PAGE.is_file():
        raise HTTPException(404, "yeux.html absent du dossier du kit")
    return FileResponse(str(YEUX_PAGE), media_type="text/html; charset=utf-8",
                        headers={"Cache-Control": "no-store"})


@app.get("/i18n.js")
async def i18n_js():
    """Le moteur de traduction partage par les pages autonomes.

    Servi en no-store comme les pages elles-memes : ce fichier n'a pas
    d'empreinte dans son nom, contrairement au paquet de l'interface, donc il ne
    doit jamais etre mis en cache (lecon du 26/07).
    """
    if not I18N_JS.is_file():
        raise HTTPException(404, "i18n.js absent du dossier du kit")
    return FileResponse(str(I18N_JS), media_type="application/javascript; charset=utf-8",
                        headers={"Cache-Control": "no-store"})


@app.get("/perception")
async def perception_page():
    if not PERCEPTION_PAGE.is_file():
        raise HTTPException(404, "perception.html absent du dossier du kit")
    return FileResponse(str(PERCEPTION_PAGE), media_type="text/html; charset=utf-8",
                        headers={"Cache-Control": "no-store"})


@app.get("/boite")
async def boite_page():
    if not BOITE_PAGE.is_file():
        raise HTTPException(404, "boite_noire.html absent du dossier du kit")
    return FileResponse(str(BOITE_PAGE), media_type="text/html; charset=utf-8",
                        headers={"Cache-Control": "no-store"})


@app.get("/orgue")
async def orgue_page():
    if not ORGUE_PAGE.is_file():
        raise HTTPException(404, "orgue.html absent du dossier du kit")
    return FileResponse(str(ORGUE_PAGE), media_type="text/html; charset=utf-8",
                        headers={"Cache-Control": "no-store"})


# Le sonomètre : une page qui ÉCOUTE, et qui ne parle jamais au robot. Elle n'a
# donc aucune route d'API — tout se passe dans le navigateur, micro compris.
@app.get("/sifflement")
async def sifflement_page():
    if not SIFFLEMENT_PAGE.is_file():
        raise HTTPException(404, "sifflement.html absent du dossier du kit")
    return FileResponse(str(SIFFLEMENT_PAGE), media_type="text/html; charset=utf-8",
                        headers={"Cache-Control": "no-store"})


@app.get("/tableau")
async def tableau_page():
    if not TABLEAU_PAGE.is_file():
        raise HTTPException(404, "tableau.html absent du dossier du kit")
    return FileResponse(str(TABLEAU_PAGE), media_type="text/html; charset=utf-8",
                        headers={"Cache-Control": "no-store"})


def _page_du_kit(fichier: str):
    chemin = Path(__file__).resolve().parent / fichier
    if not chemin.is_file():
        raise HTTPException(404, f"{fichier} absent du dossier du kit")
    return FileResponse(str(chemin), media_type="text/html; charset=utf-8",
                        headers={"Cache-Control": "no-store"})


@app.get("/editeur")
async def editeur_page():
    return _page_du_kit("editeur.html")


@app.get("/miroir")
async def miroir_page():
    return _page_du_kit("miroir.html")


@app.get("/coffre")
async def coffre_page():
    return _page_du_kit("coffre.html")


@app.get("/pilote")
async def pilote_page():
    return _page_du_kit("pilote.html")


# ── une photo de ce que voit le robot ───────────────────────────────────────
# Le flux MJPEG du port 8080 est public et vérifié (01/09/2026). On en prend UNE
# image et on referme. Repéré et publié d'abord par dspeers.
@app.get("/api/camera/photo")
async def camera_photo():
    ip = _robot_ip_ou_409()
    tampon = b""
    fin = time.monotonic() + 8
    try:
        async with httpx.AsyncClient(timeout=6) as c:
            async with c.stream("GET", f"http://{ip}:8080/video_stream") as r:
                async for bloc in r.aiter_bytes():
                    tampon += bloc
                    a = tampon.find(b"\xff\xd8")
                    b = tampon.find(b"\xff\xd9", a + 2) if a >= 0 else -1
                    if b > 0:
                        return Response(content=tampon[a:b + 2], media_type="image/jpeg",
                                        headers={"Cache-Control": "no-store"})
                    if len(tampon) > 4_000_000 or time.monotonic() > fin:
                        break
    except httpx.HTTPError as e:
        raise HTTPException(502, f"Flux caméra injoignable : {type(e).__name__}")
    raise HTTPException(502, "Le flux caméra n'a rendu aucune image complète.")


# ── pilotage par une IA : autorisation, configuration, journal ──────────────
class PiloteIn(BaseModel):
    mouvement: bool


@app.get("/api/pilote")
async def pilote_etat():
    script = str(Path(__file__).resolve().parent / "sirius_mcp.py")
    return {"mouvement": pilote["mouvement"], "vu": pilote["vu"],
            "journal": list(pilote["journal"]), "python": sys.executable,
            "script": script,
            "config": {"mcpServers": {"sirius": {"command": sys.executable,
                                                 "args": [script]}}}}


@app.post("/api/pilote")
async def pilote_regle(p: PiloteIn):
    pilote["mouvement"] = bool(p.mouvement)
    return {"mouvement": pilote["mouvement"]}


# ── ce que les modules v2.9.4 empruntent au helper ──────────────────────────
async def _ctx_attitude(charge: dict) -> bool:
    try:
        r = await link.request(CMD_ATTITUDE, charge, timeout=1.5)
        return bool(r.get("success"))
    except Exception:
        return False


async def _ctx_plateau(actif: bool):
    return await plateau_regle(PlateauIn(actif=actif, detection=True, posture=actif))


async def _ctx_preparer():
    await link.request(CMD_VISION, {"enabled": True})
    return await set_posture(PostureIn(posture="stand"))


async def _ctx_visage_jouer(chemin: str, boucle: bool):
    return await visage_jouer(VisageIn(chemin=chemin, boucle=boucle))


app.add_middleware(GardeOrigine)      # le dernier ajouté passe en premier

_CTX = types.SimpleNamespace(
    version=VERSION, robot_ip=lambda: _robot_ip_ou_409(), ssh=_ssh,
    ros_env=_ROS_ENV,
    ssh_args=_ssh_args, ssh_envoie=_ssh_envoie, visage_jouer=_ctx_visage_jouer,
    attitude=_ctx_attitude, plateau=_ctx_plateau, preparer=_ctx_preparer,
    limites={"yaw": 0.42, "pitch": 0.33},     # sous HEAD_LIMITS
    securite=lambda: bool(state.safety["tripped"]),
    connecte=lambda: bool(state.connected),
    repos=lambda: bool(state.repos.get("actif")),
    plateau_actif=lambda: bool(state.plateau.get("actif")))
for _mod in _MODULES.values():
    _mod.brancher(app, _CTX)


# ═══════════════════ interface web servie par le helper ═══════════════════
# Si un dossier « ui/ » est présent à côté de ce fichier, on sert le front
# dessus : une seule chose à lancer, une seule adresse à ouvrir.
# ⚠ Ce montage doit rester APRÈS toutes les routes /api, sinon il les capterait.
UI_DIR = Path(__file__).resolve().parent / "ui"


class UiFiles(StaticFiles):
    """StaticFiles + une politique de cache explicite.

    Leçon du 26/07 : après une mise à jour du kit, le navigateur continuait de
    servir son ancien « index.html » depuis le cache. Comme cet index désigne les
    bundles par leur nom haché, il rechargeait aussi l'ANCIEN JavaScript — donc
    une interface périmée, alors que le numéro de version affiché (lu par l'API)
    était bien le nouveau. Symptôme parfaitement trompeur : « je suis en 2.4 mais
    les nouveautés ne sont pas là. »

    La règle : le HTML n'est jamais mis en cache, les fichiers hachés le sont
    pour toujours (leur nom change à chaque build, donc aucun risque).
    """

    def file_response(self, *args, **kwargs):
        resp = super().file_response(*args, **kwargs)
        chemin = str(getattr(resp, "path", "") or "")
        # Le manifeste rejoint le HTML côté « jamais en cache » : il porte le
        # nom, les couleurs et la liste des icônes de l'application installée,
        # et un manifeste périmé fige ces valeurs sur le téléphone.
        if (chemin.endswith((".html", ".htm")) or chemin.endswith("index.html")
                or chemin.endswith("manifest.json")):
            resp.headers["Cache-Control"] = "no-store, must-revalidate"
            resp.headers["Pragma"] = "no-cache"
            resp.headers["Expires"] = "0"
        elif "/assets/" in chemin.replace("\\", "/"):
            resp.headers["Cache-Control"] = "public, max-age=31536000, immutable"
        return resp


if UI_DIR.is_dir():
    app.mount("/", UiFiles(directory=str(UI_DIR), html=True), name="ui")


def _ip_lan():
    """Adresse IPv4 du PC sur le réseau local, pour l'afficher au démarrage en
    mode réseau. Le socket UDP ne transmet aucune donnée : il sert seulement à
    savoir quelle interface le système utiliserait pour sortir."""
    import socket
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("8.8.8.8", 80))
        return s.getsockname()[0]
    except Exception:
        return None
    finally:
        s.close()


def main():
    global link
    ap = argparse.ArgumentParser(description=f"Helper local de {APP_NAME} ({APP_SHORT}). "
                                             f"{APP_NOTICE}")
    ap.add_argument("--robot", default=None,
                    help="IP du robot. Optionnel : sans lui, l'adresse se saisit dans l'interface.")
    ap.add_argument("--port", type=int, default=8787, help="port local du helper")
    ap.add_argument("--host", default="127.0.0.1",
                    help="interface d'écoute. 127.0.0.1 = ce PC uniquement (défaut) ; "
                         "0.0.0.0 = joignable depuis le réseau local, p.ex. un téléphone "
                         "(voir demarrer_telephone.bat). En 0.0.0.0 le pilotage est exposé "
                         "à tout le Wi-Fi, sans mot de passe.")
    ap.add_argument("--no-safety", action="store_true", help="désactive le coupe-circuit (déconseillé)")
    ap.add_argument("--no-browser", action="store_true", help="ne pas ouvrir le navigateur au démarrage")
    args = ap.parse_args()

    if args.no_safety:
        state.safety["enabled"] = False
        print("⚠ coupe-circuit moteurs DÉSACTIVÉ")

    link = RobotLink(args.robot)
    if args.robot is None:
        cible = "aucune — à choisir dans l'interface"
    elif args.robot in ("127.0.0.1", "localhost"):
        cible = "SIMULATEUR"
    else:
        cible = f"ROBOT RÉEL {args.robot}"
    print(f"{APP_NAME} v{VERSION} — helper local  (docs : /docs)")
    print(f"  {APP_SHORT} · {APP_NOTICE} L'application officielle du robot est")
    print("           celle de Hengbot ; ceci est un reverse d'explorations360.")
    print(f"  cible   : {cible}")
    print(f"  sécurité: {SAFETY_LOAD_THRESHOLD} ‰ soutenus {SAFETY_SUSTAIN_S} s → arrêt automatique")
    reseau = args.host not in ("127.0.0.1", "localhost")
    if UI_DIR.is_dir():
        print(f"  interface: http://127.0.0.1:{args.port}  ← ouvre cette adresse (sur ce PC)")
        if reseau:
            ip = _ip_lan()
            if ip:
                print(f"             http://{ip}:{args.port}  ← à ouvrir sur le téléphone (même Wi-Fi)")
            else:
                print(f"             (adresse LAN introuvable — regarde l'IP Wi-Fi du PC, port {args.port})")
    else:
        print("  interface: dossier ui/ absent → API seule (docs sur /docs)")
    if reseau:
        print("  ⚠ MODE RÉSEAU : le pilotage du robot est accessible à TOUT le Wi-Fi,")
        print("    sans mot de passe. À n'utiliser que sur un réseau de confiance.")
        print("    Le coupe-circuit reste actif ; ferme cette fenêtre pour tout couper.")
    if not args.no_browser:
        import threading, webbrowser
        threading.Timer(1.5, lambda: webbrowser.open(f"http://127.0.0.1:{args.port}")).start()

    import uvicorn
    uvicorn.run(app, host=args.host, port=args.port, log_level="warning")


if __name__ == "__main__":
    main()
