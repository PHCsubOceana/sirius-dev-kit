# TransformService — la porte était grande ouverte, et dans nos propres relevés

*2 septembre 2026. Aucun nouveau passage sur la machine : tout ce qui suit sort
de fichiers que nous avions déjà, et de la documentation publique du
constructeur.*

> **Le fait.** Le robot expose **quatorze routes REST `/api/v1/transform/*`**,
> toutes déclarées `ready`, pour **lire et écrire la posture** : le corps, la
> tête, et **les quatre pieds**. Elles figurent dans notre relevé de
> l'`openapi-map` du 1er septembre. Sept d'entre elles ont été **interrogées avec
> succès le 2 septembre à 11h07**, et leurs réponses sont dans nos rapports.
>
> Nous avons passé la soirée du 2 à mesurer la posture **à l'œil**, en écrivant
> qu'« aucune route REST n'impose une posture en temps réel » et que « seul
> l'œil tranche, car la réponse du firmware ne porte aucune information ».
>
> La première affirmation est fausse, et la réfutation dormait sur le disque.
> **La seconde, elle, tient** : `transform/status` rend un **registre de
> consignes**, pas une mesure. Éprouvé le 03/09 à 00h40 — le robot incliné puis
> soulevé du sol, **le mouvement mesuré par la centrale inertielle**, et la
> lecture de posture immobile au millième (§4.4).
>
> ★ **Mais la mesure existe, ailleurs** : `GET /api/v1/sensor/imu` rend une
> orientation vraie, vérifiée deux fois, vieille d'une milliseconde. Ce n'est
> pas le service de posture qui voit le corps, c'est celui des capteurs
> (§4.1 bis).
>
> *Ce document a été corrigé trois fois le jour même, par deux relevés qu'il
> réclamait lui-même. Les versions fautives sont conservées au §5 bis : ce sont
> elles qui portent la leçon.*

---

## 1. Ce que le robot expose

Extrait de `sondes/rapports/20260901/openapi_map_20260901_0013.json`, service
`TransformService`, quatorze entrées, **toutes `"state": "ready"`** et
`"expose_to_ai": true` :

| Route | Méthodes |
|---|---|
| `/api/v1/transform/status` | GET |
| `/api/v1/transform/body` | GET, POST |
| `/api/v1/transform/head` | GET, POST |
| `/api/v1/transform/foot-point/front-left` | GET, POST |
| `/api/v1/transform/foot-point/front-right` | GET, POST |
| `/api/v1/transform/foot-point/back-left` | GET, POST |
| `/api/v1/transform/foot-point/back-right` | GET, POST |
| `/api/v1/transform/complete` | POST |

Et, côté WebSocket, les mêmes en `TRANSFORM_GET_*` / `TRANSFORM_SET_*`.

## 2. Ce qu'elles répondent — un premier relevé, le 02/09 à 11h07

`sondes/rapports/20260902/sonde_51_get_20260902_1107.md`, sept routes
interrogées, **sept réponses en 200**, de 56 à 160 octets :

```json
GET /api/v1/transform/status
{"body":{"tran_x":0.0,"tran_y":10.0,"tran_z":40.57,
         "roll":0.0,"pitch":-0.035,"yaw":-1.571},
 "head":{"pitch":0.0698,"yaw":0.0},
 "foot_points":{
   "front_left":  {"x":  69.699, "y": -188.998, "z": 0.001},
   "front_right": {"x": -69.699, "y": -188.998, "z": 0.001},
   "back_left":   {"x":  72.699, "y":  -61.845, "z": 0.001},
   "back_right":  {"x": -72.699, "y":  -62.336, "z": 0.001}}}
```

**Ce n'est pas un écho de requête** : la route est un GET, elle ne reçoit rien,
et elle rend dix nombres structurés. C'est donc un **état** — reste à savoir
lequel, et c'est tout l'objet du §4.4.

⚠️ Ce relevé-ci a été pris au milieu du balayage des 51 routes, **sans que la
posture du robot soit commandée ni notée**. Il ne doit servir à établir aucune
convention : voir §5 bis, où il a produit une erreur.

---

## 3. Ce que le constructeur en dit publiquement

Le centre de documentation `user.hengbot.com` sert désormais la **Sirius Core
API en version 4.0.0, datée du 17 avril 2026**, accessible sans compte. Sa
section 20 documente `TransformService` route par route — et sa section 20.6
règle une question que nous avions laissée ouverte :

> `attitude_control` — *« The Legacy interface, mapped to
> TransformService.setAttitudeControlAsync »*
>
> `pose_control` — *« The Legacy interface, mapped to
> TransformService.setPoseControlAsync »*

