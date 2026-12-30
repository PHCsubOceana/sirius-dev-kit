#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
La Forge — lecteur et ecrivain du conteneur d'action .avi du Hengbot Sirius.

Studio 360 pour Sirius — projet independant, sans lien avec Hengbot.
Aucun secret, aucun identifiant. Ce fichier ne parle a aucun robot :
il ne fait que lire et ecrire des fichiers locaux.

Le conteneur, tel que mesure sur deux actions officielles du firmware 2.5.5 :

    RIFF 'AVI '
      LIST hdrl
        avih                        10000 us/image -> 100,0 images/s
        LIST strl x3                'vids' / 'Y800', 1x400..500 px
          strh  strf  JUNK(4120)    JUNK = un 'indx' OpenDML reserve, vide
        JUNK(260)                   'odml'/'dmlh' reserve, vide
      LIST INFO -> ISFT             signature du multiplexeur
      JUNK(1016)                    marge fixe de FFmpeg
      LIST movi                     00dc/01dc/02dc entrelaces, une image chacun
      idx1                          16 octets par chunk

Une " image " n'est pas une image : c'est une ligne de JSON completee
par des ESPACES (0x20) jusqu'a une taille fixe.

    00dc  500 o  Motion   {"cmd":"Play_Keyframe", ... "FootPoint" ... }
    01dc  200 o  Led      {"head_led":[[r,g,b]x2], "body_led":[[r,g,b]x6]}
    02dc  400 o  Ui       {"eye_iris":{...}, "eye_pupil":{...}, ...}

Commandes :
    forge.py demonter  <action.avi> <dossier>   -> 3 .jsonl + manifeste.json
    forge.py monter    <dossier> <action.avi>   -> conteneur
    forge.py verifier  <action.avi>             -> aller-retour octet a octet
    forge.py decrire   <action.avi>             -> structure et statistiques
    forge.py empreinte <fichier>                -> FNV-1a 64 (celle du .sact)
    forge.py fabriquer <temoin.avi> <sortie.avi>  -> une action neuve, ecrite
                                                    par nous, pose figee
