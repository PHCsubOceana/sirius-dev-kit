# Vérification machine — REST `/api/v1` sur firmware 2.5.5

**1er septembre 2026, 00 h 12–00 h 13. Robot `<IP_DU_ROBOT>`, posé, au repos.**
Sondes en **lecture seule** (`sonde_api_v1.ps1`, `sonde_openapi_map.ps1`, à la
racine du dossier Sirius). Rapports bruts : `sonde_api_v1_20260901_0012.md`,
`openapi_map_20260901_0013.json`.

---

## En une phrase

**L'API REST `/api/v1` du constructeur est bien vivante sur 2.5.5, elle expose
125 routes toutes en état `ready`, et elle en contient beaucoup plus que ce que
le constructeur a publié dans sa propre documentation.**

---

## 1. Ce qui est désormais VÉRIFIÉ

| Point | Résultat |
|---|---|
| `GET /api/v1/system/ping` | **200** — l'API répond |
| `GET /api/v1/openapi-map` | **200** — 125 entrées, **toutes `state:"ready"`** |
| `GET /api/v1/sensor/tof` | **200** — grille 4×4, portée 11–2047 mm |
| `GET /api/v1/sensor/imu` | **200** — quaternion + accél. + vit. angulaire, `data_age_ms:0` |
| `GET /api/v1/battery/status` | **200** |
| `GET /api/v1/motor/temperature` | **200** (sondes muettes, `data_age_ms` ~10 s) |
| `GET /api/v1/vision/gestures` | **200** — `{count, gestures[]}` |
| `GET /api/v1/vision/objects` | **200** — `{count, objects[]}` |
| `GET /api/v1/transform/status` | **200** |
| `GET /api/v1/action/list` | **200** |
| `GET /api/v1/emotion/history`, `/user/{theme,mbti,robot-mode}`, `/network/saved`, `/ota/status`, `/lifecycle/states` | **200** |
| **`/performance/ui`, `/performance/status`, `/performance/sequence/list`** | **404, tous les trois** |

### Le ToF est accessible par le réseau — conséquence directe

```json
{"code":"ok","data":{
  "layout":"4x4_grid","range":"11-2047mm","unit":"millimeters","data_age_ms":5,
  "distances_2d":[[{"channel":13,"distance_mm":0,"valid":false}, …]]},
 "success":true}
```

Numérotation relevée : ligne du haut = canaux **13-16**, puis **9-12**, **5-8**,
et **1-4** en bas. Au moment du relevé les 16 canaux sont à `valid:false` /
0 mm — robot posé, rien dans le champ — mais **le canal existe et il est ouvert**.

➡️ **Notre affirmation « le capteur de distance n'existe que sur le ROS embarqué,
jamais sur le canal réseau » est périmée.** Elle était vraie au relevé de juillet,
elle ne l'est plus. L'onglet Déambulation peut se passer du dépôt SSH de
`deambulation.py`. Correction publique à porter (kit, wiki, site).

### Le résultat négatif sur l'API « Performance » est confirmé une 3ᵉ fois

Le prompt système interne la décrit, elle répondait 404 le 30/08, le
constructeur ne la publie pas, et elle répond **encore 404** sur 2.5.5.
Elle n'existe pas sur cette machine. Dossier clos.

## 2. Deux erreurs de méthode à ne pas reproduire

- `GET /gait/mode` → 404. **Ce n'est pas une route absente** : la carte la donne
  en **POST uniquement**. Notre sonde utilisait le mauvais verbe.
- `GET /motor/mode` et `GET /vision/faces` → **503**, alors que la carte les
  annonce `ready`. Le champ `availability` semble donc **déclaratif, pas mesuré
  en direct** — un service peut être « ready » sur la carte et répondre 503.
  À reproduire robot debout avant de conclure.
- `GET /material/local-list` → expiration à 6 s. À retenter avec un délai plus long.

## 3. ★ Ce que la carte révèle et que la doc publique ne dit PAS