Autrement dit : la commande WebSocket que nous avons éprouvée le soir du 02/09
est une **façade héritée** devant ce service. Nous avons conduit le service par
sa vieille porte sans savoir que la neuve existait, et qu'elle était documentée.

`pose_control` est une **seconde commande jamais essayée**, dont le
constructeur ne documente ni les champs ni la différence avec la première.

---

## 4. Ce que ça change

### 4.1 Ce n'est pas une télémétrie — c'est un registre de consignes

> **Ce paragraphe promettait une télémétrie. Elle n'existe pas.** L'épreuve du
> §4.4 a tranché : la lecture ignore complètement ce qui arrive au corps.

`GET /transform/status` rend un **état**, mais c'est l'état **commandé**, pas
l'état **mesuré**. Le robot a été incliné puis **soulevé du sol pattes en
l'air**, avec le mouvement **mesuré au même instant par la centrale inertielle**
— jusqu'à 25,5° d'inclinaison — et la lecture de posture n'a pas varié d'un
millième, les trois fois.

Ce que ce registre **peut** faire, et ce n'est pas rien :

- **confirmer qu'une commande est arrivée et a été retenue, avec ses valeurs.**
  C'est précisément ce que la réponse de `attitude_control` ne savait pas dire :
  elle renvoyait l'écho de la requête. Le registre, lui, montre ce que le
  service a effectivement enregistré. Si l'on écrit 0,25 et qu'on relit 0,25, la
  commande est passée ; si le corps ne bouge pas, le problème est en aval ;
- **suivre une action pendant qu'elle joue.** Dix lectures en 2,5 secondes
  pendant `returnPosition` ont montré le registre changer — un pied à
  `(-74,881 ; -63,415 ; 7,991)` puis le retour à la pose debout. C'est une
  fenêtre sur ce que le lecteur d'actions consomme, image par image.

Ce qu'il **ne peut pas** faire, et qu'il ne faut jamais lui demander :

- dire où le corps **est** ;
- dire si une consigne a été **atteinte** ;
- dire que le robot a été soulevé, poussé, ou qu'il est tombé.

⚠️ **Conséquence de sécurité.** Une boucle de commande écrite **sur cette
lecture** serait aveugle : elle croirait le robot debout et immobile alors qu'on
le tient à bout de bras. Cela vaut d'abord pour `transform/foot-point` (§4.2) —
déplacer des pieds sans retour sur l'équilibre réel, c'est piloter sans
regarder.

### 4.1 bis ★ Mais le robot, lui, n'est pas aveugle — et l'IMU est là

> Cette correction vient d'une remarque de Phil, et non d'un fichier :
> **« si je le mets sur le flanc, il se relève seul »**. Un robot qui se
> redresse tout seul sait qu'il est tombé. La phrase « rien dans cette API ne
> signale qu'un robot a été soulevé ou qu'il est tombé » était donc fausse,
> écrite dix minutes plus tôt dans ce même document.

Et l'instrument est là, `ready`, dans le relevé du 02/09 à 11h07 :

```json
GET /api/v1/sensor/imu
{"data_age_ms": 1,
 "orientation": {"type":"quaternion",
                 "w":0.84237, "x":-0.01871, "y":0.05867, "z":0.53537},
 "linear_acceleration": {"unit":"m/s^2", "x":-0.771, "y":-0.929, "z":9.651},
 "angular_velocity":    {"unit":"rad/s", "x":0.00107, "y":-0.00107, "z":-0.00320}}
```

Trois contrôles, tous concordants :

- le quaternion a une **norme de 1,000000** — c'est une orientation réelle,
  normalisée, pas un champ de remplissage ;
- l'accélération a une norme de **9,726 m/s²**, soit la pesanteur : le capteur
  est étalonné et le robot était au repos ;
- l'inclinaison déduite de la **gravité** (7,1° de la verticale) et celle
  déduite du **quaternion** (roll 1,8° et pitch 6,8°, soit 7,0°) tombent
  ensemble. Deux dérivations indépendantes, même réponse.

Et `data_age_ms: 1` : la donnée a une milliseconde.

**C'est la télémétrie qu'on cherchait**, et elle n'était pas dans le service de
posture. Elle est dans le service de capteurs — encore une famille de routes
qu'on avait sous les yeux.