"""

import json
import os
import struct
import sys

# --- les trois pistes, dans l'ordre du conteneur -----------------------------
PISTES = (
    ("00dc", "Motion", 500),
    ("01dc", "Led",    200),
    ("02dc", "Ui",     400),
)
REMPLISSAGE = b" "          # espace, et non pas zero
US_PAR_IMAGE = 10000        # 100,0 images par seconde
SIGNATURE = b"Lavf61.7.100\x00"   # celle des fichiers du constructeur

# constantes reproduites du multiplexeur AVI de FFmpeg
JUNK_INDX = 4120            # 24 + 256 entrees de 16 o
JUNK_ODML = 260             # 'odml' + 'dmlh' + 248 o reserves
JUNK_MARGE = 1016           # « some padding for easier tag editing »
AVIH_TAMPON = 1048576
AVIH_DRAPEAUX = 0x910       # HASINDEX | ISINTERLEAVED | TRUSTCKTYPE


class ErreurForge(Exception):
    pass


# ============================ lecture ========================================

def _parcourir(d):
    """Rend la liste ordonnee (identifiant, offset_du_corps, taille)."""
    trouves = []

    def rec(off, fin):
        while off + 8 <= fin:
            cid = d[off:off + 4].decode("latin1")
            taille = struct.unpack("<I", d[off + 4:off + 8])[0]
            corps = off + 8
            if cid in ("RIFF", "LIST"):
                typ = d[corps:corps + 4].decode("latin1")
                trouves.append((cid + ":" + typ, corps + 4, taille - 4))
                rec(corps + 4, min(corps + taille, fin))
            else:
                trouves.append((cid, corps, taille))
            off = corps + taille + (taille & 1)

    rec(0, len(d))
    return trouves


def _rtp(brut):
    """Est-ce un paquet RTP ? Releve sur 56 actions officielles le 06/09.

    En-tete de 12 octets : version 2 dans les deux bits de poids fort, type de
    charge 8 (G.711 A-law) sur les sept bits bas du second octet, puis numero
    de sequence, horodatage et source. Les trois se verifient l'un l'autre —
    on n'en croit aucun seul.
    """
    if len(brut) < 13:
        return False
    return (brut[0] >> 6) == 2 and (brut[1] & 0x7F) in (0, 8)


def _identifier(premiere_ligne, rang):
    """Reconnait la piste a ses cles ; retombe sur le rang si le JSON est muet."""
    if isinstance(premiere_ligne, bytes):
        return "Audio" if _rtp(premiere_ligne) else "flux%d" % rang
    try:
        cles = set(json.loads(premiere_ligne).keys())
    except ValueError:
        cles = set()
    if cles & {"FootPoint", "cmd", "Body"}:
        return "Motion"
    if cles & {"head_led", "body_led"}:
        return "Led"
    if cles & {"eye_upper", "eye_lower", "eye_pupil", "eye_iris"}:
        return "Ui"
    for _cid, nom, _t in PISTES:
        if int(_cid[:2]) == rang:
            return nom
    return "flux%d" % rang


def lire(chemin):
    """Decode un conteneur. Rend un dictionnaire de pistes en texte brut."""
    with open(chemin, "rb") as f:
        d = f.read()
    if d[0:4] != b"RIFF" or d[8:12] != b"AVI ":
        raise ErreurForge("ce n'est pas un conteneur RIFF/AVI")

    elements = _parcourir(d)
    par_id = {}
    for cid, off, taille in elements:
        par_id.setdefault(cid, []).append((off, taille))

    if "avih" not in par_id:
        raise ErreurForge("en-tete avih absent")
    off, _ = par_id["avih"][0]
    avih = struct.unpack("<14I", d[off:off + 56])
    us_par_image, _octets_s, _gran, _drap, n_images, _ini, n_flux = avih[:7]

    signature = SIGNATURE
    if "ISFT" in par_id:
        off, taille = par_id["ISFT"][0]
        signature = d[off:off + taille]

    # Les chunks sont numerotes par flux (00dc = flux 0), et non par piste :
    # dans un fichier partiel, la piste LED peut occuper le flux 0. On
    # identifie donc chaque piste par les cles de son JSON, pas par son rang.
    #
    # ★ Et le conteneur a TROIS FORMES, relevees le 06/09 sur 103 actions
    # officielles — deux fichiers ne suffisaient pas a le voir :
    #   3 flux  (43 fichiers)  Motion 500 · Led 200 · Ui 400
    #   4 flux  (56 fichiers)  Motion 500 · AUDIO 172 · Led 200 · Ui 400
    #   2 flux  ( 4 fichiers)  Motion 700 · Ui 400, sans LED
    # La piste audio est BINAIRE (du RTP), pas du texte : la decoder en UTF-8
    # leve une exception, et c'est ce qui rendait 63 fichiers « illisibles ».
    # Les flux peuvent en outre avoir des CADENCES DIFFERENTES : 100 img/s pour
    # Motion et 20 pour Ui dans la forme a deux flux.
    cadences = []
    for off, taille in par_id.get("strh", []):
        h = d[off:off + 56]
        echelle, cadence = struct.unpack("<II", h[20:28])
        longueur = struct.unpack("<II", h[28:36])[1]
        cadences.append({"images_par_s": (cadence / echelle) if echelle else 0.0,
                         "images": longueur})

    pistes = {}
    tailles = {}
    ordre = []
    flux = []
    for rang in range(n_flux):
        cid = "%02ddc" % rang
        blocs = par_id.get(cid, [])
        if not blocs:
            continue
        bruts = [d[off:off + taille] for off, taille in blocs]
        nom = _identifier(bruts[0] if _rtp(bruts[0]) else
                          bruts[0].rstrip(b" ").decode("utf-8", "replace"), rang)
        info = {"nom": nom, "chunk": cid, "taille": blocs[0][1],
                "images": len(bruts), "binaire": nom == "Audio"}
        if rang < len(cadences):
            info["images_par_s"] = round(cadences[rang]["images_par_s"], 2)
        if nom == "Audio":
            info["brut"] = bruts
        else:
            lignes = [b.rstrip(b" ").decode("utf-8") for b in bruts]
            pistes[nom] = lignes
            tailles[nom] = blocs[0][1]
        flux.append(info)
        ordre.append(nom)
    if not flux:
        raise ErreurForge("aucun chunk 00dc/01dc/... dans ce conteneur")

    return {
        "us_par_image": us_par_image,
        "images": n_images,
        "flux": n_flux,
        "signature": signature.decode("latin1"),
        "tailles": tailles,
        "pistes": pistes,
        "ordre": ordre,
        "flux": flux,
    }


# ============================ ecriture =======================================

def _chunk(identifiant, charge):
    bloc = identifiant + struct.pack("<I", len(charge)) + charge
    if len(charge) & 1:
        bloc += b"\x00"
    return bloc


def _liste(typ, contenu):
    return b"LIST" + struct.pack("<I", len(contenu) + 4) + typ + contenu


def _strl(identifiant, fourcc_taille, n_images, largeur):
    strh = (
        b"vids" + b"Y800"
        + struct.pack("<I", 0)          # dwFlags
        + struct.pack("<HH", 0, 0)      # wPriority, wLanguage
        + struct.pack("<I", 0)          # dwInitialFrames
        + struct.pack("<II", 1, 100)    # dwScale, dwRate -> 100 img/s
        + struct.pack("<II", 0, n_images)
        + struct.pack("<I", fourcc_taille)
        + struct.pack("<i", -1)         # dwQuality
        + struct.pack("<I", 0)          # dwSampleSize
        + struct.pack("<4h", 0, 0, largeur, 1)
    )
    strf = struct.pack(
        "<IiiHH", 40, largeur, 1, 1, 8
    ) + b"Y800" + struct.pack("<IiiII", largeur, 0, 0, 0, 0)
    indx = (
        struct.pack("<HBB", 4, 0, 0)    # wLongsPerEntry, bIndexSubType, bIndexType
        + struct.pack("<I", 0)          # nEntriesInUse
        + identifiant                   # dwChunkId : '00dc', '01dc', '02dc'
        + b"\x00" * (JUNK_INDX - 12)   # 256 entrees reservees, jamais ecrites
    )
    return _liste(b"strl", _chunk(b"strh", strh) + _chunk(b"strf", strf)
                  + _chunk(b"JUNK", indx))


def ecrire(chemin, pistes, tailles=None, signature=SIGNATURE,
           us_par_image=US_PAR_IMAGE):
    """Ecrit un conteneur a partir de pistes de texte (une chaine par image)."""
    tailles = dict(tailles or {})
    noms = [nom for _cid, nom, _t in PISTES if nom in pistes]
    if not noms:
        raise ErreurForge("aucune piste a ecrire")
    longueurs = {len(pistes[n]) for n in noms}
    if len(longueurs) != 1:
        # Le constructeur, lui, sait ecrire des pistes de cadences differentes
        # (100 img/s pour Motion, 20 pour Ui). Nous ne le savons pas encore, et
        # il vaut mieux le dire que d'ecrire un fichier bancal en silence.
        raise ErreurForge(
            "les pistes n'ont pas le meme nombre d'images : "
            + ", ".join("%s=%d" % (n, len(pistes[n])) for n in noms)
            + ". L'ecriture a cadences differentes n'est pas encore faite ; "
            "reechantillonnez les pistes a la meme longueur.")
    n_images = longueurs.pop()

    if isinstance(signature, str):
        signature = signature.encode("utf-8") + b"\x00"

    # taille fixe de chaque piste : celle du manifeste, sinon la valeur du
    # constructeur, et on refuse en silence de tronquer une ligne trop longue.
    for cid, nom, defaut in PISTES:
        if nom not in pistes:
            continue
        taille = tailles.get(nom, defaut)
        maxi = max((len(l.encode("utf-8")) for l in pistes[nom]), default=0)
        if maxi > taille:
            raise ErreurForge(
                "piste %s : une image fait %d octets, la piste en tient %d. "
                "Aucune troncature n'est faite ; elargissez la piste dans le "
                "manifeste ou raccourcissez le JSON." % (nom, maxi, taille))
        tailles[nom] = taille

    # --- hdrl.  Le chunk d'un flux porte son RANG ('00dc' = flux 0) : dans un
    # conteneur partiel, la piste LED devient donc '00dc'. Un fichier qui
    # garderait '01dc' avec un seul flux est muet — ses chunks sont ignores au
    # demultiplexage (mesure : zero paquet).
    largeur_avih = 0
    strls = b""
    rangs = []
    for cid, nom, defaut in PISTES:
        if nom not in pistes:
            continue
        rang = ("%02ddc" % len(rangs)).encode("ascii")
        rangs.append((rang, nom))
        largeur = tailles[nom]
        largeur_avih = largeur          # FFmpeg garde le dernier flux video
        strls += _strl(rang, largeur, n_images, largeur)

    octets_par_seconde = sum(tailles[n] for n in noms) * (1000000 // us_par_image)
    avih = struct.pack(
        "<14I", us_par_image, octets_par_seconde, 0, AVIH_DRAPEAUX,
        n_images, 0, len(noms), AVIH_TAMPON, largeur_avih, 1, 0, 0, 0, 0)

    odml = b"odml" + b"dmlh" + struct.pack("<I", JUNK_ODML - 12) \
        + b"\x00" * (JUNK_ODML - 12)
    hdrl = _liste(b"hdrl", _chunk(b"avih", avih) + strls
                  + _chunk(b"JUNK", odml))

    info = _liste(b"INFO", _chunk(b"ISFT", signature))
    marge = _chunk(b"JUNK", b"\x00" * JUNK_MARGE)

    # --- movi, entrelace image par image
    corps = b""
    index = []
    for i in range(n_images):
        for rang, nom in rangs:
            taille = tailles[nom]
            texte = pistes[nom][i].encode("utf-8")
            charge = texte + REMPLISSAGE * (taille - len(texte))
            index.append((rang, 4 + len(corps), len(charge)))
            corps += _chunk(rang, charge)
    movi = _liste(b"movi", corps)

    idx1 = b"".join(
        cid + struct.pack("<III", 0x10, off, taille) for cid, off, taille in index)

    contenu = b"AVI " + hdrl + info + marge + movi + _chunk(b"idx1", idx1)
    donnees = b"RIFF" + struct.pack("<I", len(contenu)) + contenu

    with open(chemin, "wb") as f:
        f.write(donnees)
    return len(donnees)


# ============================ commandes ======================================

def empreinte_fnv1a64(donnees):
    """FNV-1a 64 bits : l'empreinte que le .sact garde de son .avi source."""
    h = 0xcbf29ce484222325
    for octet in donnees:
        h ^= octet
        h = (h * 0x100000001b3) & 0xFFFFFFFFFFFFFFFF
    return h


