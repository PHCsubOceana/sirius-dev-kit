# Le format d'action `.avi` du Sirius — décodé

**1er septembre 2026, firmware 2.5.5.** Obtenu en lecture seule via
`GET /api/v1/action-file/download`, puis dissection hors ligne.
Fichiers témoins : `stand_default_peer_brief.avi` (355 242 o, 291 images) et
`stand_default_ponder_brief.avi` (320 082 o, 261 images).

> À notre connaissance, ce format n'a **jamais été publié** — ni par le
> constructeur, ni par un tiers. La page « Blender » de sa documentation décrit
> l'add-on ActionCommander et l'export, mais pas une ligne sur le conteneur.

---

## 1. C'est un vrai fichier AVI

Pas un format maison déguisé : un conteneur **RIFF/AVI standard**, lisible par
n'importe quel outil AVI.

```
RIFF (AVI )
  LIST (hdrl)
    avih                       micro-s/image = 10000  →  100,0 images/s
    LIST (strl) × 3            trois flux, tous « vids », codec Y800
      strh / strf / JUNK
  LIST (INFO) → ISFT
  LIST (movi)
    00dc × N   01dc × N   02dc × N
  idx1
```

- **100 images par seconde**, exactement (`dwMicroSecPerFrame = 10000`).
- Résolution déclarée : **400 × 1 pixel**, codec **`Y800`** (gris 8 bits).
- **Trois flux vidéo** de même longueur, une image chacun par pas de 10 ms.

L'astuce est là : une « image » n'est pas une image. C'est **une ligne de N
octets de texte JSON**, complétée par des zéros jusqu'à une taille fixe.

## 2. Les trois pistes

| Flux | Chunk | Taille fixe | Contenu |
|---|---|---|---|
| 0 | `00dc` | **500 o** | **Motion** — `{"cmd":"Play_Keyframe","acc":"Fastest","speed":"Fastest","time":10,"Body":{…},"FootPoint":{…},"Head":{…}}` |
| 1 | `01dc` | **200 o** | **LED** — `{"head_led":[[r,g,b]×2],"body_led":[[r,g,b]×6]}` |
| 2 | `02dc` | **400 o** | **UI / yeux** — `{"eye_iris":{…},"eye_pupil":{…},"eye_upper":{…},"eye_lower":{…}}` |

La piste **Wav** n'est pas dans le conteneur : elle vit à côté, en fichier
`.wav` 16 kHz mono (16 000 Hz, 1 canal — vérifié).

**Le `time: 10` de la piste Motion confirme la cadence de 100 Hz**, et c'est la
même valeur que celle annoncée par la spec du constructeur pour son API
« Performance » — celle qui répond 404 sur cette machine.

