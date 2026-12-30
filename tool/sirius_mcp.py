#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""sirius_mcp.py — piloter le robot Sirius depuis une IA (Claude, ou tout client MCP).

Studio 360 pour Sirius — projet indépendant, sans lien avec Hengbot ni Anthropic.

Ce fichier est un serveur MCP en entrée/sortie standard. Il ne parle PAS au
robot : il parle au helper du Studio 360, qui doit tourner et être connecté.
Aucune dépendance, la bibliothèque standard suffit.

    1. lancer le Studio 360 et connecter le robot ;
    2. ouvrir la page « Pilotage par IA » : elle donne la configuration à coller
       dans Claude Desktop, avec les chemins de CETTE machine ;
    3. y autoriser les mouvements, si on veut que le robot bouge.

Les limites sont tenues par le helper, pas ici : sans autorisation, tout
mouvement est refusé. L'arrêt passe toujours.
"""

import base64
import json
import os
import sys
import urllib.error
import urllib.request

HELPER = os.environ.get("STUDIO360_HELPER", "http://127.0.0.1:8787").rstrip("/")
VERSIONS = ("2025-06-18", "2025-03-26", "2024-11-05")


class Refus(Exception):
    pass


def appel(outil, methode, chemin, corps=None, brut=False, delai=30):
    req = urllib.request.Request(
        HELPER + chemin, method=methode,
        data=None if corps is None else json.dumps(corps).encode("utf-8"),
        headers={"Content-Type": "application/json", "X-Studio360-Outil": outil})
    try:
        with urllib.request.urlopen(req, timeout=delai) as r:
            d = r.read()
            return d if brut else json.loads(d or b"null")
    except urllib.error.HTTPError as e:
        try:
            detail = json.loads(e.read()).get("detail")
        except Exception:
            detail = None
        raise Refus("Refusé (%d) : %s" % (e.code, detail or e.reason))
    except (urllib.error.URLError, OSError):
        raise Refus("Le Studio 360 ne répond pas sur %s. Il faut lancer "
                    "demarrer.bat et connecter le robot." % HELPER)


def _nombre(a, cle, defaut, lo, hi):
    try:
        v = float(a.get(cle, defaut))
    except (TypeError, ValueError):
        raise Refus("« %s » doit être un nombre." % cle)
    if v != v:
        raise Refus("« %s » doit être un nombre." % cle)
    return max(lo, min(hi, v))


# ─────────────────────────────── les outils ───────────────────────────────

def etat(a):
    s = appel("etat", "GET", "/api/status")
    p = appel("etat", "GET", "/api/pilote")
    return {"connecte": s.get("connected"),
            "batterie_pourcent": (s.get("battery") or {}).get("percent"),
            "posture": s.get("posture"), "humeur": s.get("emotion"),
            "vision": {k: (s.get("vision") or {}).get(k)
                       for k in ("active", "counts", "skeletons")},
            "temperature_cpu": (s.get("system") or {}).get("temperature"),
            "securite": s.get("safety"), "modes": s.get("modes"),
            "mouvements_autorises": p.get("mouvement")}


def actions(a):
    mots = str(a.get("recherche") or "").lower().split()
    noms = []
    for x in appel("actions", "GET", "/api/actions").get("actions", []):
        n = x if isinstance(x, str) else (x.get("id") or x.get("name") or "")
        if n and all(m in n.lower() for m in mots):
            noms.append(n)
    return {"total": len(noms), "actions": sorted(noms)[:120]}


def jouer(a):
    nom = str(a.get("nom") or "").strip()
    if not nom or "/" in nom or ".." in nom:
        raise Refus("Nom d'action attendu, tel que le rend l'outil « actions ».")
    return appel("jouer", "POST", "/api/action/play_ex", {"name": nom})


def marcher(a):
    sens = {"avant": (1, 0, 0), "arriere": (-1, 0, 0), "gauche": (0, 1, 0),
            "droite": (0, -1, 0), "tourner_gauche": (0, 0, 1),
            "tourner_droite": (0, 0, -1)}
    s = a.get("sens")
    if s not in sens:
        raise Refus("« sens » doit valoir : " + ", ".join(sens))
    x, y, z = sens[s]
    pas = int(_nombre(a, "pas", 2, 1, 6))
    r = appel("marcher", "POST", "/api/step",
              {"linear_x": x, "linear_y": y, "angular_z": z, "steps": pas})
    return {"ok": r.get("ok"), "sens": s, "pas": pas}


def posture(a):
    p = {"debout": "stand", "couche": "ground"}.get(a.get("posture"))
    if not p:
        raise Refus("« posture » doit valoir debout ou couche.")
    r = appel("posture", "POST", "/api/posture", {"posture": p})
    return {"ok": r.get("ok"), "posture": a["posture"]}


def orienter(a):
    lacet = _nombre(a, "gauche_droite_deg", 0, -20, 20)
    tang = _nombre(a, "avant_arriere_deg", 0, -18, 18)
    r = appel("orienter", "POST", "/api/head", {
        "cible": "body", "yaw": lacet * 0.0174533, "pitch": tang * 0.0174533})
    return {"ok": r.get("ok"), "gauche_deg": lacet, "avant_deg": tang}


def lumieres(a):
    if a.get("origine"):
        appel("lumieres", "POST", "/api/led/defaut", {})
        return {"envoye": True, "couleur": "origine"}
    c = [int(_nombre(a, k, 0, 0, 255)) for k in ("rouge", "vert", "bleu")]
    zone = a.get("zone", "tout")
    corps = {}
    if zone in ("tout", "oreilles"):
        corps["head"] = [c] * 12
    if zone in ("tout", "dos"):
        corps["body"] = [c] * 6
    if not corps:
        raise Refus("« zone » doit valoir tout, oreilles ou dos.")
    appel("lumieres", "POST", "/api/led", corps)
    return {"envoye": True, "zone": zone, "couleur": c,
            "note": "Le canal des LED n'accuse jamais réception."}


def visages(a):
    r = appel("visages", "GET", "/api/visage/animations")
    return {"gif": r.get("gif"), "lottie": r.get("lottie")}


def visage(a):
    if a.get("rendre"):
        r = appel("visage", "POST", "/api/visage/stop", {}, delai=45)
        return {"ok": r.get("ok"), "ecran": "rendu au robot"}
    r = appel("visage", "POST", "/api/visage/jouer",
              {"chemin": str(a.get("chemin") or ""),
               "boucle": bool(a.get("boucle", False))}, delai=45)
    return {"ok": r.get("ok"), "chemin": r.get("chemin")}


def voir(a):
    d = appel("voir", "GET", "/api/camera/photo", brut=True)
    return [{"type": "image", "mimeType": "image/jpeg",
             "data": base64.b64encode(d).decode("ascii")}]


def arreter(a):
    return appel("arreter", "POST", "/api/stop", {})


def _o(props=None, requis=()):
    return {"type": "object", "properties": props or {}, "required": list(requis),
            "additionalProperties": False}


LIT = {"readOnlyHint": True, "openWorldHint": False}
AGIT = {"readOnlyHint": False, "destructiveHint": False, "openWorldHint": False}
BOUGE = {"readOnlyHint": False, "destructiveHint": True, "openWorldHint": False}

OUTILS = [
    ("etat", etat, LIT, "État du robot : connexion, batterie, posture, humeur, ce que la "
     "vision détecte, et si les mouvements sont autorisés. À appeler en premier.", _o()),
    ("actions", actions, LIT, "Liste les animations du robot. Les noms sont en anglais "
     "(stand_default_hello_brief, dance, howl, sit…) : filtrer avec « recherche ».",
     _o({"recherche": {"type": "string", "description": "Mots anglais, tous requis"}})),
    ("jouer", jouer, BOUGE, "Joue une animation. FAIT BOUGER le robot. Prendre un nom "
     "exact rendu par « actions ». Éviter sauts, équilibres et acrobaties (jump, "
     "handstand, flip…) sauf demande explicite de la personne. Ne pas en lancer une "
     "autre avant la fin de la précédente.",
     _o({"nom": {"type": "string"}}, ["nom"])),
    ("marcher", marcher, BOUGE, "Fait quelques pas ou tourne sur place, puis s'arrête. FAIT "
     "SE DÉPLACER le robot, qui ne voit PAS les obstacles ni le vide. Gauche et droite "
     "sont celles du robot. Par petites quantités.",
     _o({"sens": {"type": "string", "enum": ["avant", "arriere", "gauche", "droite",
                                               "tourner_gauche", "tourner_droite"]},
         "pas": {"type": "integer", "minimum": 1, "maximum": 6, "default": 2}}, ["sens"])),
    ("posture", posture, BOUGE, "Met le robot debout ou couché. FAIT BOUGER le robot.",
     _o({"posture": {"type": "string", "enum": ["debout", "couche"]}}, ["posture"])),
    ("orienter", orienter, BOUGE, "Oriente le corps sans déplacer les pieds, robot debout. "
     "Positif = vers la gauche DU ROBOT, et penché vers l'avant. La pose tient jusqu'à la "
     "commande suivante ; 0 et 0 pour revenir. Sous 10 degrés, cela se voit à peine.",
     _o({"gauche_droite_deg": {"type": "number", "minimum": -20, "maximum": 20},
         "avant_arriere_deg": {"type": "number", "minimum": -18, "maximum": 18}})),
    ("lumieres", lumieres, AGIT, "Colore les LED du robot (oreilles, dos).",
     _o({"rouge": {"type": "integer", "minimum": 0, "maximum": 255},
         "vert": {"type": "integer", "minimum": 0, "maximum": 255},
         "bleu": {"type": "integer", "minimum": 0, "maximum": 255},
         "zone": {"type": "string", "enum": ["tout", "oreilles", "dos"]},
         "origine": {"type": "boolean", "description": "Rend la couleur d'origine"}})),
    ("visages", visages, LIT, "Liste les animations affichables sur l'écran du visage, "
     "y compris celles de la Fabrique de regards (s360_…).", _o()),
    ("visage", visage, AGIT, "Affiche une animation sur le visage (chemin rendu par "
     "« visages »), ou rend l'écran au robot avec rendre=true. Peut prendre dix secondes.",
     _o({"chemin": {"type": "string"}, "boucle": {"type": "boolean"},
         "rendre": {"type": "boolean"}})),
    ("voir", voir, LIT, "Prend UNE photo par la caméra du robot et la regarde. L'image est "
     "transmise à l'IA : à n'utiliser que si la personne le demande.", _o()),
    ("arreter", arreter, AGIT, "ARRÊT immédiat de tout mouvement. Toujours accepté.", _o()),
]
PAR_NOM = {o[0]: o for o in OUTILS}


def traiter(m):
    """Une requête JSON-RPC -> une réponse, ou None pour une notification."""
    ident, methode, p = m.get("id"), m.get("method"), m.get("params") or {}
    if "id" not in m:
        return None

    def ok(r):
        return {"jsonrpc": "2.0", "id": ident, "result": r}

    if methode == "initialize":
        v = p.get("protocolVersion")
        return ok({"protocolVersion": v if v in VERSIONS else VERSIONS[0],
                   "capabilities": {"tools": {}},
                   "serverInfo": {"name": "sirius-studio360", "version": _version()},
                   "instructions": "Robot chien Sirius, un vrai objet dans une vraie pièce. "
                   "Appeler « etat » d'abord. Les mouvements sont refusés tant que la "
                   "personne ne les a pas autorisés dans le Studio 360 : dans ce cas, le "
                   "lui dire, ne pas chercher un autre chemin. Au moindre doute, « arreter »."})
    if methode == "ping":
        return ok({})
    if methode == "tools/list":
        return ok({"tools": [{"name": n, "description": d, "inputSchema": s,
                              "annotations": an} for n, _f, an, d, s in OUTILS]})
    if methode == "tools/call":
        o = PAR_NOM.get(p.get("name"))
        if not o:
            return {"jsonrpc": "2.0", "id": ident,
                    "error": {"code": -32602, "message": "Outil inconnu"}}
        try:
            r = o[1](p.get("arguments") or {})
            contenu = r if isinstance(r, list) else [
                {"type": "text", "text": json.dumps(r, ensure_ascii=False)}]
            return ok({"content": contenu, "isError": False})
        except Refus as e:
            return ok({"content": [{"type": "text", "text": str(e)}], "isError": True})
        except Exception as e:
            return ok({"content": [{"type": "text", "text": "Erreur : %s: %s"
                                    % (type(e).__name__, e)}], "isError": True})
    return {"jsonrpc": "2.0", "id": ident,
            "error": {"code": -32601, "message": "Méthode inconnue"}}


def _version():
    try:
        with open(os.path.join(os.path.dirname(os.path.abspath(__file__)),
                               "VERSION.txt"), encoding="utf-8") as f:
            return f.read().strip()
    except OSError:
        return "?"


def main():
    # Windows ouvre stdin/stdout dans la page de code locale : sans ces deux
    # lignes, le premier accent casse la conversation.
    sys.stdin.reconfigure(encoding="utf-8")
    sys.stdout.reconfigure(encoding="utf-8", newline="\n")
    for ligne in sys.stdin:
        ligne = ligne.strip()
        if not ligne:
            continue
        try:
            m = json.loads(ligne)
        except ValueError:
            r = {"jsonrpc": "2.0", "id": None,
                 "error": {"code": -32700, "message": "JSON illisible"}}
        else:
            r = traiter(m) if isinstance(m, dict) else None
        if r is not None:
            sys.stdout.write(json.dumps(r, ensure_ascii=False) + "\n")
            sys.stdout.flush()


if __name__ == "__main__":
    main()