def cmd_empreinte(chemin):
    with open(chemin, "rb") as f:
        d = f.read()
    print("%-40s  taille %d  FNV-1a 64 = 0x%016x"
          % (os.path.basename(chemin), len(d), empreinte_fnv1a64(d)))


def cmd_fabriquer(temoin, sortie, images=200):
    """Fabrique une action ENTIEREMENT ecrite par nous, a partir d'un temoin.

    - Motion : la premiere image du temoin, figee, repetee. La pose ne varie
      donc pas d'une image a l'autre. Ce fichier n'est pas fait pour etre joue
      a l'aveugle : jouer un .avi joue TOUTES ses pistes, moteurs compris.
    - Led    : un degrade de teinte, a 35 % de luminosite.
    - Ui     : la position de repos des paupieres.
    """
    import colorsys
    a = lire(temoin)
    if "Motion" not in a["pistes"]:
        raise ErreurForge("le temoin n'a pas de piste Motion")
    pose = a["pistes"]["Motion"][0]
    repos = ('{"eye_iris": {"pos_y": 0, "pos_z": 0, "scale_y": 1.0, '
             '"scale_z": 1.0, "rot_x": 0}, "eye_pupil": {"pos_y": 0, '
             '"pos_z": 0, "scale_y": 1.0, "scale_z": 1.0, "rot_x": 0}, '
             '"eye_upper": {"pos_z": -90, "scale_z": 1.0}, '
             '"eye_lower": {"pos_z": 90, "scale_z": 1.0}}')
    led = []
    for i in range(images):
        r, v, b = colorsys.hsv_to_rgb(float(i) / images, 1.0, 0.35)
        c = [int(r * 255), int(v * 255), int(b * 255)]
        led.append(json.dumps({"head_led": [c, c], "body_led": [c] * 6},
                              separators=(", ", ": ")))
    pistes = {"Motion": [pose] * images, "Led": led, "Ui": [repos] * images}
    taille = ecrire(sortie, pistes, tailles=a["tailles"],
                    signature=b"Studio360 forge\x00")
    print("%s : %d octets, %d images (%.2f s), 3 pistes, pose figee"
          % (sortie, taille, images, images / 100.0))
    print("empreinte FNV-1a 64 = 0x%016x"
          % empreinte_fnv1a64(open(sortie, "rb").read()))


