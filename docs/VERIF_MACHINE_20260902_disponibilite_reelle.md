# La carte des capacités dit « prêt » partout. Voici ce qui répond vraiment.

**Vérification machine du 2 septembre 2026, firmware 2.5.5.** Enquête menée
entièrement en **lecture seule** — que des `GET` et des lectures ROS, aucun
service appelé, aucun moteur, aucun son. Scripts et rapports bruts à la racine
du dossier `Sirius` (`sonde_51_get.ps1`, `sonde_503.ps1`, `sonde_503_ros.sh`,
`sonde_visage_pipeline.sh`, `essai_presence.ps1`, lancés par `lance_sonde.ps1`).

---

## En une phrase

**Le champ `availability` de l'`openapi-map` n'est jamais renseigné : les 125
entrées portent toutes `state: ready`. Éprouvées une à une, 41 des 51 routes
`GET` répondent, et l'une d'elles annonce une panne de service alors qu'elle
fonctionne parfaitement — elle rend `503` quand elle ne voit personne.**

---

## 1. Le champ `availability` est décoratif

Les 125 entrées de l'`openapi-map` portent, sans exception :

```json
"availability": { "state": "ready", "service_unavailable": false, "reason": "" }
```

Ce n'est pas un diagnostic, c'est un gabarit. Le champ existe, la structure est
prévue pour porter un motif — et rien ne l'alimente. `/sensor/tof` est déclarée
prête depuis que le firmware l'a éteinte.

**Conséquence pour un client : la carte est un inventaire fiable, pas un état.**
Elle dit correctement ce que le pont REST implémente — nous avons comparé les
chaînes du binaire à la carte, il n'y a **aucune route cachée** — mais elle ne
dit rien de ce qui répondra.

## 2. La table réelle, 51 routes `GET`

| | |
|---|---|
| Répondent avec du contenu | **41** |
| Répondent 200 mais à vide | **3** |
| En erreur | **4** |
| Écartées volontairement | 3 |

Trois routes n'ont **pas** été appelées, et c'est un choix : `/ota/check`
contacterait le serveur du constructeur, `/network/scan` déclencherait un
balayage Wi-Fi, `/action-file/download` téléchargerait un fichier.

Les sept anomalies :

| Route | Observé | Nature |
|---|---|---|
| `/vision/faces` | 503 sans personne, **200 `count:1` avec un visage** | **défaut du pont REST** |
| `/motor/mode` | 503 constant | nœud fournisseur inactif |
| `/gait-trajectory/query` | 503 constant | abonnement à la demande, robot à l'arrêt |
| `/user/node-parameter` | 400 constant | paramètre requis, non documenté |
| `/sensor/tof` | 200, seize `valid:false` | télémètre coupé par le firmware |
| `/motor/status` | 200, températures à zéro | donnée publiée mais vide |
| `/hardware/audio/record/status` | 200, `is_recording` contredit son propre message | **incohérence** |

## 3. ★ `/vision/faces` : « je ne vois personne » se dit `503`

C'est la trouvaille de la journée, et elle change la méthode.

**L'expérience.** Trois phases, une seconde par relevé, le propriétaire du robot
comme instrument de mesure.

| Phase | `/vision/faces` | `/vision/gestures` |
|---|---|---|
| A — personne dans le champ | **HTTP 503** × 5 | 200 `count: 0` |
| B — une personne de face, à 1 m | **200 `count: 1`** × 8 | 200 `count: 0` |
| C — idem, main ouverte montrée | **200 `count: 1`** × 6 | 200 `count: 0` |

Le basculement est immédiat et sans exception. **La route fonctionne. Elle
annonce simplement une indisponibilité de service là où elle devrait annoncer un
résultat vide** — ce que sa route sœur `/vision/gestures`, elle, fait
correctement dans exactement la même situation.

**Le mécanisme, lu dans le journal du pont REST** (`GET /api/v1/logs/core_api_node`,
messages du constructeur traduits) :

```
[VisionService]: face 检测订阅已建        « abonnement à la détection de visage créé »
[VisionService]: 检测订阅已释放          « abonnement à la détection libéré »
[GaitTrajectoryService]: initialized (订阅按需创建)   « abonnements créés à la demande »
```

Le service crée son abonnement **au premier appel**, attend une trame, et le
relâche après un temps mort. Sans visage dans le champ, le topic ne publie rien,
l'attente expire — et l'expiration est rendue au client en `503`.

**Ce que ça implique, et c'est plus large que cette route.** Nous avions conclu
qu'un client ne peut pas croire la carte et doit tester à l'exécution. C'est
vrai, mais insuffisant : **tester ne suffit pas si l'on teste dans les mauvaises
conditions.** Un outil qui grise « détection de visage » parce qu'il a reçu un
`503` au démarrage grise une fonction qui marche.

## 4. La chaîne de perception, telle qu'elle est réellement

Mesurée pendant l'expérience, avec un visage dans le champ :

- `/face_detection/roi` publie à **31,5 images par seconde** (min 14 ms,
  max 42 ms, écart-type 5,3 ms sur 33 trames).
- `/perception/state` passe de `face_count: 0` / `sees_face: false` — figés
  depuis le démarrage — à **`face_count: 1` / `sees_face: true`**, horodatés.
- `hand_count` reste à `0` et `sees_hand` à `false` malgré une main ouverte
  présentée à la caméra. `/gesture_detection/roi` n'a d'ailleurs **aucun
  publieur**. *(À confirmer : la reconnaissance de gestes semble inactive sur ce
  firmware ; nous ne concluons pas sur une seule pose de main.)*

**L'architecture, documentée par le constructeur lui-même** dans un commentaire
de `node_process_config.yaml`, que nous traduisons :