> ✅ **Éprouvée le 03/09 à 00h40, et confirmée** : lue côte à côte avec
> `transform/status` pendant qu'on inclinait et soulevait le robot,
> **l'IMU a suivi le corps trois fois sur trois** (écarts de 14,6°, 19,4° et
> 25,5°) **pendant que le registre restait à 0,0000**. Relevé complet :
> **`VERIF_MACHINE_20260903_imu.md`**.

⚠️ **Une limite à connaître avant de s'en servir** : l'orientation d'une
centrale sans magnétomètre est observable en **roulis et tangage** — la gravité
donne la verticale — mais **pas en lacet**, qui dérive. Les données rendues ne
montrent qu'un accéléromètre et un gyroscope. Donc l'IMU mesurera le tangage et
le roulis du corps ; pour le lacet, l'œil reste le juge.

Ça tombe bien : **le signe qu'il nous reste à vérifier est justement celui du
tangage.**

**Reformulation de ce qui précède, puisque ça change :** les trois questions
ouvertes — seuil, tenue, cohabitation — redeviennent mesurables en chiffres,
mais **par `/sensor/imu`, pas par `transform/status`**, et **en tangage et
roulis seulement**. Les séries en aveugle gardent leur place pour le lacet et
pour tout ce qui se juge à l'œil.

### 4.2 Les pieds sont adressables

Les actions du constructeur gardent les quatre pieds immobiles — c'est mesuré,
sur 552 images, et ça reste vrai. Mais **l'API, elle, permet de les déplacer**,
un par un ou d'un coup avec `transform/complete`.

C'est la porte la plus large qu'on ait trouvée, et **la plus dangereuse**. Un
robot à pieds plantés ne peut pas sortir de son polygone de sustentation ; un
robot dont on déplace les pieds, si. Aucune écriture sur ces routes ne doit être
tentée avant d'avoir établi le repère et les bornes.

### 4.3 Le repère EST celui des fichiers d'action — correction

> **Ce paragraphe disait le contraire, et c'était faux.** Un relevé en cinq
> postures, fait le 03/09 à 00h15 (`sondes/sonde_transform_20260903_0015.md`),
> a tranché dans l'autre sens. La version d'origine est reprise au §5 bis, avec
> l'erreur de raisonnement qui l'a produite : elle mérite d'être gardée.

Robot **debout**, `GET /transform/status` rend :

```
corps : tran_x -19,852   tran_y 0,000   tran_z 164,768
        roll 0,000       pitch 0,050    yaw 0,000
pieds : AvG ( 80,0 ;  70,0 ; 0,0)      AvD ( 80,0 ; -70,0 ; 0,0)
        ArG (-80,0 ;  70,0 ; 0,0)      ArD (-80,0 ; -70,0 ; 0,0)
```

C'est, **au millième près et sur les dix nombres**, la première image de
`stand_default_peer_brief.avi`. Le même relevé est sorti identique dans quatre
postures debout successives.

Donc : **`x` sépare l'avant de l'arrière, `y` la gauche de la droite** — la même
convention que les fichiers d'action, la même que celle que la Forge écrit. Il
n'y a rien à convertir.

### 4.4 Registre ou mesure : tranché, c'est un registre

Le relevé en cinq postures avait fait naître le doute : debout, les dix nombres
étaient **exactement** ceux du fichier d'action au millième ; vingt lectures
d'affilée donnaient **une seule valeur distincte** ; et un lacet de corps de
0,447 rad laissait les quatre pieds inchangés.

Une première épreuve (`sondes/sonde_registre_20260903_0024.md`, 00h24) a donné
**0,0000** aux trois poussées. Mais elle ne prouvait rien à elle seule, et Phil
l'a signalé : **il n'avait pas compris comment bouger le robot**. Un registre
immobile et un robot immobile donnent le même relevé. Cette épreuve est donc
**écartée** : elle ne distingue pas les deux hypothèses.

La preuve est ailleurs, et elle est meilleure. Le relevé de **00h40**
(`sondes/sonde_imu_20260903_0040.md`) lit `transform/status` **et**
`/sensor/imu` au même instant, pendant les mêmes gestes :

| épreuve | ce que l'IMU a mesuré | ce que le registre a lu |
|---|---|---|
| inclinaison vers l'avant | inclinaison **+19,4°** | **0,0000** |
| inclinaison sur le côté | inclinaison **+14,6°** | **0,0000** |
| robot **soulevé**, pattes en l'air | inclinaison **+25,5°** | **0,0000** |

Cette fois, **le mouvement du corps est établi indépendamment** — par un capteur
étalonné, contrôlé deux fois — et le registre l'ignore quand même. C'est cette
comparaison-là qui tranche, pas la première.