def cmd_decrire(chemin):
    a = lire(chemin)
    n = a["images"]
    print("fichier      : %s (%d octets)" % (os.path.basename(chemin),
                                             os.path.getsize(chemin)))
    print("cadence      : %d us/image  ->  %.1f images/s"
          % (a["us_par_image"], 1000000.0 / a["us_par_image"]))
    print("duree        : %d images  ->  %.2f s"
          % (n, n * a["us_par_image"] / 1000000.0))
    print("multiplexeur : %s" % a["signature"].strip("\x00"))
    for nom, lignes in a["pistes"].items():
        taille = a["tailles"][nom]
        longueurs = [len(l.encode("utf-8")) for l in lignes]
        print("piste %-7s: %3d images, %d o par image, "
              "utile %d a %d o (%.0f %% de marge)"
              % (nom, len(lignes), taille, min(longueurs), max(longueurs),
                 100.0 * (taille - max(longueurs)) / taille))
        try:
            objet = json.loads(lignes[0])
            print("              cles : %s" % ", ".join(objet.keys()))
        except ValueError as e:
            print("              JSON illisible sur la premiere image : %s" % e)
    if len(a["pistes"]) < 3:
        print("attention   : conteneur partiel (%s). Le lecteur du robot joue "
              "un .avi en entier ; pour n'agir que sur une piste, passez par "
              "material_save + combo-play, qui prend les pistes une a une."
              % ", ".join(a["ordre"]))


