#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""restaure.py — remettre dans le robot ce que le Coffre a gardé.

Studio 360 pour Sirius — projet indépendant, sans lien avec Hengbot.

LE PRINCIPE  On compare d'abord, fichier par fichier, sans rien écrire. Puis on
ne renvoie QUE ce qui manque ou diffère. Les fichiers propres au robot (ajoutés
depuis la copie) ne sont jamais supprimés.

L'ORDRE, et pourquoi
  1. la copie du PC est relue et confrontée à son empreinte ;
  2. les fichiers qui vont être remplacés sont d'abord RAPATRIÉS sur le PC, sous
     la forme d'une copie du Coffre comme les autres : la restauration se défait
     donc par la même porte ;
  3. l'envoi arrive à côté, son empreinte est relue SUR le robot, et seulement
     alors il est déplié ;
  4. on compare de nouveau. « Terminé » veut dire : zéro écart relu, pas « la
     commande n'a pas protesté ».
Coupé en route, on recommence : l'étape 1 ne retrouve que ce qui reste à faire.

LE LOGICIEL DU ROBOT  Même version seulement. Une mise à jour officielle ne
pose pas que des fichiers : elle joue aussi un script d'installation. Remettre
les fichiers de la 2.5.5 sur un robot passé en 3.x donnerait un mélange des
deux. Pour changer de version, c'est le paquet officiel qu'il faut. Le service
du robot est arrêté pendant la copie, comme le fait l'outil du constructeur ;
le robot doit donc être COUCHÉ.
"""

import hashlib
import json
import os
import re
import subprocess
import tarfile
import tempfile
import threading
import time
from pathlib import Path

from fastapi import HTTPException
from pydantic import BaseModel

import coffre as C

RESTAURABLES = ("actions", "reglages", "systeme")
ATELIER = "/root/.s360_restaure"
SERVICE = "ros2_launch.service"
NOM_COPIE = re.compile(r"^[0-9]{8}_[0-9]{6}(_avant)?$")


class PlanIn(BaseModel):
    copie: str
    lot: str


class RestaurerIn(PlanIn):
    confirme: bool = False
    couche: bool = False


class Etat:
    fil = None
    vide = {"actif": False, "etape": None, "lot": None, "copie": None,
            "plan": None, "erreur": None, "fini": False, "avant": None,
            "reste": None, "service": None}
    e = dict(vide)


def _permis(nom, chemins):
    """Le membre d'archive reste-t-il dans son lot ? (jamais de « .. »)"""
    n = nom.rstrip("/")
    return (not n.startswith("/") and ".." not in n.split("/") and "\0" not in n
            and any(n == c or n.startswith(c + "/") for c in chemins))


def archive_de(copie, lot):
    if lot not in RESTAURABLES:
        raise HTTPException(422, "Ce lot ne se restaure pas.")
    if not NOM_COPIE.match(copie or ""):
        raise HTTPException(422, "Copie inconnue.")
    d = C.DOSSIER / copie
    try:
        m = json.loads((d / "manifeste.json").read_text(encoding="utf-8"))
        info = m["lots"][lot]
        chemin = d / (lot + ".tar.gz")
        if info.get("absent") or not chemin.is_file():
            raise KeyError(lot)
    except (OSError, ValueError, KeyError):
        raise HTTPException(404, "Cette copie ne contient pas ce lot.")
    return chemin, info, m