Le sommaire public annonce une quinzaine de familles. La carte en expose **24
services**. Sept d'entre eux sont totalement inédits chez nous — et six sont
réservés à l'audience `web` (voir §4).

### `TreeService` — les arbres de comportement sont éditables par l'utilisateur

```
GET  /tree/list      Lister les arbres de comportement de l'utilisateur
POST /tree/get       Récupérer un arbre (xml + manifest + canvas)
POST /tree/save      Enregistrer un arbre utilisateur (xml + manifest + canvas)
POST /tree/delete    Supprimer
POST /tree/reload    Recharger les arbres dans behavior_engine
```

**C'est la découverte la plus lourde de la session.** Le robot n'expose pas
seulement l'état de son arbre de comportement (ce qu'on savait) : il accepte
qu'on **en écrive**, avec un XML, un manifeste et un canevas d'édition, et qu'on
les recharge à chaud. La personnalité du robot est programmable.

### `SkillService` — déploiement de compétences dans un espace « picoclaw »

```
GET  /skill/list      Lister les compétences déployées
POST /skill/deploy    Déployer une compétence dans l'espace picoclaw
POST /skill/execute   Exécuter une compétence déployée
POST /skill/config    Régler la configuration du modèle picoclaw
```

« picoclaw » n'apparaît nulle part ailleurs — ni dans la doc publique, ni dans
la spec du bundle, ni dans nos relevés ROS. À élucider : runtime d'agent
embarqué ? À sonder en lecture (`/skill/list`) avant tout.

### `AiCredentialsService` — cartes de personnage et clés tierces

```
GET/POST /ai/character                 Carte de personnage active (écriture + rechargement à chaud)
POST     /ai/character/clear-history   Purger l'historique de dialogue « M3 » du personnage actif
POST     /ai/credentials               Écrire les identifiants tiers de ai_interaction_node
GET      /ai/credentials/status        Lire l'état (clair non secret + secrets masqués)
```

Cohérent avec la page `api-usage` (DeepSeek / BytePlus / VolcEngine). La
nouveauté, c'est la **carte de personnage** : le caractère du robot est un
document qu'on écrit.

### `/feedback/config` — la table stimulus → réaction, avec surcouche utilisateur

```
GET  /feedback/config   Table de réactions système (officielle + surcouche utilisateur)
POST /feedback/config   Remplacer la surcouche utilisateur, notifier le moteur
```

Le robot expose la table qui relie ce qu'il perçoit à ce qu'il fait, **et prévoit
explicitement qu'on la surcharge**. Sans toucher au firmware.

### `ActionFileService` — le CRUD complet des fichiers d'action

```
GET  /action-file/download   Télécharger un fichier d'action (base64)
POST /action-file/upload     Téléverser
POST /action-file/rename     Renommer
POST /action-file/delete     Supprimer
```

➡️ **`download` en base64, c'est l'étape 1 de « La Forge » servie sur un
plateau** : on récupère un `.avi` officiel et on dissèque le conteneur.

### `MaterialService` — l'API Performance existe, sous un autre nom

```
POST /material/combo-play      Lecture combinée (canaux Led / Motion / UI / Wav)
POST /material/upload          Téléverser un matériau (lecture optionnelle)
POST /material/save            Enregistrer dans le sous-dossier actions
POST /material/cloud-download  Télécharger un matériau depuis le cloud
POST /material/delete          Supprimer (uniquement sous /userdata)
GET  /material/local-list      Lister les matériaux locaux
```

**`combo-play` expose un canal `UI`.** `/performance/ui` est mort, mais le canal
UI — celui des yeux — est vivant ici. **C'est la piste des yeux, et elle ne passe
plus par la compilation d'un `.avi`.** À tester en priorité.

`cloud-download` est le crochet vers le « community sharing » du portail
`user.hengbot.com`.

### Le reste, inédit chez nous