def cmd_demonter(chemin, dossier):
    a = lire(chemin)
    os.makedirs(dossier, exist_ok=True)
    for nom, lignes in a["pistes"].items():
        cible = os.path.join(dossier, nom + ".jsonl")
        with open(cible, "w", encoding="utf-8", newline="\n") as f:
            for l in lignes:
                f.write(l + "\n")
        print("%-24s %3d images" % (nom + ".jsonl", len(lignes)))
    manifeste = {
        "source": os.path.basename(chemin),
        "us_par_image": a["us_par_image"],
        "images": a["images"],
        "signature": a["signature"],
        "tailles": a["tailles"],
    }
    with open(os.path.join(dossier, "manifeste.json"), "w",
              encoding="utf-8") as f:
        json.dump(manifeste, f, ensure_ascii=False, indent=2)
        f.write("\n")
    print("manifeste.json           %s" % json.dumps(manifeste["tailles"]))


def _charger_dossier(dossier):
    chemin = os.path.join(dossier, "manifeste.json")
    manifeste = {}
    if os.path.exists(chemin):
        with open(chemin, encoding="utf-8") as f:
            manifeste = json.load(f)
    pistes = {}
    for _cid, nom, _t in PISTES:
        f_piste = os.path.join(dossier, nom + ".jsonl")
        if os.path.exists(f_piste):
            with open(f_piste, encoding="utf-8") as f:
                pistes[nom] = [l.rstrip("\n") for l in f if l.strip()]
    return pistes, manifeste


