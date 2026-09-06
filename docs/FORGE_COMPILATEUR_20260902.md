# La Forge — le conteneur `.avi` du Sirius, maintenant écrit

**2 septembre 2026.** Deux temps : un travail **hors ligne** sur les deux
actions officielles téléchargées le 01/09 (`stand_default_peer_brief.avi`,
`stand_default_ponder_brief.avi`), §1 à §3 ; puis une **vérification sur la
machine** le soir même, §4 — trois fichiers déposés dans `/tmp` du robot et
compilés là, **aucune action jouée, aucun moteur**.
Outil : `forge/forge.py`. Sonde : `sondes/essai_forge.ps1`.

---

## En une phrase

**Le compilateur du constructeur ne fait aucune différence entre son propre
conteneur et le nôtre** : compilés côte à côte sur le robot, le `.sact` de
l'action officielle et celui de la même action démontée puis remontée par la
Forge sont **identiques** — et une action entièrement écrite par nous compile
sans un avertissement (§4).

| Épreuve | Résultat |
|---|---|
| aller-retour sur `stand_default_peer_brief.avi` (355 242 o, 291 images) | **identique octet pour octet** |
| aller-retour sur `stand_default_ponder_brief.avi` (320 082 o, 261 images) | **identique octet pour octet** |
| conteneur écrit de zéro, relu par `libavformat` | **démultiplexé sans réserve** |
| `.sact` du témoin officiel vs `.sact` du témoin remonté (sur le robot) | **identiques**, 169 068 o |
| action neuve passée à `action_compiler` (sur le robot) | **1 compilé, 0 échec** |

---

## 1. Trois corrections à la note du 01/09

### 1.1 Le remplissage est fait d'ESPACES, pas de zéros

La note du 01/09 écrit « du JSON complété à taille fixe » puis « complété par
des zéros ». **C'est faux** : l'octet de remplissage est **0x20, l'espace**, sur
les 873 chunks des deux témoins, sans une exception.

```
piste Motion  435 à 445 octets utiles sur 500   remplissage 0x20
piste Led     124 à 132 octets utiles sur 200   remplissage 0x20
piste Ui      253 à 260 octets utiles sur 400   remplissage 0x20
```

Conséquence pratique pour qui écrit un décodeur : `strip()` sur les espaces,
pas sur les octets nuls. Un décodeur qui coupe sur `\0` rendra une chaîne
suivie de dizaines d'espaces — que `json.loads` tolère, et que d'autres
analyseurs refusent.

### 1.2 Le fichier est multiplexé par FFmpeg, et son en-tête est constant

`ISFT` porte **`Lavf61.7.100`** : les actions du constructeur sortent de
`libavformat` 61.7.100. L'en-tête qui précède les données est alors
**entièrement déterministe**, et identique dans les deux témoins, à l'octet
près :

```
@     0  RIFF 'AVI '
@    12  LIST 'hdrl'  13092 o
@    24    avih        56 o
@    88    LIST 'strl'  4244 o   strh 56 + strf 40 + JUNK 4120
@  4340    LIST 'strl'  4244 o
@  8592    LIST 'strl'  4244 o
@ 12844    JUNK         260 o    'odml' 'dmlh' réservés, jamais remplis
@ 13112  LIST 'INFO'     26 o    ISFT 13 o
@ 13146  JUNK          1016 o    marge fixe de FFmpeg
@ 14170  LIST 'movi'
@   ...  idx1                    16 o par chunk, drapeau 0x10
```

- Le `JUNK` de **4120 octets** de chaque `strl` n'est pas du bourrage : c'est un
  index OpenDML `indx` **réservé et laissé vide** — 24 octets d'en-tête
  (`wLongsPerEntry = 4`, `nEntriesInUse = 0`, `dwChunkId` = `00dc`/`01dc`/`02dc`)
  puis 256 entrées de 16 octets à zéro.
- Le `JUNK` de **260 octets** réserve de même le bloc `odml`/`dmlh`.
- Le `JUNK` de **1016 octets** est la marge que FFmpeg laisse toujours avant les
  données, pour permettre l'édition des étiquettes.

`avih` : `10000` µs/image (100,0 img/s), `110000` octets/s — soit très
exactement (500 + 200 + 400) × 100 —, drapeaux `0x910`, tampon suggéré
`1048576`, largeur `400`, hauteur `1`. Chaque `strh` déclare `vids` / `Y800`,
`dwScale = 1`, `dwRate = 100`, `dwQuality = -1`, et un tampon égal à la taille
de sa piste.