- `POST /transform/complete` — **poser tout le corps en un seul appel** (le socle
  de l'idée « Le Miroir »).
- `GET /logs` et `GET /logs/{node_name}` — journaux de nœuds téléchargeables.
- `GET /gait-trajectory/query` — données de trajectoire de démarche.
- `POST /hardware/audio/record/control` + `/status` — **le robot enregistre du
  son sur commande**. Sujet vie privée à traiter franchement.
- `POST /hardware/fan/speed`, et un `FactoryTestService` complet (7 routes,
  ventilateur, enregistrements) — mode usine, à ne pas exposer sans avertissement.
- `GET/POST /user/ritual-status` / `ritual-complete` — un concept de « rituel »
  dont nous ignorons tout.
- `POST /user/node-parameters` — réglage de paramètres ROS **par lot**.
- `POST /user/language` — `zh-CN / zh-TW / en-US / ja-JP / ko-KR`.
- `POST /user/theme` — thèmes **1 à 5**.
- `POST /motor/torque` — 0 à 2047.
- `POST /motor/mode` — **0 = normal, 1 = gait, 2 = custom** (valeurs enfin nommées).

## 4. ★ La carte dit aussi à qui chaque route s'adresse

Chaque entrée porte :

```json
{"method":"GET","path":"/api/v1/system/ping","service":"CoreAPINode",
 "summary":"Alive check","audience":["web","script","ai"],"expose_to_ai":true,
 "availability":{"state":"ready","service_unavailable":false,"reason":""},
 "request_schema":{},"response_schema":{},"response_code":"ok"}
```

- **104 routes** en `audience:["web","script","ai"]`, **21 en `["web"]` seulement**.
- Les 21 réservées au web sont exactement : les 5 `ai/*`, les 7 `factory-test/*`,
  les 4 `skill/*` et les 5 `tree/*`. Autrement dit : **le constructeur interdit à
  l'IA embarquée du robot de se reprogrammer elle-même** — pas de réécriture de
  ses arbres de comportement, pas de déploiement de compétences, pas de
  modification de sa propre carte de personnage ni de ses clés. C'est une
  frontière de conception délibérée, et elle mérite d'être racontée.
- `request_schema` et `response_schema` sont **vides sur les 125 entrées** : la
  carte donne les chemins et les intentions, pas les formes de charge utile. Le
  reverse-engineering des payloads reste à faire — notre travail garde sa valeur.

➡️ Un kit qui lit `openapi-map` au moment de la connexion peut **s'adapter tout
seul au firmware** : afficher ce qui existe, griser ce qui manque, expliquer
pourquoi. Personne ne le fait, et c'est peu de code.

## 5. À faire ensuite, sur la machine

1. `GET /material/local-list` avec un délai long, puis **`GET /action-file/download`**
   sur une action officielle → dissection du conteneur `.avi` (étape 1 de La Forge).
2. **`POST /material/combo-play`**, canal UI seul, sur une valeur d'œil inoffensive
   → la question des yeux, tranchée pour de bon.
3. `GET /skill/list` et `GET /tree/list` en lecture → comprendre picoclaw et le
   format d'arbre avant de toucher à quoi que ce soit.
4. `GET /feedback/config` → lire la table de réactions officielle.
5. `GET /ai/credentials/status` (secrets masqués) et `GET /ai/character`.
6. Robot **debout** : refaire `/motor/mode`, `/vision/faces`, et surtout
   **`/sensor/tof` avec un obstacle devant** pour valider `valid:true` et les
   distances — c'est ce qui conditionne la Déambulation sans SSH.
7. Flux MJPEG `:8080/video_stream` (non concluant cette fois, voir le rapport).

---

*Rappel de la règle du projet : rien de public sans vérification machine. Tout ce
qui est marqué **200** ci-dessus est vérifié le 01/09/2026 sur 2.5.5. Tout le
reste — notamment les formes de charge utile des POST — reste **à tester**.*