def cmd_monter(dossier, sortie):
    pistes, manifeste = _charger_dossier(dossier)
    if not pistes:
        raise ErreurForge("aucun fichier Motion.jsonl / Led.jsonl / Ui.jsonl "
                          "dans %s" % dossier)
    taille = ecrire(
        sortie, pistes,
        tailles=manifeste.get("tailles"),
        signature=manifeste.get("signature", SIGNATURE.decode("latin1"))
        .encode("latin1"),
        us_par_image=manifeste.get("us_par_image", US_PAR_IMAGE))
    print("%s ecrit : %d octets, %d images"
          % (sortie, taille, len(next(iter(pistes.values())))))


def cmd_verifier(chemin):
    """Aller-retour : on demonte en memoire, on remonte, on compare octet a octet."""
    with open(chemin, "rb") as f:
        origine = f.read()
    a = lire(chemin)
    import tempfile
    fd, tmp = tempfile.mkstemp(suffix=".avi")
    os.close(fd)
    try:
        ecrire(tmp, a["pistes"], tailles=a["tailles"],
               signature=a["signature"].encode("latin1"),
               us_par_image=a["us_par_image"])
        with open(tmp, "rb") as f:
            refait = f.read()
    finally:
        os.unlink(tmp)

    if refait == origine:
        print("IDENTIQUE : %d octets, %d images, aller-retour exact."
              % (len(origine), a["images"]))
        return 0
    print("DIFFERENT : origine %d o, refait %d o" % (len(origine), len(refait)))
    n = min(len(origine), len(refait))
    ecarts = [i for i in range(n) if origine[i] != refait[i]]
    print("  %d octets differents ; premiers offsets : %s"
          % (len(ecarts), ecarts[:12]))
    for i in ecarts[:4]:
        print("    @%d  origine %s  refait %s"
              % (i, origine[max(0, i - 8):i + 8].hex(),
                 refait[max(0, i - 8):i + 8].hex()))
    return 1


def main(argv):
    if len(argv) < 2:
        print(__doc__)
        return 2
    cmd = argv[1]
    try:
        if cmd == "decrire" and len(argv) == 3:
            cmd_decrire(argv[2])
        elif cmd == "demonter" and len(argv) == 4:
            cmd_demonter(argv[2], argv[3])
        elif cmd == "monter" and len(argv) == 4:
            cmd_monter(argv[2], argv[3])
        elif cmd == "verifier" and len(argv) == 3:
            return cmd_verifier(argv[2])
        elif cmd == "empreinte" and len(argv) == 3:
            cmd_empreinte(argv[2])
        elif cmd == "fabriquer" and len(argv) in (4, 5):
            cmd_fabriquer(argv[2], argv[3],
                          int(argv[4]) if len(argv) == 5 else 200)
        else:
            print(__doc__)
            return 2
    except ErreurForge as e:
        print("erreur : %s" % e)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