def lire_archive(chemin, attendu, chemins):
    """→ {nom: ("f", md5) | ("l", cible) | ("d",)} ; lève si l'archive a bougé."""
    h = hashlib.sha256()
    with open(chemin, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    if h.hexdigest() != attendu:
        raise RuntimeError("La copie du PC ne correspond plus à son empreinte : "
                           "fichier abîmé ou modifié. Rien n'a été envoyé.")
    contenu = {}
    with tarfile.open(chemin, "r:gz") as t:
        for m in t:
            n = m.name.rstrip("/")
            if not _permis(n, chemins):
                raise RuntimeError("Chemin inattendu dans la copie : %s" % n[:80])
            if m.isdir():
                contenu[n] = ("d",)
            elif m.issym():
                contenu[n] = ("l", m.linkname)
            elif m.isfile() or m.islnk():
                k = hashlib.md5()
                f = t.extractfile(m)
                for b in iter(lambda: f.read(1 << 20), b""):
                    k.update(b)
                contenu[n] = ("f", k.hexdigest())
    return contenu


def _distant(ctx, ip, script, entree=None, sortie=None, secondes=900):
    """Un script bash sur le robot. Octets bruts : les noms peuvent être chinois."""
    r = subprocess.run(ctx.ssh_args(ip) + ["bash -c '" + script + "'"],
                       input=b"" if entree is None else entree,
                       stdout=sortie or subprocess.PIPE, stderr=subprocess.PIPE,
                       timeout=secondes)
    if r.returncode != 0:
        raise RuntimeError("Le robot a rendu le code %s. %s" % (
            r.returncode, r.stderr[-300:].decode("utf-8", "replace").strip()))
    return r.stdout


def lire_robot(ctx, ip, chemins):
    brut = _distant(ctx, ip,
        'set -o pipefail; cd / || exit 9; P=$(ls -d %s 2>/dev/null); '
        '[ -n "$P" ] || exit 0; '
        'find $P -type f -print0 | nice -n 19 xargs -0 -r md5sum -z || [ $? -eq 123 ] || exit 8; '
        'printf "==\\0"; find $P -type l -printf "%%p\\0%%l\\0"; '
        'printf "==\\0"; find $P -type d -print0' % " ".join(chemins))
    contenu, partie, lien = {}, 0, None
    for x in brut.split(b"\0")[:-1]:
        s = x.decode("utf-8", "surrogateescape")
        if s == "==" and lien is None:
            partie += 1
        elif partie == 0:
            contenu[s[34:]] = ("f", s[:32])
        elif partie == 1:
            if lien is None:
                lien = s
            else:
                contenu[lien], lien = ("l", s), None
        else:
            contenu[s] = ("d",)
    if brut and partie != 2:
        raise RuntimeError("Relevé du robot incomplet.")
    return contenu


def comparer(copie, robot):
    manque = sorted(n for n in copie if n not in robot)
    change = sorted(n for n in copie if n in robot and copie[n] != robot[n])
    return manque, change, sorted(n for n in robot
                                  if n not in copie and robot[n][0] != "d")


def resume(copie, manque, change, plus):
    f = [n for n in manque if copie[n][0] != "d"]
    return {"manquants": len(f), "modifies": len(change), "en_plus": len(plus),
            "dossiers": len(manque) - len(f),
            "identiques": sum(1 for v in copie.values() if v[0] != "d")
            - len(f) - len(change),
            "exemples": [[k, n.encode("utf-8", "replace").decode("utf-8")]
                         for k, l in (("manque", f), ("change", change))
                         for n in l[:12]]}


def _sha_md5(chemin, algo):
    h = hashlib.new(algo)
    with open(chemin, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def _garder_avant(ctx, ip, lot, change, version):
    """Rapatrie les fichiers qu'on va remplacer. Échoue AVANT toute écriture."""
    while True:                      # un nom par seconde : on attend le suivant
        nom = time.strftime("%Y%m%d_%H%M%S") + "_avant"
        d = C.DOSSIER / nom
        try:
            d.mkdir(parents=True)
            break
        except FileExistsError:
            time.sleep(0.3)
    a = d / (lot + ".tar.gz")
    liste = b"".join(n.encode("utf-8", "surrogateescape") + b"\0" for n in change)
    with open(a, "wb") as f:
        _distant(ctx, ip, "set -o pipefail; cd / && tar cf - --no-recursion "
                          "--null -T - | gzip -1", liste, f)
    info = C.controler(a)
    with tarfile.open(a, "r:gz") as t:
        if {m.name for m in t} != set(change):
            raise RuntimeError("La copie de précaution est incomplète : rien n'a "
                               "été modifié sur le robot.")
    info.update(archive=a.name, sensible=C.LOTS[lot]["sensible"])
    (d / "manifeste.json").write_text(json.dumps({
        "cree_le": time.strftime("%Y-%m-%d %H:%M:%S"), "firmware": version,
        "kit": ctx.version, "complet": True, "avant_restauration": True,
        "lots": {lot: info}}, ensure_ascii=False, indent=2), encoding="utf-8")
    return nom


def _colis(source, noms):
    """Réemballe les seuls fichiers utiles, avec leurs droits et leurs dates."""
    fd, tmp = tempfile.mkstemp(suffix=".tar.gz")
    os.close(fd)
    voulu, total = set(noms), 0
    with tarfile.open(source, "r:gz") as s, \
            tarfile.open(tmp, "w:gz", compresslevel=1, format=tarfile.GNU_FORMAT,
                         errors="surrogateescape", encoding="utf-8") as c:
        for m in s:
            if m.name.rstrip("/") not in voulu:
                continue
            if m.islnk() or m.isfile():
                f = s.extractfile(m)
                if m.islnk():             # lien dur : on en refait un fichier
                    m.size = f.seek(0, 2)
                    f.seek(0)
                    m.type = tarfile.REGTYPE
                    m.linkname = ""
                total += m.size
                c.addfile(m, f)
            else:
                c.addfile(m)
    return tmp, total


def _restaurer(ctx, ip, chemin, info, version, copie, lot):
    e, chemins, colis, arrete = Etat.e, C.LOTS[lot]["chemins"], None, False
    try:
        e["etape"] = "comparer"
        voulu = lire_archive(chemin, info["sha256"], chemins)
        manque, change, plus = comparer(voulu, lire_robot(ctx, ip, chemins))
        e["plan"] = resume(voulu, manque, change, plus)
        if manque or change:
            colis, taille = _colis(chemin, manque + change)
            libre = int(_distant(ctx, ip, "df -Pk /root | tail -1 | tr -s \" \" "
                                          "| cut -d\" \" -f4").split()[0]) * 1024
            poids = os.path.getsize(colis)
            if taille + poids + 100_000_000 > libre:
                raise RuntimeError("Pas assez de place sur le robot (%d Mo libres)."
                                   % (libre // 1_000_000))
            if change:
                e["etape"] = "precaution"
                e["avant"] = _garder_avant(ctx, ip, lot, change, version)
            e["etape"] = "envoyer"
            with open(colis, "rb") as f:
                r = subprocess.run(ctx.ssh_args(ip) + [
                    "mkdir -p %s && cat > %s/colis.tar.gz && md5sum %s/colis.tar.gz"
                    % (ATELIER, ATELIER, ATELIER)], stdin=f, capture_output=True,
                    timeout=1800)
            if _sha_md5(colis, "md5").encode() not in r.stdout:
                raise RuntimeError("Envoi incomplet. Le robot n'a pas été modifié.")
            e["etape"] = "remettre"
            if lot == "systeme":
                arrete = True
                e["service"] = "arrete"
                _distant(ctx, ip, "systemctl stop %s; sleep 2; "
                                  "! systemctl is-active -q %s" % (SERVICE, SERVICE),
                         secondes=90)
            _distant(ctx, ip, "cd / && tar xzpf %s/colis.tar.gz --no-overwrite-dir "
                              "&& sync" % ATELIER)
            e["etape"] = "verifier"
            m2, c2, _ = comparer(voulu, lire_robot(ctx, ip, chemins))
            e["reste"] = len(m2) + len(c2)
            # Les réglages d'un robot en marche se réécrivent tout seuls : un
            # écart y est possible sans être un échec. Ailleurs, non.
            if e["reste"] and lot != "reglages":
                raise RuntimeError("%d fichier(s) encore différents après la "
                                   "restauration, dont %s." % (e["reste"],
                                                               (m2 + c2)[0]))
        else:
            e["reste"] = 0
        e["fini"] = True
    except subprocess.TimeoutExpired:
        e["erreur"] = "Le robot n'a pas répondu à temps. Relancez la comparaison."
    except Exception as x:
        e["erreur"] = str(getattr(x, "detail", None) or x)
    finally:
        # Quoi qu'il arrive : le service repart, et l'atelier est vidé.
        try:
            if arrete:
                _distant(ctx, ip, "systemctl start %s" % SERVICE, secondes=90)
                e["service"] = "relance"
        except Exception:
            e["erreur"] = ((e["erreur"] or "") + " Le service du robot n'a pas "
                           "redémarré : éteignez puis rallumez le robot.").strip()
        try:
            _distant(ctx, ip, "rm -rf %s" % ATELIER, secondes=30)
        except Exception:
            pass
        if colis:
            os.unlink(colis)
        e.update(actif=False, etape=None)


def _lancer(cible, args, **etat):
    with C.coffre.verrou:
        if C.coffre.etat["actif"] or C.coffre.actif() or Etat.e["actif"]:
            raise HTTPException(409, "Le Coffre est déjà occupé.")
        Etat.e = {**Etat.vide, "actif": True, "etape": "comparer", **etat}
        Etat.fil = threading.Thread(target=cible, args=args, daemon=True)
        Etat.fil.start()
    return Etat.e


def _comparer_seul(ctx, ip, chemin, info, lot):
    e = Etat.e
    try:
        voulu = lire_archive(chemin, info["sha256"], C.LOTS[lot]["chemins"])
        e["plan"] = resume(voulu, *comparer(
            voulu, lire_robot(ctx, ip, C.LOTS[lot]["chemins"])))
    except subprocess.TimeoutExpired:
        e["erreur"] = "Le robot n'a pas répondu à temps."
    except Exception as x:
        e["erreur"] = str(x)
    finally:
        e.update(actif=False, etape=None)


def brancher(app, ctx):
    C.coffre.occupe = lambda: Etat.e["actif"]

    @app.get("/api/coffre/restauration")
    async def restauration_etat():
        return Etat.e

    @app.post("/api/coffre/comparer")
    async def restauration_comparer(p: PlanIn):
        """Lecture seule : dit ce qui manque ou diffère sur le robot."""
        chemin, info, _ = archive_de(p.copie, p.lot)
        return _lancer(_comparer_seul, (ctx, ctx.robot_ip(), chemin, info, p.lot),
                       lot=p.lot, copie=p.copie)

    @app.post("/api/coffre/restaurer")
    async def restauration_lancer(p: RestaurerIn):
        if not p.confirme:
            raise HTTPException(422, "Confirmation manquante.")
        chemin, info, m = archive_de(p.copie, p.lot)
        ip = ctx.robot_ip()
        version = (await ctx.ssh(ip, "head -1 /root/VERSION 2>/dev/null")).strip()
        if p.lot == "systeme":
            if not version or version != (m.get("firmware") or ""):
                raise HTTPException(409,
                    "Le robot est en %s et la copie en %s. Le logiciel ne se remet "
                    "que sur la même version : pour en changer, il faut le paquet "
                    "officiel du constructeur." % (version or "?", m.get("firmware")))
            if not p.couche:
                raise HTTPException(422, "Le robot doit être couché au sol.")
            # Une case cochée n'est pas une vérification : on demande au robot.
            # S'il ne sait plus répondre (c'est justement le cas à réparer), la
            # parole de la personne suffit.
            s = await ctx.ssh(ip, ctx.ros_env + "; timeout 12 ros2 service call "
                "/action_player/get_current_posture_full_name std_srvs/srv/Trigger "
                "2>/dev/null | grep -m1 -o \"message='[a-z_A-Z0-9]*'\"", 30)
            q = re.search(r"message='(\w+)'", s)
            if q and not q.group(1).startswith("lie"):
                raise HTTPException(409, "Le robot dit être en posture « %s ». "
                    "Couchez-le d'abord : arrêter son logiciel debout le ferait "
                    "tomber." % q.group(1))
        return _lancer(_restaurer, (ctx, ip, chemin, info, version, p.copie, p.lot),
                       lot=p.lot, copie=p.copie)