> **La leçon de méthode, et elle est bête** : une épreuve dont le résultat
> attendu est « rien ne bouge » ne vaut que si l'on peut prouver que **quelque
> chose a bougé**. Un contrôle positif n'est pas un luxe, c'est ce qui distingue
> une mesure d'une absence de mesure. Le second relevé en portait un ; le
> premier, non.

Le contre-test confirme dans l'autre sens : **pendant qu'une action joue**, la
lecture change — deux fois sur neuf intervalles, à un échantillonnage de 4 Hz.
Elle suit donc bien quelque chose : la consigne que le lecteur d'actions
déroule.

**Verdict : `transform/status` est le registre de la dernière pose commandée.**
Il suit le lecteur d'actions et les écritures de posture ; il ignore le monde
physique.

Une observation restait en suspens dans la version précédente — les valeurs
désordonnées au sol, `AvG (146,231 ; 75,471 ; 2,504)`, qui « ne ressemblaient
pas à un registre propre ». Elle s'explique sans difficulté : c'est la dernière
image de l'action « se coucher », et une image d'action n'a aucune raison
d'être ronde.

### 4.5 Le kit écrit bien dans ce service — et on le relit

En posture 5, une consigne partie **du kit**, donc par `attitude_control`, la
façade héritée, se retrouve dans la lecture :

| envoyé par le kit | lu par `transform/status` |
|---|---|
| lacet de corps, positif | `body.yaw = +0,447` |
| lacet de tête, positif | `head.yaw = +0,449` |

Les deux portes partagent donc le même état : **la façade héritée écrit dans
`TransformService`**, et `transform/status` le relit. C'est l'essentiel de la
question « la vieille porte et la neuve font-elles la même chose ».

Le signe se confirme aussi : un lacet positif est relu positif, et l'œil avait
vu le robot tourner vers **sa gauche**. Mesure et observation concordent.

⚠️ En revanche, la posture 5 devait porter sur le **tangage** et a porté sur le
lacet. **Le signe du tangage de corps n'est donc toujours pas vérifié en
chiffres** — seulement à l'œil, en aveugle, ce qui reste un bon niveau de preuve
mais pas celui-là.

### 4.6 La cadence

Vingt lectures : **63 ms au plus court, 110 ms en médiane, 499 ms au plus
long**, pour un ping de 268 ms. Soit environ **neuf lectures par seconde** dans
le meilleur cas. C'est assez pour une boucle de posture lente, pas pour du
100 Hz — et il faudra en tenir compte si le Miroir boucle sur cette lecture.

---

## 5. La leçon, et c'est la troisième fois

Le 1er septembre, nous avons filtré les 125 routes de l'`openapi-map` sur un
vocabulaire choisi par nous : *motion, pose, posture, keyframe, joint, servo,
gait, action, material*. Puis nous avons écrit :

> « **Aucune** route `pose`, `joint`, `servo`, `keyframe`, `ik`. »

C'est littéralement vrai. Et c'est complètement trompeur, parce que la famille
s'appelle **`transform`** — un mot qui n'était pas dans notre liste.

C'est la même erreur que les deux précédentes, sous une troisième forme :

| | l'erreur | ce qui l'a démasquée |
|---|---|---|
| juillet | « les yeux ne sont pas pilotables » — vrai du seul canal UDP | les services ROS `play_gif` |
| 02/09 matin | « aucune posture en temps réel » — vrai des seules routes REST | la table des 59 commandes WebSocket |
| **ici** | « aucune route `pose`/`joint`/`servo` » — vrai du **vocabulaire que nous avions choisi** | le sommaire du constructeur |
| **et aussitôt après** | « les axes sont échangés » — conclu d'**un seul relevé**, dans une posture qu'on n'avait pas notée | le relevé en cinq postures, quatre heures plus tard |

**Une conclusion négative ne vaut que pour ce qu'on a réellement regardé**, et
un filtre par mots-clés ne regarde que ce qu'on savait déjà nommer. La règle qui
en sort : *sur un inventaire, on lit les entrées, on ne les cherche pas.* Cent
vingt-cinq lignes se lisent.

Et une deuxième, aussi coûteuse : *le rapport d'hier est une source*. Les deux
fichiers qui contenaient la réponse étaient sur le disque depuis le 1er et le 2
septembre, l'un d'eux produit par une sonde écrite pour établir la
disponibilité réelle des routes. Nous les avons produits sans les relire.

### 5 bis. L'erreur que ce document a lui-même commise

