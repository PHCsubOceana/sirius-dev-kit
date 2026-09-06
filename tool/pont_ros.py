#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""pont_ros.py — le pont HTTP -> ROS, a deposer SUR LE ROBOT.

Studio 360 pour Sirius — projet independant d'explorations360, sans lien ni
affiliation avec Hengbot.

╔══════════════════════════════════════════════════════════════════════════╗
║  POURQUOI CE FICHIER EXISTE                                              ║
║                                                                          ║
║  Mesure du 02/09/2026, sur le robot :                                    ║
║      ros2 service call (un processus par appel) .... 13 000 ms           ║
║      client rclpy garde en vie ......................      5 ms          ║
║                                                                          ║
║  Le cout n'est ni le robot ni le reseau : c'est le lancement d'un        ║
║  processus Python complet qui refait la decouverte DDS a chaque appel,   ║
║  pour oublier aussitot ce qu'il a trouve. Ce pont garde ses clients      ║
║  vivants et repond en quelques millisecondes.                            ║
╚══════════════════════════════════════════════════════════════════════════╝

SECURITE — a lire avant de le lancer
  Ce pont ecoute sur le reseau SANS AUTHENTIFICATION, comme deambulation.py.
  Quiconque atteint le robot peut donc appeler les services de la liste
  blanche ci-dessous. C'est un outil de developpement : ne le lance que sur un
  reseau de confiance, et arrete-le quand tu n'en as plus besoin (Ctrl+C).

  Ce qu'il NE PEUT PAS faire, par construction : seuls les services nommes
  dans SERVICES sont appelables, avec les champs declares et rien d'autre.
  Aucun service de MOUVEMENT n'y figure. Le pont ne peut pas faire marcher le
  robot, ni jouer un son.

INSTALLATION (une fois)
    scp pont_ros.py root@<IP>:/root/

LANCEMENT (a chaque demarrage du robot)
  IMPORTANT : il faut CHARGER L'ENVIRONNEMENT ROS avant, sinon `import rclpy`
  echoue et rien ne demarre. C'est la premiere cause de « pont absent ».

    ssh root@<IP> "source /opt/ros/humble/setup.bash; \
                   source /root/sirius_ros2/install/setup.bash; \
                   cd /root && python3 pont_ros.py"

  en tache de fond (survit a la fermeture de la session SSH) :

    ssh root@<IP> "source /opt/ros/humble/setup.bash; \
                   source /root/sirius_ros2/install/setup.bash; \
                   cd /root && nohup python3 pont_ros.py >/tmp/pont_ros.log 2>&1 &"

  verifier :  ssh root@<IP> "cat /tmp/pont_ros.log"
              curl http://<IP>:8791/sante

ROUTES
    GET  /sante            etat du pont et disponibilite de chaque service
    POST /appel            {"service": "<nom>", "champs": {...}}