**La piste LED ne pilote que 2 LED de tête et 6 de corps.** Notre kit en adresse
**12 de tête (les mini-LED d'oreilles, une par une) + 6 de corps**. Sur ce point,
Studio 360 va plus loin que le format natif du constructeur.

## 3. Les mêmes pistes existent aussi en fichiers séparés

`/root/material/actions/` contient les `.avi` **et** quatre sous-dossiers de
pistes décomposées, exactement ceux qu'attend `material_save(…, subdir)` :

```
/root/material/actions/Led/     lie_default_crying_brief_Led.json
/root/material/actions/Motion/  lie_default_crying_brief_Motion.json
/root/material/actions/UI/      lie_default_crying_brief_Ui.json
/root/material/actions/Wav/     lie_default_crying_brief.wav
```

Format des `.json` : **une ligne = une image** (JSONL), même schéma que dans le
conteneur. C'est ce que `POST /api/v1/material/combo-play` rejoue, piste par
piste, chacune optionnelle :

```
material_combo_play(led_file, motion_file, ui_file, wav_file)
material_save(filename, local_path, subdir)   subdir ∈ {Led, Motion, UI, Wav}
```

➡️ **On peut donc jouer une piste UI seule, sans toucher aux moteurs.**

## 4. ★ Le rig des yeux

`/root/material/image/` contient les habillages : `default_1.0`, `layer_double`,
`super_power`, `Husky`, `cat`, `Wheatley`. Chacun est un montage de **six
calques PNG numérotés en profondeur** :

```
1_immobility_01_forefront.png    2_immobility_02_forefront.png
3_eye_upper_01.png               4_eye_lower_02.png
5_eye_pupil_03.png               6_eye_iris_04.png
```

La piste UI **transforme ces calques**. Chaque image porte quatre groupes :

| Groupe | Champs | Plage relevée sur 552 images réelles |
|---|---|---|
| `eye_upper` | `pos_z`, `scale_z` | **−90 → +6** (−90 = grand ouvert, vers 0 = se ferme) |
| `eye_lower` | `pos_z`, `scale_z` | **+90 → −23** (+90 = grand ouvert, vers 0 = se ferme) |
| `eye_pupil` | `pos_y`, `pos_z`, `scale_y`, `scale_z`, `rot_x` | `pos_y` −12→+14, `pos_z` −22→+20 |
| `eye_iris` | `pos_y`, `pos_z`, `scale_y`, `scale_z`, `rot_x` | `pos_y` −8→+5, `pos_z` −13→+11 |

**Repos** (relevé sur une piste neutre) :
`eye_upper.pos_z = -90`, `eye_lower.pos_z = 90`, iris et pupille à 0,
toutes les échelles à `1.0`, `rot_x = 0`.

Exemple, le plissement de `stand_default_peer_brief` (une valeur sur douze) :

```
eye_upper.pos_z : -90 -90 -58 -42 -41 -41 -41 -39 -38 -38 -43 -49 … -18 -1 -4 -74 -90
eye_lower.pos_z :  90  90  59  10  -1  -1  -1  -7 -14 -15 -19 -23 … -14 -8 -4  73  89
```

### Deux marges inexploitées

- **`scale_y`, `scale_z` et `rot_x` valent invariablement 1.0 et 0** dans les
  deux actions officielles analysées. Le format permet d'écraser, d'étirer et de
  faire pivoter un œil — **le constructeur ne s'en sert jamais.**
- La piste LED du format natif s'arrête à 2+6, quand le matériel en accepte 12+6.

## 5. Ce que ça ouvre

1. **Écrire une piste UI et la jouer** — `material_save` en sous-dossier `UI`,
   puis `combo-play` avec le seul `ui_file`. Aucun moteur sollicité.
   C'est la réouverture du dossier « les yeux », clos par un résultat négatif
   depuis juillet : la conclusion « les yeux ne sont pas pilotables » valait pour
   **le canal UDP**, et reste vraie pour lui. Il existait une autre porte.
2. **Compiler nos propres `.avi`** — trois flux `Y800` de JSON complété, 100 Hz,
   dans un conteneur RIFF standard. N'importe quelle bibliothèque AVI suffit.
   C'est « La Forge », et l'obstacle technique vient de tomber.
3. **Décompiler les 180 actions officielles** — chaque `.avi` est une source
   lisible de pose, de lumière et d'expression, à 100 Hz. Matière première pour
   analyser le vocabulaire gestuel du robot.

## 6. Précautions

- ⚠️ **`material_upload` d'un `.avi` joue l'action complète** — donc les moteurs.
  Pour tout essai d'expression, passer par `material_save` en sous-dossier `UI`
  puis `combo-play` avec `ui_file` seul.
- Nos fichiers doivent porter un préfixe distinctif (`s360_`) et ne jamais
  écraser un fichier officiel (`is_official: true` dans `material/local-list`).
- `POST /material/delete` ne supprime que sous `/userdata` : tout ce qu'on écrit
  ailleurs se nettoie à la main.
- Rester dans l'enveloppe des valeurs **observées** tant que les butées réelles
  ne sont pas connues.

## 7. ★ Le format `.sact` — documenté par le constructeur, sur le robot

Le fichier d'en-tête source **`sact_format.hpp`** est présent sur la machine
(`install/action_player_node/include/action_player_node/`, 5 719 o). Il donne la
structure exacte, ses motivations et ses règles. Résumé fidèle.

### Pourquoi il existe

Les pistes Motion / UI / LED d'un `.avi` sont du **JSON en texte complété par des
zéros**. À la lecture, chaque image demande : démultiplexage FFmpeg → retrait du
remplissage → analyse JSON → structure. Le commentaire précise que l'animation
d'attente, rejouée toute la nuit, **domine le coût du fil de lecture, mesuré au
profileur sur la machine réelle**. Le `.sact` précalcule tout : la lecture
devient **`mmap` + publication d'événements**.

### La règle de distribution — importante

> Les produits publiés **n'emportent que le `.sact`, pas le `.avi`**
> (script `bake_release_material.sh`, « moitié du volume économisée »).
> L'en-tête retient l'empreinte et la taille du `.avi` source : **si le `.avi`
> est présent** (machine de développement), le lecteur vérifie et **retombe sur
> le chemin FFmpeg** en cas de désaccord ; **s'il est absent** (forme publiée),
> le `.sact` est cru sur parole.

Et une frontière posée noir sur blanc par le constructeur :

> « Généré par `action_compiler` […] ; **l'écriture à la main ou par un tiers
> n'est pas prise en charge.** »

À citer telle quelle si l'on publie sur le sujet : le format est *documenté*,
il n'est pas *ouvert*.

### La structure

```c
kMagic   = 0x54434153  // "SACT" en petit-boutien
kVersion = 1

[SactHeader 64 o] [SactMotion 160 o] [SactEvent × N, 24 o] [zone blob]

struct SactHeader {          // 64 octets
  uint32 magic; uint16 version; uint16 header_size;
  uint64 source_hash;        // FNV-1a 64 du .avi entier
  uint64 source_size;
  uint32 event_count; uint32 flags;
  uint64 events_off; uint64 blob_off; uint64 blob_len;
  uint8  reserved[8];
};

struct SactMotion { double ×20; };   // 160 o : 4 pattes ×3, corps ×3,
                                     // roulis/tangage/lacet, tête ×2

struct SactLed {                     // 94 o
  uint8 has_head, has_body, pad[2];
  uint8 head_colors[36];             // 12 LED × RGB
  uint8 body_colors[18];             //  6 LED × RGB
  uint8 motor_colors[36];            //  4 groupes × 3 LED × RGB
};

struct SactEvent {                   // 24 o
  uint8 type; uint8 flags; uint16 pad;
  int32 pts_ms;                      // < 0 = pas d'horodatage
  uint64 off; uint64 len;            // offsets absolus dans le fichier
};
```

### Les six types d'événement

| Type | Charge utile | Destination |
|---|---|---|
| `MOTION` (1) | `SactMotion` [+ `SactLed`] | publication de l'état de mouvement |
| `LVGL_JSON` (2) | JSON UTF-8 | `publishLvglLayer` — **les images UI avec `eye_`** |
| `GIF` (3) | **un GIF binaire** | `play_embedded_gif` |
| `LED` (4) | `SactLed` | requête au contrôleur de LED |
| `AUDIO_RTP` (5) | paquets RTP | flux audio |
| `AUDIO_PCM` (6) | PCM 16 kHz mono S16 | flux audio |

**Une action peut donc embarquer un GIF**, et de l'audio en RTP ou en PCM. Notre
décodage du 01/09 ne voyait que trois flux vidéo : le conteneur en accepte
davantage.

### ★ Les 12 LED de moteurs, confirmées — et leur nature précisée

`motor_colors[36]` = **4 groupes × 3 LED × RGB**. C'est la « troisième famille de
LED » entrevue le 30 août dans la spec (`motor_led`, 12 LED de jambes). Elle
existe bel et bien.

Mais le commentaire ajoute une nuance décisive : *« motor est une **projection
dérivée** de body, calculée à la compilation pour éviter deux implémentations
divergentes »*. **Ces 12 LED ne sont donc pas adressables indépendamment** :
leurs couleurs sont calculées à partir de celles du dos. À dire clairement — la
tentation serait d'annoncer « 12 LED de plus à piloter ».

`head_colors[36]` = **12 LED de tête**, une troisième confirmation de notre
cartographie.

### Deux différences volontaires avec le chemin `.avi`

1. **Déduplication des LED** : deux événements LED consécutifs identiques sont
   fusionnés (principe RLE). Résultat visuel inchangé, requêtes économisées.
2. **Images sales écartées à la compilation** : toute image dont un pied a des
   coordonnées XY nulles est supprimée et comptée dans les statistiques. Le
   rythme est aligné sur les horodatages absolus, la perte d'images ne le décale
   donc pas.

### Ce que ça change pour « La Forge »

- Le `.sact` est **la forme réellement distribuée**. Un kit qui fabriquerait des
  actions doit produire un `.avi` **puis** appeler `action_compiler`.
- `action_compiler --verify` sert d'**oracle** : il refuse ce qui ne va pas et
  dit pourquoi.
- ⚠️ **`--verify` n'est pas en lecture seule** : sur un `.sact` périmé il
  **recompile** le fichier. Constaté en séance sur `ChristmasDance.avi.sact`,
  dont le `.sact` livré ne correspondait plus à son `.avi` (le lecteur le
  rejetait déjà et repassait par FFmpeg). Utiliser `--verify` en connaissance
  de cause.

### Quinze en-têtes source, sur le robot

Le même dossier contient toute la documentation du lecteur d'actions :
`playback_manager.hpp` (17 ko), `avi_decoder.hpp`, `frame_processor.hpp`,
`motion_interpolator.hpp`, `posture_manager.hpp`, `boot_wake_controller.hpp`,
`fall_recovery_watcher.hpp`, `peripheral_controller.hpp`, `ros_interface.hpp`,
`json_file_player.hpp`, `action_lottie_config.hpp`, `sact_loader.hpp`…

**À lire avant toute rétro-ingénierie supplémentaire sur la lecture d'actions.**

---

*Vérifié le 01/09/2026 sur firmware 2.5.5, en lecture seule.
Aucun secret, aucun identifiant, aucun contenu du canal bêta dans ce document.*