La première version du §4.3 affirmait que les axes `x` et `y` étaient échangés
entre les fichiers d'action et `transform/*`. Elle s'appuyait sur **un seul
relevé**, celui de 11h07, où l'on lisait :

```
corps yaw -1,571 (= -pi/2)   tran_z 40,57
pieds AvG (69,70 ; -189,00)   ArG (72,70 ; -61,85)
```

Là, en effet, `x` séparait la gauche de la droite et `y` l'avant de l'arrière.
Mais ce relevé avait été pris au milieu du balayage des 51 routes, **sans que la
posture du robot soit commandée ni notée**. On ignore ce qu'il faisait. Et
l'explication qui semblait évidente — les pieds tournent avec le lacet du corps
— est démentie : à `yaw = 0,447`, les pieds n'ont pas bougé du tout.

Le paragraphe qui a produit cette erreur est resté dans ce document, deux
sections plus haut, et il dit exactement ce qu'il aurait fallu faire :

> « **Un seul relevé ne suffit pas à établir un repère.** Il en faut plusieurs,
> dans des postures connues. »

Nous l'avons écrit, puis conclu quand même. C'est une variante de l'erreur du
§5 : là, on avait cherché au lieu de lire ; ici, on a conclu au lieu d'attendre.
Le point commun est le même — **une seule observation ne devient un fait que
quand on sait ce qu'on observait**.

Le relevé de 11h07 reste inexpliqué. Il ne sera pas utilisé pour établir quoi
que ce soit.

---

## 6. Ce qu'il faut faire, dans l'ordre

1. ~~Établir le repère~~ — **fait**, et c'est celui des fichiers d'action.
2. ~~Registre ou mesure ?~~ — **fait**, c'est un **registre**. L'œil reste le
   seul juge de ce que le corps fait.
3. **Le signe du tangage de corps.** Le registre confirmera que la consigne est
   passée ; **l'œil, en aveugle**, dira dans quel sens le corps part. Les deux,
   pas l'un ou l'autre.
4. **Éprouver `/sensor/imu` comme instrument** — même protocole que le §4.4 :
   on pousse, on soulève, on relit. Si l'IMU suit le corps, on tient enfin une
   mesure, et **seuil, tenue et cohabitation** se font en chiffres, en tangage
   et roulis.
5. **Seuil, tenue et cohabitation** — à l'IMU pour le tangage et le roulis, à
   l'œil en aveugle pour le lacet. Le registre `transform` sert de contrôle dans
   les deux cas : il dit si la commande a été retenue, ce qui distingue
   « ignorée » de « retenue mais sans effet ».
6. **`pose_control`** : jamais essayée, champs inconnus, à traiter comme
   `attitude_control` l'a été — retour éprouvé avant l'aller, plateau, aveugle.
7. **Les pieds, en dernier et avec méthode.** Bornes inconnues, équilibre en
   jeu. Et une raison de plus d'attendre : on ne sait pas encore si les lire
   renseigne sur où ils sont.

---

## 7. Ce qui reste vrai de la soirée du 02/09

Rien de ce qui a été mesuré n'est invalidé — c'est la **lecture** qui l'était,
pas les faits.

- Le corps répond en temps réel : établi, et maintenant expliqué — c'est
  `TransformService` derrière la façade.
- Les signes du corps (`yaw > 0` vers sa gauche, `pitch > 0` vers l'avant) :
  établis, en aveugle, six essais sur six.
- Le robot joue nos conteneurs `.avi` sans compilation : établi, et sans rapport
  avec tout ceci.
- La tête répond à partir de 0,30 rad : établi.

Et deux choses s'y ajoutent, établies par le relevé en cinq postures :

- le **repère** de `transform/*` est celui des fichiers d'action — rien à
  convertir entre ce que la Forge écrit et ce que ce service lit ;
- **le kit écrit bien dans ce service** : une consigne partie par la façade
  héritée se relit dans `transform/status`, avec le bon signe.

Ce qui **ne** change **pas** : la posture réelle se mesure toujours à l'œil, et
les séries en aveugle du 02/09 restent le meilleur instrument dont on dispose.
Ce que la découverte apporte n'est pas une mesure, c'est un **contrôle** — on
sait désormais séparer « la commande n'est pas passée » de « la commande est
passée et n'a rien fait de visible ».

---

*Note écrite hors ligne le 02/09/2026, à partir de
`sondes/rapports/20260901/openapi_map_20260901_0013.json`,
`sondes/rapports/20260902/sonde_51_get_20260902_1107.md` et de la documentation
publique du constructeur. Aucun secret, aucun identifiant, aucune adresse.*