"""

import json
import os
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

VERSION = "1.0"
PORT = int(os.environ.get("S360_PONT_PORT", "8791"))

# ── environnement ROS ────────────────────────────────────────────────────────
os.environ.setdefault("ROS_DOMAIN_ID", "33")
os.environ.setdefault("ROS_LOCALHOST_ONLY", "1")
os.environ.setdefault("CYCLONEDDS_URI", "file:///root/cyclonedds.xml")
os.environ.setdefault("RMW_IMPLEMENTATION", "rmw_cyclonedds_cpp")

try:
    import rclpy                                # noqa: E402
    from rclpy.node import Node                 # noqa: E402
except ImportError as _e:
    # Cause n1 des « pont absent » : le script a ete lance sans charger
    # l'environnement ROS. On le dit en clair plutot que de mourir sur une
    # trace d'importation que personne ne lira dans un fichier de journal.
    print("ECHEC : impossible d'importer rclpy (%s)." % _e)
    print()
    print("  L'environnement ROS n'est pas charge. Relance ainsi :")
    print("    source /opt/ros/humble/setup.bash")
    print("    source /root/sirius_ros2/install/setup.bash")
    print("    python3 /root/pont_ros.py")
    sys.exit(1)


# ── la liste blanche ─────────────────────────────────────────────────────────
# Chaque entree : (topic du service, module du type, nom du type, champs admis).
# Un champ non declare est REFUSE : le pont ne relaie que ce qu'il connait.
# Aucun service de mouvement ici, et ce n'est pas un oubli.
SERVICES = {
    "character.adjust": ("/character/adjust", "sirius_msg.srv", "AdjustState",
                         {"key": str, "delta": float}),
    "emotion.adjust":   ("/emotion_manager/adjust_emotion", "emotion_manager.srv",
                         "AdjustEmotion", {"valence_delta": float, "arousal_delta": float}),
    "emotion.satiety":  ("/emotion_manager/adjust_satiety", "emotion_manager.srv",
                         "AdjustSatiety", {"satiety_delta": float}),
    "visage.gif":       ("/lvgl_gui_node/play_gif", "lvgl_ros2_gui.srv", "PlayGif",
                         {"file_name": str, "absolute_path": str, "x": int, "y": int,
                          "width": int, "height": int, "loop_count": int,
                          "hide_eye_layer": bool}),
    "visage.lottie":    ("/lvgl_gui_node/play_lottie", "lvgl_ros2_gui.srv", "PlayLottie",
                         {"file_path": str, "x": int, "y": int, "width": int,
                          "height": int, "loop": bool, "bg_color": int,
                          "bg_opacity": int, "hide_eye_layer": bool}),
    "visage.stop_gif":  ("/lvgl_gui_node/stop_gif", "lvgl_ros2_gui.srv", "StopGif",
                         {"gif_id": str}),
    "visage.stop_lottie": ("/lvgl_gui_node/stop_lottie", "lvgl_ros2_gui.srv",
                           "StopLottie", {}),
}


def _charge(module: str, nom: str):
    """Importe un type de service. Rend None si le paquet n'est pas la —
    un service absent ne doit pas empecher les autres de fonctionner."""
    try:
        mod = __import__(module, fromlist=[nom])
        return getattr(mod, nom)
    except Exception as e:                      # paquet absent sur ce firmware
        print(f"  [!] type indisponible : {module}.{nom} ({e})", flush=True)
        return None


class Pont(Node):
    """Un noeud, des clients gardes en vie, un verrou. Rien de plus."""

    def __init__(self):
        super().__init__("s360_pont_ros")
        # PIEGE : rclpy.node.Node expose deja une propriete `clients` (en
        # lecture seule) qui liste ses clients de service. S'appeler pareil
        # rend un « can't set attribute 'clients' » au demarrage. Meme
        # precaution a prendre pour services, publishers, subscriptions,
        # timers, executor, context, handle.
        self._nos_clients = {}
        self.verrou = threading.Lock()
        self.depuis = time.time()
        self.appels = 0
        for nom, (topic, module, typ, _champs) in SERVICES.items():
            cls = _charge(module, typ)
            if cls is None:
                continue
            self._nos_clients[nom] = (self.create_client(cls, topic), cls, topic)
            print(f"  client pret : {nom:20} -> {topic}", flush=True)

    def appelle(self, nom: str, champs: dict, secondes: float = 8.0) -> dict:
        entree = self._nos_clients.get(nom)
        if entree is None:
            return {"ok": False, "erreur": f"service inconnu ou indisponible : {nom}"}
        client, cls, topic = entree
        admis = SERVICES[nom][3]
        inconnus = [k for k in champs if k not in admis]
        if inconnus:
            return {"ok": False, "erreur": f"champs refuses : {', '.join(inconnus)}"}
        req = cls.Request()
        for k, v in champs.items():
            try:
                setattr(req, k, admis[k](v))
            except Exception as e:
                return {"ok": False, "erreur": f"champ {k} : {e}"}
        with self.verrou:                        # un appel a la fois : rclpy n'aime pas mieux
            if not client.service_is_ready():
                if not client.wait_for_service(timeout_sec=3.0):
                    return {"ok": False, "erreur": f"service absent sur le robot : {topic}"}
            t0 = time.monotonic()
            futur = client.call_async(req)
            rclpy.spin_until_future_complete(self, futur, timeout_sec=secondes)
            ms = int((time.monotonic() - t0) * 1000)
        if not futur.done():
            return {"ok": False, "erreur": "le service n'a pas repondu a temps", "ms": ms}
        rep = futur.result()
        self.appels += 1
        sortie = {"ok": True, "ms": ms}
        for champ in ("success", "message", "new_value", "new_valence",
                      "new_arousal", "new_satiety", "gif_id"):
            if hasattr(rep, champ):
                sortie[champ] = getattr(rep, champ)
        return sortie

    def sante(self) -> dict:
        return {
            "ok": True, "pont": "Studio 360", "version": VERSION,
            "depuis_s": round(time.time() - self.depuis, 1),
            "appels": self.appels,
            "services": [
                {"nom": n, "topic": SERVICES[n][0],
                 "pret": bool(self._nos_clients.get(n)
                              and self._nos_clients[n][0].service_is_ready()),
                 "charge": n in self._nos_clients}
                for n in SERVICES
            ],
        }


PONT = None


class Poignee(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def _rend(self, code: int, corps: dict):
        brut = json.dumps(corps, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(brut)))
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(brut)

    def log_message(self, fmt, *args):           # journal sobre
        print("  %s %s" % (self.address_string(), fmt % args), flush=True)

    def do_GET(self):
        if self.path.split("?")[0] in ("/sante", "/", "/health"):
            self._rend(200, PONT.sante())
        else:
            self._rend(404, {"ok": False, "erreur": "route inconnue"})

    def do_POST(self):
        if self.path.split("?")[0] != "/appel":
            self._rend(404, {"ok": False, "erreur": "route inconnue"})
            return
        try:
            n = int(self.headers.get("Content-Length") or 0)
            d = json.loads(self.rfile.read(n) or b"{}")
        except Exception as e:
            self._rend(400, {"ok": False, "erreur": f"corps illisible : {e}"})
            return
        nom = (d.get("service") or "").strip()
        champs = d.get("champs") or {}
        if not isinstance(champs, dict):
            self._rend(400, {"ok": False, "erreur": "champs doit etre un objet"})
            return
        r = PONT.appelle(nom, champs, float(d.get("secondes") or 8.0))
        self._rend(200 if r.get("ok") else 400, r)


def main():
    global PONT
    print(f"Studio 360 — pont HTTP vers ROS, v{VERSION}", flush=True)
    print("  projet independant d'explorations360, sans lien avec Hengbot", flush=True)
    print("  SANS AUTHENTIFICATION : reseau de confiance uniquement.", flush=True)
    rclpy.init()
    PONT = Pont()
    fil = threading.Thread(target=rclpy.spin, args=(PONT,), daemon=True)
    fil.start()
    serveur = ThreadingHTTPServer(("0.0.0.0", PORT), Poignee)
    print(f"  en ecoute sur le port {PORT} — /sante et /appel", flush=True)
    print("  Ctrl+C pour arreter.", flush=True)
    try:
        serveur.serve_forever()
    except KeyboardInterrupt:
        print("\n  arret demande.", flush=True)
    finally:
        serveur.server_close()
        try:
            rclpy.shutdown()
        except Exception:
            pass


if __name__ == "__main__":
    main()