**Tout cela se reproduit.** C'est la preuve de l'aller-retour exact.

### 1.3 ★ Le piège : l'identifiant du chunk est le RANG DU FLUX, pas la piste

`00dc` ne veut pas dire « Motion ». Il veut dire **« flux numéro 0 »**. Dans les
fichiers officiels les deux coïncident, parce que les trois pistes sont toujours
présentes dans le même ordre. **Dès qu'on écrit un conteneur partiel, ils
divergent.**

> ★ **Correction du 06/09 — la forme à trois flux est minoritaire.** Sur les 103
> actions dont le `.avi` source subsiste : **56 en ont quatre** (une piste audio
> RTP de 172 octets s'intercale en flux 1), 43 en ont trois, 4 en ont **deux**
> (Motion 700 · Ui 400, sans LED). Il n'y a donc même pas besoin d'un conteneur
> partiel pour que la coïncidence se rompe : dans la forme à deux flux, la piste
> des yeux **porte `01dc`**. Un décodeur qui lit « `01dc` donc LED » y trouvera
> des paupières. La règle — reconnaître une piste à ses clés JSON, jamais à son
> rang — n'était pas une précaution : c'était la seule lecture juste.

Mesuré : un conteneur ne contenant que la piste LED, écrit avec l'identifiant
`01dc` « parce que c'est la piste 1 », déclare **un** flux — et
`libavformat` en démultiplexe **zéro paquet**. Le fichier s'ouvre, `ffprobe`
annonce même 200 images (il lit `dwLength` dans l'en-tête), et **aucune donnée
ne sort**. Une panne parfaitement silencieuse.

```
conteneur LED seule, chunks '01dc', 1 flux  ->    0 paquet démultiplexé
conteneur LED seule, chunks '00dc', 1 flux  ->  200 paquets
```

La Forge numérote donc les chunks par rang, et **reconnaît la piste à ses
clés JSON** (`FootPoint`/`cmd` → Motion, `head_led` → Led, `eye_upper` → Ui)
plutôt qu'à son rang — la seule méthode qui reste juste sur un conteneur
partiel.

*À dire dans le wiki : c'est exactement le genre de détail qui fait perdre une
soirée à celui qui vient après.*

---

## 2. L'outil

`forge/forge.py`, sans dépendance, quatre commandes plus deux utilitaires :

```
forge.py decrire   <action.avi>              structure, cadence, marges
forge.py demonter  <action.avi> <dossier>    -> Motion.jsonl, Led.jsonl,
                                                Ui.jsonl, manifeste.json
forge.py monter    <dossier> <action.avi>    -> conteneur
forge.py verifier  <action.avi>              aller-retour octet à octet
forge.py empreinte <fichier>                 FNV-1a 64, celle du .sact
forge.py fabriquer <témoin.avi> <sortie.avi> une action neuve, pose figée
```

`monter` **refuse de tronquer** : si une ligne de JSON dépasse la taille de sa
piste, l'outil s'arrête et dit de combien — il n'écrit pas un fichier
silencieusement amputé. La marge réelle est confortable : 11 % sur Motion,
34 % sur Led, 35 % sur Ui.

---

## 3. Ce que ça ne débloque PAS : les yeux

L'argument « La Forge est le chemin restant vers les yeux » **ne tient pas**, et
il faut le dire avant de le publier.

L'add-on Blender écrit bien `eye_upper` / `eye_lower` dans la piste UI des
`.avi`. Mais le 01/09 a établi deux fois que **cette piste n'est plus
consommée** sur 2.5.5 : `combo-play` sur une piste UI répond `success: true` et
ne journalise rien — *« il acquitte et il jette »* —, et le canal UDP
`/lvgl_layer` n'a aucun abonné. Le calque des yeux est orphelin **depuis la
2.4.8** (« Fully migrated to GIF emoji expressions »), donc avant la version
installée.

Écrire une piste UI impeccable ne changera rien à cela. **La voie vivante vers
le visage reste `play_gif` / `play_lottie`**, déjà éprouvée et déjà dans le kit.

Ce que La Forge débloque réellement : **Motion, LED et audio**, à 100 Hz, dans
le format natif du robot — et la lecture des 180 actions officielles comme
matière première.

---

## 4. ★ Vérification machine : le compilateur du constructeur dit oui

**Essai du 2 septembre 2026 au soir, firmware 2.5.5** (`sondes/essai_forge.ps1`,
rapport `sondes/essai_forge_20260902_1837.txt` et sa version lisible). Trois
fichiers déposés dans `/tmp` du robot, `action_compiler` lancé sur ces trois
copies — jamais sur un fichier de `/root/material`. **Rien n'a été joué.**

```
✅ s360_temoin_original.avi  motion=291(images sales écartées 0)
                             led=285(dédupliquées 6, vides écartées 0)
                             lvgl=291  gif=0  audio=0     346 Ko → 165 Ko
✅ s360_temoin_refait.avi    (chiffres identiques, à l'unité près)
✅ s360_forge_neuve.avi      motion=200 led=200(dédupliquées 0) lvgl=200
                                                              242 Ko → 113 Ko

action_compiler : 1 fichier, 1 compilé, 0 sauté, 0 échec  — pour chacun des trois.
```

### 4.1 Le résultat principal

> **Les deux `.sact` du témoin sont identiques.** Même taille (169 068 o), même
> empreinte de source, même compte d'événements. Le compilateur du constructeur
> ne fait aucune différence entre son propre conteneur et celui que nous avons
> écrit.

C'est la validation la plus forte qu'on pouvait espérer : ce n'est pas nous qui
jugeons notre travail, c'est son outil.

### 4.2 Et l'action neuve compile aussi

Le fichier **entièrement écrit par nous** — piste Motion figée, dégradé de LED,
paupières au repos — passe sans un avertissement : `motion=200`,
`led=200`, `lvgl=200`, aucune image écartée. Le compilateur a donc **lu nos
trois pistes**, pas seulement ouvert le fichier.

### 4.3 Quatre vérifications de plus, offertes par le rapport

1. **L'empreinte de source est bien un FNV-1a 64.** Le `.sact` du témoin porte
   `0x1f9b567fbc803a67` — exactement ce que la Forge calcule hors ligne sur le
   `.avi`. Notre lecture de l'en-tête est juste.
2. **La disposition annoncée par `sact_format.hpp` est exacte, à l'octet.**
   `events_off = 224 = 64 (en-tête) + 160 (SactMotion)`, et
   `blob_off = 224 + 867 × 24 = 21 032` pour le témoin,
   `224 + 600 × 24 = 14 624` pour notre action. Les deux tombent juste.
3. **La déduplication des LED est réelle et mesurable.** Le témoin passe de
   291 images LED à **285 événements** : six images consécutives identiques ont
   été fusionnées. Notre dégradé, dont aucune image ne répète la précédente,
   donne **200 pour 200** — la règle se vérifie dans les deux sens.
4. **La moitié du volume, comme annoncé.** 346 Ko → 165 Ko pour le témoin,
   242 Ko → 113 Ko pour le nôtre. Le commentaire du constructeur (« moitié du
   volume économisée » dans `bake_release_material.sh`) est exact.

### 4.4 Une chose que le rapport montre au passage

`lvgl=291` : **le compilateur compile la piste des yeux**, et produit ses 291
événements `LVGL_JSON`. La chaîne d'outils continue donc de traiter un calque
que le lecteur, lui, ne consomme plus depuis la 2.4.8. Ce n'est pas une
contradiction — c'est la trace d'une migration inachevée, et une raison de plus
de ne pas fonder l'espoir des yeux sur ce chemin (§3).

### 4.5 Ce qui reste à faire, et la prudence qui va avec

Ce qui est établi : **on sait fabriquer une action que le robot considère comme
une des siennes.** Ce qui ne l'est pas : ce qu'elle fait quand on la joue.

⚠️ **Jouer un `.avi` joue toutes ses pistes**, moteurs compris. La première
lecture d'une action écrite par nous se fera robot au sol, dégagé, à portée de
main, l'arrêt d'action prêt — et sur une piste Motion tenue dans l'enveloppe
mesurée des actions officielles (voir `MIROIR_ET_LECON_20260902.md` §2 : pieds
plantés, six nombres de corps).

Rappel : `action_compiler --verify` n'est **pas** en lecture seule — sur un
`.sact` périmé, il recompile.

---

*Travail hors ligne du 02/09/2026, puis vérification sur machine le soir même
(robot en firmware 2.5.5, trois fichiers dans `/tmp`, aucune action jouée).
Aucun secret, aucun identifiant, aucune adresse, aucun contenu du canal bêta
dans ce document.*