> *« `/hobot_mono2d_body_detection` est désormais publié à l'intérieur du
> processus `camera_publisher` (BodyPerceptionNode) ; on ne lance plus `mono2d`
> séparément. Ce pont récupère ses cadres de visage et les convertit vers
> l'ancien contrat `/face_detection/roi`, en remplacement du
> `yolov5_face_detector` d'origine. »*

D'où l'absence de tout processus « mono2d » dans la liste des tâches : il n'a
pas disparu, il a été absorbé. `face_detection_bridge` est un adaptateur de
compatibilité, et `face_tracker` consomme le ROI qu'il produit.

**Aucun service ROS de vision n'existe** : sur les 270 services du robot, le
filtre *vision / face / detect / gesture / object* ne remonte rien. Les routes
de vision lisent des topics, pas des services.

## 5. `/motor/mode` : le fournisseur est à l'arrêt

Le seul service touchant au mode moteur est **`/scs_config/set_motor_mode`**,
porté par **`scs_config_node`** — l'un des **deux seuls nœuds inactifs** du
robot sur 29 (l'autre étant `picoclaw_bridge_node`, dont nous savons déjà que
l'arrêt est délibéré). Le topic `/scs_config/motor_mode_status` existe et ne
publie rien. Le pont REST appelle un service dont le nœud n'est pas activé et
tombe dans sa propre fonction `BaseService::callUnavailable`, relevée dans le
binaire.

*Statut : **déduit**, fortement étayé. Il manque la ligne de journal nommant le
service pour le passer en vérifié.*

## 6. `/gait-trajectory/query` : probablement le même motif que la vision

Le journal dit `GaitTrajectoryService initialized (abonnements créés à la
demande)`. Le robot est à l'arrêt, aucune trajectoire n'est publiée, l'attente
expire. **À confirmer** : la route devrait répondre pendant une marche. Nous ne
l'avons pas testée — cela demande de faire marcher le robot.

## 7. La température des moteurs : vivante, et vide

`/motor/status` est résumée par le constructeur comme *« Get motor status
(temperature + mode) »* et ne renvoie que la température : la moitié « mode » a
disparu **sans le moindre signal d'erreur**, pendant que `/motor/mode` répond
503. Une réponse `200` amputée de la moitié de ce qu'elle promet est plus
trompeuse qu'une erreur franche.

La donnée elle-même n'est pas morte : son `data_age_ms` retombe périodiquement
(28 s → 1,7 s → 5,5 → 9,1 → 13,1 → 16,5), donc la source publie, par à-coups
d'une vingtaine de secondes. Elle publie **quatre zéros**. Il n'existe par
ailleurs **aucun topic de température moteur** : la seule température publiée
par le robot est `/fan_breathing/cpu_temp`, relevée à **62,45 °C**.

*Hypothèse, **à confirmer** : la mesure n'existe que moteurs sous couple. Nous ne
la publierons pas avant de l'avoir vérifiée.*

## 8. Deux défauts francs, à signaler aux développeurs

**Un doublon.** `/hardware/audio/record/status` et
`/factory-test/record/status` renvoient **exactement la même réponse** : même
gestionnaire derrière deux portes.

**Un booléen faux.** Cette réponse annonce `is_recording: true` alors que son
propre message dit « état d'enregistrement : **arrêté**, 0 trame, 0 octet ». Un
client qui lit le drapeau croit que le robot enregistre. Même famille que le
piège de `POST /behavior/pause` sans champ `paused`.

**Et aucune erreur ne s'explique.** Les trois `503` et le `400` ont un corps
**entièrement vide** : pas de message, pas de code interne, pas le nom du
paramètre manquant. Sept variantes de `/user/node-parameter` (`?name=`, `?node=`,
`?node_name=`, `?key=`, `?parameter=`, et deux combinaisons) rendent toutes `400`
sans jamais dire ce qui est attendu.

## 9. Ce que ça vaut pour Studio 360

1. **La règle « tester à l'exécution » devient « tester, et savoir dans quelles
   conditions ».** Un `503` sur une route de perception ne veut pas dire
   « indisponible » : il peut vouloir dire « rien à voir en ce moment ». Le kit
   doit distinguer les deux, et ne jamais griser une fonction sur ce seul motif.
2. **Une table de disponibilité réelle a sa place dans le kit.** C'est
   exactement ce que la carte du constructeur ne donne pas, et ce dont un
   développeur a besoin avant d'écrire sa première ligne.
3. **Le suivi de visage est exploitable** : 31,5 Hz, et `/perception/state`
   expose les faits perçus avec leur péremption. De quoi construire des
   réactions, sans toucher aux moteurs.
4. **Les deux défauts du §8 méritent d'être signalés** dans le wiki et le
   dépôt : ils feront perdre du temps à tous ceux qui viendront après.

## 10. Ce que nous avons cru à tort, en cours d'enquête

Consigné pour que la méthode reste vérifiable.

- **« Rien ne publie `/hobot_mono2d_body_detection` »** — faux. Le topic a un
  publieur et deux abonnés. La conclusion venait d'une absence dans une liste de
  processus, pas d'une mesure ; `ros2 topic info` l'a démentie.
- **« Le pont REST implémente des routes que la carte ne déclare pas »** — faux.
  Les chaînes `/api/v1/gait/*`, `/motor/torque` et `/vision/detection` relevées
  dans le binaire figurent toutes dans la carte.
- **« `/vision/faces` est en panne »** — faux, et c'est l'inverse : elle marche,
  c'est son code de retour qui ment.

---

*Vérifié le 02/09/2026 sur firmware 2.5.5. Aucun secret, aucun identifiant,
aucune adresse, aucun contenu du canal bêta dans ce document.*
