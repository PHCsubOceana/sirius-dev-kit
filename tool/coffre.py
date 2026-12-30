#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""coffre.py — garder sur son PC une copie de ce qu'il y a dans son robot.

Studio 360 pour Sirius — projet indépendant, sans lien avec Hengbot.

Pourquoi : le serveur de mise à jour du constructeur ne répondait plus fin 2026.
Si le robot perd son firmware, ses actions ou ses réglages, rien ne garantit
qu'on pourra les retélécharger.

CE QU'IL FAIT  Il LIT le robot par SSH et range des archives sur le PC, avec
leur empreinte et un inventaire. Il n'écrit rien sur le robot.

CE QU'IL NE FAIT PAS  Ce n'est pas une image complète du disque. Remettre une
copie dans le robot est l'affaire de restaure.py, à part et à dessein : ce
fichier-ci ne contient aucune commande qui écrive sur le robot.

VIE PRIVÉE  Le lot « réglages » peut contenir le mot de passe du Wi-Fi, des
clés d'API et des conversations avec le robot. Les autres lots contiennent le
logiciel du constructeur : copie personnelle, à ne pas redistribuer. D'où un
dossier HORS du kit, qui ne peut pas partir dans une archive publiée.
"""

import hashlib
import json
import os
import shutil
import subprocess
import tarfile
import tempfile
import threading
import time
from pathlib import Path

from fastapi import HTTPException
from pydantic import BaseModel

DOSSIER = Path(os.environ.get("STUDIO360_COFFRE",
                              str(Path.home() / "Studio360_Sirius" / "coffre")))

# Chemins écrits en dur : rien de ce qui vient de la page n'entre dans la
# commande SSH, seulement des noms de lots.
LOTS = {
    "actions":  {"chemins": ["root/material"], "sensible": False},
    "reglages": {"chemins": ["userdata", "root/.ota_channel",
                             "root/cyclonedds.xml"], "sensible": True},
    "systeme":  {"chemins": ["root/sirius_ros2", "root/VERSION",
                             "root/esp32_burn"], "sensible": False},
    "ota":      {"chemins": ["root/.ota_backup"], "sensible": False},
}


class SauverIn(BaseModel):
    lots: list


class Coffre:
    def __init__(self):
        self.verrou = threading.Lock()
        self.fil = None
        self.proc = None
        self.annule = False
        self.occupe = lambda: False      # posé par restaure.py
        self.etat = {"actif": False, "lot": None, "octets": 0, "attendu": None,
                     "faits": [], "erreur": None, "dossier": None}

    def actif(self):
        return self.fil is not None and self.fil.is_alive()


coffre = Coffre()


def _presents(chemins):
    return " ".join(chemins)


def controler(chemin):
    """Relit l'archive en entier : empreinte, nombre de fichiers, taille utile.

    Une archive tronquée a une taille et un nom tout à fait plausibles ; seule
    la relecture jusqu'au bout prouve qu'elle est complète.
    """
    h = hashlib.sha256()
    with open(chemin, "rb") as f:
        for bloc in iter(lambda: f.read(1 << 20), b""):
            h.update(bloc)
    n = total = 0
    with tarfile.open(chemin, "r|gz") as t:
        for m in t:
            if m.isfile():
                n += 1
                total += m.size
    return {"sha256": h.hexdigest(), "fichiers": n, "octets_utiles": total,
            "octets": os.path.getsize(chemin)}


def _sauver(ctx, ip, lots, tailles, version):
    C = coffre
    dossier = DOSSIER / time.strftime("%Y%m%d_%H%M%S")
    manifeste = {"cree_le": time.strftime("%Y-%m-%d %H:%M:%S"),
                 "firmware": version, "kit": ctx.version, "lots": {},
                 "avertissement": "Copie personnelle. Contient le logiciel du "
                 "constructeur ; le lot reglages peut contenir mot de passe Wi-Fi, "
                 "cles d'API et conversations. Ne pas partager."}
    try:
        dossier.mkdir(parents=True)
        C.etat["dossier"] = str(dossier)
        for lot in lots:
            if C.annule:
                break
            C.etat.update(lot=lot, octets=0, attendu=tailles.get(lot))
            final = dossier / (lot + ".tar.gz")
            tmp = dossier / (lot + ".partiel")
            # ls -d ne garde que ce qui existe ; nice laisse le robot respirer.
            # tar rend 1 quand un fichier change pendant la lecture : normal sur
            # une machine vivante. 2 est une vraie erreur.
            distant = (
                "cd / && P=$(ls -d %s 2>/dev/null); [ -n \"$P\" ] || exit 44; "
                "nice -n 19 tar cf - $P | nice -n 19 gzip -1; "
                "S=(${PIPESTATUS[@]}); [ ${S[0]} -le 1 ] && [ ${S[1]} -eq 0 ]"
                % _presents(LOTS[lot]["chemins"]))
            with open(tmp, "wb") as f, tempfile.TemporaryFile() as err:
                C.proc = subprocess.Popen(
                    ctx.ssh_args(ip) + ["bash -c '" + distant + "'"],
                    stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=err)
                for bloc in iter(lambda: C.proc.stdout.read(1 << 18), b""):
                    f.write(bloc)
                    C.etat["octets"] += len(bloc)
                code = C.proc.wait()
                err.seek(0)
                message = err.read()[-400:].decode("utf-8", "replace").strip()
            if C.annule:
                tmp.unlink(missing_ok=True)
                break
            if code == 44:
                tmp.unlink(missing_ok=True)
                manifeste["lots"][lot] = {"absent": True}
                C.etat["faits"].append({"lot": lot, "absent": True})
                continue
            if code != 0:
                tmp.unlink(missing_ok=True)
                raise RuntimeError("%s : le robot a rendu le code %s. %s"
                                   % (lot, code, message))
            infos = controler(tmp)
            if not infos["fichiers"]:
                tmp.unlink(missing_ok=True)
                raise RuntimeError("%s : archive vide." % lot)
            os.replace(tmp, final)
            infos["archive"] = final.name
            infos["sensible"] = LOTS[lot]["sensible"]
            manifeste["lots"][lot] = infos
            C.etat["faits"].append({"lot": lot, "octets": infos["octets"],
                                    "fichiers": infos["fichiers"]})
    except Exception as e:
        C.etat["erreur"] = str(e)
    finally:
        manifeste["complet"] = not C.annule and not C.etat["erreur"]
        try:
            if any(not v.get("absent") for v in manifeste["lots"].values()):
                (dossier / "manifeste.json").write_text(
                    json.dumps(manifeste, ensure_ascii=False, indent=2),
                    encoding="utf-8")
            elif dossier.is_dir():
                shutil.rmtree(dossier, ignore_errors=True)
                C.etat["dossier"] = None
        except OSError as e:
            C.etat["erreur"] = C.etat["erreur"] or str(e)
        if C.annule:
            C.etat["erreur"] = C.etat["erreur"] or "annule"
        C.proc = None
        C.etat.update(actif=False, lot=None)


def brancher(app, ctx):
    @app.get("/api/coffre")
    async def coffre_etat():
        copies = []
        if DOSSIER.is_dir():
            for m in sorted(DOSSIER.glob("*/manifeste.json"), reverse=True):
                try:
                    j = json.loads(m.read_text(encoding="utf-8"))
                except (OSError, ValueError):
                    continue
                copies.append({
                    "date": j.get("cree_le"), "firmware": j.get("firmware"),
                    "complet": bool(j.get("complet")), "dossier": str(m.parent),
                    "id": m.parent.name, "avant": bool(j.get("avant_restauration")),
                    "octets": sum(v.get("octets", 0) for v in j["lots"].values()),
                    "lots": [k for k, v in j["lots"].items() if not v.get("absent")]})
        return {**coffre.etat, "racine": str(DOSSIER), "copies": copies,
                "lots": {k: v["sensible"] for k, v in LOTS.items()}}

    async def _mesurer(ip):
        cmd = "cat /root/VERSION 2>/dev/null | head -1 | sed 's/^/V /'; "
        for lot, d in LOTS.items():
            cmd += ("K=$(cd / && du -skc %s 2>/dev/null | tail -1 | cut -f1); "
                    "echo \"L %s ${K:-0}\"; " % (_presents(d["chemins"]), lot))
        s = await ctx.ssh(ip, cmd, 90)
        tailles, version = {}, None
        for l in s.splitlines():
            m = l.split()
            if len(m) == 3 and m[0] == "L" and m[1] in LOTS and m[2].isdigit():
                tailles[m[1]] = int(m[2]) * 1024
            elif len(m) == 2 and m[0] == "V":
                version = m[1]
        if not tailles:
            raise HTTPException(502, "Le robot n'a pas répondu en SSH : %s"
                                % s.strip()[-200:])
        return tailles, version

    @app.get("/api/coffre/inventaire")
    async def coffre_inventaire():
        tailles, version = await _mesurer(ctx.robot_ip())
        base = DOSSIER
        while not base.exists():
            base = base.parent
        return {"tailles": tailles, "firmware": version,
                "libre": shutil.disk_usage(base).free}

    @app.post("/api/coffre/sauver")
    async def coffre_sauver(p: SauverIn):
        lots = [l for l in LOTS if l in p.lots]
        if not lots:
            raise HTTPException(422, "Aucun lot choisi.")
        ip = ctx.robot_ip()
        with coffre.verrou:
            if coffre.actif() or coffre.etat["actif"] or coffre.occupe():
                raise HTTPException(409, "Une sauvegarde est déjà en cours.")
            coffre.etat = {"actif": True, "lot": None, "octets": 0,
                           "attendu": None, "faits": [], "erreur": None,
                           "dossier": None}
        try:
            inv = await coffre_inventaire()
            besoin = sum(inv["tailles"].get(l, 0) for l in lots)
            if besoin + 200_000_000 > inv["libre"]:
                raise HTTPException(507, "Pas assez de place sur le PC : il faut "
                                         "environ %d Mo." % (besoin // 1_000_000))
        except BaseException:
            coffre.etat["actif"] = False
            raise
        coffre.annule = False
        coffre.fil = threading.Thread(target=_sauver, daemon=True, args=(
            ctx, ip, lots, inv["tailles"], inv["firmware"]))
        coffre.fil.start()
        return coffre.etat

    @app.post("/api/coffre/annuler")
    async def coffre_annuler():
        coffre.annule = True
        p = coffre.proc
        if p is not None:
            p.kill()
        return {"ok": True}
