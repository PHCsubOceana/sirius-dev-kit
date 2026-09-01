# Piloter le visage du Sirius — le dossier des yeux, rouvert et refermé

**1er septembre 2026, firmware 2.5.5.** Vérifié sur la machine, essai réussi.

---

## En une phrase

**On peut afficher n'importe quelle animation sur le visage du robot** — pas
par le rig de calques (abandonné par le firmware), mais par les services ROS
`play_gif` et `play_lottie` de l'écran, avec un fichier arbitraire.

---

## 1. Ce que le firmware 2.5.5 a changé

Notes de version 2.4.8 : « **4. Fully migrated to GIF emoji expressions.** »

Conséquence, mesurée : **le rig de calques n'est plus consommé.** La piste UI
des `.avi` (`eye_iris` / `eye_pupil` / `eye_upper` / `eye_lower`, cf.
`FORMAT_ACTION_AVI_20260901.md`) existe toujours dans les 180 actions
officielles, `POST /material/combo-play` l'accepte et répond
`{"success":true,"message":"Combo play started"}` — **et il ne se passe rien.**

Preuve : après un `combo-play` sur une piste UI déposée par nos soins,
`lvgl_gui_node` ne journalise **aucune ligne**, et `MaterialService` non plus.
Le stop, lui, agit visiblement. **Le canal UI de `combo-play` est du code mort :
il acquitte et il jette.**

*(Le rig n'a pas totalement disparu : les services d'écran exposent un
paramètre `hide_eye_layer`, donc un « calque des yeux » subsiste sous les
animations. Il n'est simplement plus adressable de l'extérieur.)*

## 2. ★ La voie vivante — services ROS de l'écran

Signatures relevées sur la machine (`ros2 interface show`), commentaires du
constructeur traduits. **Non documentées publiquement.**

### `/lvgl_gui_node/play_gif` — `lvgl_ros2_gui/srv/PlayGif`

```
string file_name        # nom relatif au dossier gif (ex. "dance.gif")
string absolute_path    # chemin absolu ; prioritaire sur file_name.
                        # « pour jouer un fichier temporaire comme /tmp/*.gif »
int32  x                # -1 = centré
int32  y                # -1 = centré
int32  width            # 0 = taille d'origine du GIF
int32  height           # 0 = taille d'origine
uint32 loop_count       # 0 = boucle infinie
bool   hide_eye_layer   # masque le calque des yeux (baisse la charge CPU)
---
bool   success
string message
string gif_id           # identifiant, pour l'arrêt ciblé
```

### `/lvgl_gui_node/play_lottie` — `lvgl_ros2_gui/srv/PlayLottie`

```
string file_path        # chemin absolu du JSON Lottie
int32  x, y             # -1 = centré
int32  width, height    # 0 = plein écran
bool   loop             # false = joué une fois puis auto-nettoyage
uint32 bg_color         # 0xRRGGBB
uint8  bg_opacity       # 0-255
bool   hide_eye_layer
---
bool   success
string message
```

### Arrêt

```
/lvgl_gui_node/stop_gif    — lvgl_ros2_gui/srv/StopGif    { gif_id }  ("" = tout)
/lvgl_gui_node/stop_lottie — lvgl_ros2_gui/srv/StopLottie { }
```

**`absolute_path` est explicitement prévu par le constructeur pour un fichier
arbitraire.** Ce n'est pas un détournement.

## 3. L'écran, en chiffres

- **240 × 284 pixels.**
- Animation d'attente : `/root/material/gif/idle.sdlt`, rejouée en boucle par
  `playIdle` dès qu'aucune animation ne tient le premier plan.
- **`.sdlt`** : format maison de **flux d'images différentielles**, encore un
  inédit. Son lecteur journalise ses propres statistiques :
  `playback end: frames=78640 wall=3932.0s fps=20.0 max_gap=72.9ms jank=0`.
  `boot_splash.sdlt` pèse 14 Mo, `idle.sdlt` 136 ko.
- Bibliothèque de Lottie fournie : `AiTalk`, `BeachBall`, `BeeCircle`,
  `Bluetooth`, `ClickEffect`, `ConfettiFullScreen`, `Dinosaur`, `DogBone`,
  `Eat`, `ExclamationMark`, `EyesOnYou`, … dans `/root/material/lottie/`.
- L'affichage passe par une pile de premier plan :
  `enterForegroundOverlay(lottie) count=1` → le flux d'attente est coupé, puis
  restauré à la fin (`leaveForegroundOverlay`).

## 4. L'essai, réussi

Fichier `s360_yeux.gif` — 240 × 284, 48 images à 50 ms, boucle infinie —
fabriqué sur le PC, copié dans **`/tmp` du robot** (jamais dans les dossiers
officiels), puis :

```
ros2 service call /lvgl_gui_node/play_gif lvgl_ros2_gui/srv/PlayGif \
  "{file_name: '', absolute_path: '/tmp/s360_yeux.gif',
    x: -1, y: -1, width: 0, height: 0, loop_count: 0, hide_eye_layer: true}"
```

**Résultat : l'animation s'affiche sur le visage du robot, en boucle.**
Arrêt par `stop_gif` avec `gif_id: ''`. Aucun moteur sollicité, aucun son.

Scripts : `essai_gif.ps1` (`-boucle`, `-stop`, `-menage`), `essai_lottie.sh`.

## 5. Ce que ça vaut pour Studio 360

1. **Le résultat négatif de juillet est précisé, pas contredit.** « Les yeux ne
   sont pas pilotables » restait vrai pour **le canal UDP** — et le reste. Ce
   qui a changé, c'est qu'on a trouvé la bonne porte : les services ROS de
   l'écran. À réécrire dans le kit et le wiki avec cette nuance.
2. **Un onglet « Visage » devient possible** : bibliothèque d'animations,
   téléversement d'un GIF ou d'un Lottie, position, taille, boucle, fond, et
   l'arrêt. Rien de tout ça n'existe dans l'application officielle.
3. **Le passage par SSH est le seul point dur** : ces services sont sur ROS, pas
   sur le REST. Même schéma que le suivi de la main en v2.8.7 — un nœud
   persistant tenu par SSH suffit.
4. **Le `.sdlt` reste à décoder** — troisième format maison de la soirée.

## 6. Précautions

- Écrire dans **`/tmp`** du robot, jamais dans `/root/material/`, et nettoyer.
- `loop_count: 0` tourne **indéfiniment** : toujours fournir l'arrêt à côté.
- `hide_eye_layer: true` allège la charge CPU pendant la lecture.
- Une animation de premier plan **masque l'affichage d'attente** ; le robot
  reste par ailleurs pleinement fonctionnel.

---

*Vérifié le 01/09/2026 sur firmware 2.5.5. Aucun secret, aucun identifiant,
aucun contenu du canal bêta dans ce document.*
