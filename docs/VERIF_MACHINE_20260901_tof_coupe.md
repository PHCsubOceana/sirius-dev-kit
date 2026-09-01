# Le capteur de distance est coupé par le firmware 2.5.5

**Vérification machine du 1er septembre 2026, robot `<IP_DU_ROBOT>`, firmware 2.5.5.**
Enquête menée entièrement en **lecture seule** — aucun mouvement, aucune écriture,
aucun service appelé. Scripts et rapports bruts à la racine du dossier Sirius
(`sonde_tof.ps1`, `diag_tof_ros_vs_rest.ps1`, `diag_tof_pourquoi.ps1`,
`diag_tof_decisif.ps1`, `diag_tof_source.ps1`, `recup_logs.ps1`,
`sonde_tof_mode.sh` / `.ps1`, `sonde_tof_opcode.sh`).

---

## En une phrase

**Le firmware 2.5.5 désactive le capteur de distance à chaque démarrage. Le
matériel va bien, la liaison va bien, le capteur est éteint par décision
logicielle — et rien ne le documente.**

---

## 1. Le constat

`GET /api/v1/sensor/tof` répond **200** et sert une grille 4×4 entièrement vide :
`distance_mm: 0`, `valid: false`, seize fois. Relevé sur 118 trames en quatre
phases (champ libre, obstacle à 40 cm, obstacle à 15 cm, balayage à la main) :
**aucune mesure valide, jamais.**

Or le **25 juillet 2026**, sur cette même machine, le même topic donnait :

```
distances: 19, 26, 35, 29, 29, 25, 30, 37, 29, 52, 51, 31, 31, 33, 32, 32
valid:     true × 16
```

*(source : `rapport_capteurs_20260725.txt`)*

## 2. La chaîne, remontée maillon par maillon

| Maillon | Vérifié | Verdict |
|---|---|---|
| Pont REST `core_api_node` | abonné au bon topic, QoS identique de part et d'autre | **innocent** |
| Nœud `state_sensor_tof_node` | `active`, publie à **245 Hz**, journal sans une seule erreur depuis 2023 | **innocent** |
| Topic `/state_sensor/tof/distance_array` | `distances`, `valid` **et `raw_registers` tous nuls** | symptôme |
| Source amont `/device_modbus/read_buffer_view` | **pleine de données vivantes** (voir §4) | **innocent** |
| Liaison série SLP | active, 250 trames/s | fonctionne |
| **Commande d'activation du ToF** | **`mode=OFF` envoyée à chaque boot** | **la cause** |

Le nœud ToF n'accède à aucun matériel : son binaire ne contient **aucune chaîne
`/dev`, `i2c`, `spi` ni `uart`. Il est abonné à un seul topic de données —
`/device_modbus/read_buffer_view` (`std_msgs/UInt16MultiArray`) — dont il découpe
une fenêtre de **11 registres** (`Invalid raw_registers size: %zu, expected 11`).

## 3. ★ La cause, dans les mots du firmware

Deux messages extraits du binaire `modbus_driver`
(`src/device_modbus_node/src/slp_core.cpp`, lignes ~1121 et ~1125) :

```
🚫 SLP ToF 避障已关（mode=OFF + motion gate=0）
   « Évitement ToF par SLP DÉSACTIVÉ (mode=OFF + porte de mouvement=0) »

❌ SLP 关 ToF 避障失败(ok=%d result=%u)——避障可能还开着，
   ToF 被遮挡时下位机会自行动腿
   « Échec de la DÉSACTIVATION de l'évitement ToF — l'évitement est
     peut-être encore actif ; quand le ToF est obstrué, le bas-niveau
     bougera les pattes de lui-même. »
```

**Le ToF n'est pas un capteur passif : c'est un réflexe d'évitement d'obstacle
autonome, implanté dans le microcontrôleur bas niveau.** Le Linux ne fait que le
commander. En `mode=OFF`, le télémètre ne mesure plus du tout — d'où les onze
registres à zéro, et la grille vide jusqu'au REST.

### Daté à la minute

La ligne « ToF 避障已关 » apparaît **7 fois dans le journal du `modbus_driver`,
toutes à partir du 31/08/2026 01:25:07 (heure robot)**. Elle est **totalement
absente** des sessions de juillet et du 1er août, quand le capteur donnait ses
seize valeurs.

| Session (heure robot) | resync | have_pose | ToF |
|---|---|---|---|
| 30/07 → 01/08 19:28 | 0 | 1 | actif |
| 01/08 01:43 → 01:50 | 0 | 1 | actif |
| 30/08 23:05 → 31/08 01:01 | 238 | 1 | actif |
| 31/08 00:56 → 01:12 | 0 | 1 | actif |
| 31/08 01:12 → **01:23:17** | 0 | 1 | **dernier boot sain** |
| 31/08 **01:25:09** → 01:27 | 288 684 | 0 | **coupé** |
| 31/08 01:28 → 05:47 | 31 929 071 | 0 | coupé |
| 31/08 05:49 → 09:14 | 25 390 564 | 0 | coupé |
| 01/09 06:07 → 06:45 | 4 681 987 | 0 | coupé |

*(L'horloge du robot avance d'environ 6 h sur l'heure de Paris : ce « 31/08 01:25 »
correspond à la soirée du 30 août, c'est-à-dire à la mise à jour vers 2.5.5.)*

## 4. ★ Ce que l'enquête a révélé au passage — un étage entier, non documenté

Le Sirius a un **microcontrôleur ESP32 en bas niveau**, et personne ne le
mentionne — ni la doc du constructeur, ni la spec du SDK, ni nos relevés :

```
🔗 SLP 串口已打开: /dev/ttyUSB0 @1Mbps 8N1
🤝 SLP HELLO: 对端 proto 1.2 fw 3.50.3 joints=14 max_rate=400Hz
✅ 已读取 ESP32 固件版本(SLP): 3.50.3
🔗 SLP TX 线程启动 (250 Hz CMD 节拍)
```

- Protocole maison **SLP**, version 1.2, sur `/dev/ttyUSB0` à **1 Mbit/s, 8N1**.
- Firmware ESP32 **3.50.3**, **14 articulations**, cadence maximale **400 Hz**,
  cadence de commande réelle **250 Hz**.
- Repli possible vers du Modbus : `SIRIUS_LINK_PROTOCOL=modbus` (par défaut `slp`).
- Autre variable reconnue : `SIRIUS_DOWNLINK_MODE=pose_frame` — dans ce mode
  *« le bas-niveau court la démarche et s'auto-équilibre tout seul »*, et
  *« la voie des 14 encodeurs ne prend pas effet »*.
- **L'ESP32 tient aussi les LED** (`SET_LED_PIXELS`), le couple (`PT_ARM` /
  `PT_RELEASE` / `PT_GAIT`), l'équilibre et le relevage après chute.

### Le tampon partagé, décodé

`/device_modbus/read_buffer_view` (lecture) porte, en direct :

```
17181, 16074, 61581, 15693, 41828, 16668, …    quaternion / IMU
2106, 2435, 2113, 1975, 1660, 1986, 1991,
2259, 1974, 2108, 1825, 2124, 2064, 1935       les 14 articulations
17, 7, 32, 65511, 65534, 65514, …              vitesses / courants (signés)
```

`/device_modbus/write_buffer_view` (écriture) porte notamment **douze `2000`** —
les limites de couple des douze articulations de pattes.

Et il existe un service d'écriture, d'une simplicité redoutable :

```
sirius_msg/srv/SetModbusWriteBufferArray
  uint16   start_index
  uint16[] values
  ---
  bool     success
  string   message
```

`/device_modbus/set_modbus_write_buffer_array` — **écriture arbitraire, à index
arbitraire, sur le bus qui porte le couple des servos.**

## 5. Le `resync` : anormal, mais hors sujet

Depuis le même boot, la liaison SLP se resynchronise **~2 060 fois par seconde**
pour ~250 trames/s (ratio stable de 7,7 à 8,1), avec `have_pose=0` et un registre
d'état qui gagne la valeur `0x001a`. C'est manifestement pathologique.

**Mais ce n'est pas la cause des zéros** : le tampon de lecture est plein de
données fraîches et correctes. À traiter comme un dossier séparé.

## 6. Conséquences pour Studio 360

1. **L'onglet Déambulation est inopérant sur 2.5.5**, et pas à cause de nous.
   `deambulation.py` s'abonne à `/state_sensor/tof/distance_array` : il recevra
   des zéros. À dire franchement dans le kit et sur le site.
2. **Notre phrase « le ToF n'existe que sur le ROS embarqué » est à réécrire, pas
   à supprimer.** La route REST existe bel et bien (`GET /api/v1/sensor/tof`) —
   mais elle sert du vide sur ce firmware. Formulation juste : *le canal réseau
   existe depuis 2.5.x ; sur 2.5.5 il ne renvoie aucune mesure, parce que le
   firmware désactive le télémètre au démarrage.*
3. **`availability: "ready"` de l'`openapi-map` ne vaut pas « fonctionne ».**
   La route est déclarée prête et ne renvoie rien. Argument de plus pour l'idée
   d'un onglet qui lit la carte *et* teste réellement.
4. **Un étage ESP32 entier à documenter** : SLP 1.2, fw 3.50.3, 14 axes, 400 Hz,
   1 Mbit/s. Inédit publiquement. Sujet à lui seul.

## 7. Lignes rouges avant d'aller plus loin

- **Ne rien écrire dans `/device_modbus/write_buffer_topic` ni appeler
  `set_modbus_write_buffer_array`** tant que la cartographie des registres n'est
  pas établie en lecture : le couple des servos est dans le même tampon.
- **Rallumer l'évitement n'est pas neutre.** Le firmware prévient lui-même que
  le bas-niveau *bougera les pattes tout seul* quand le ToF est obstrué. Un
  robot qui déclenche des mouvements sans passer par le haut niveau, c'est
  exactement le genre de chose contre laquelle le kit met en garde.
- Aucun mot de passe, aucune clé, aucun contenu du canal bêta dans ce document.

## 8. À faire ensuite

1. ~~Chercher un autre nœud qui rallumerait l'évitement~~ — **fait, §9 : il
   n'en existe aucun.**
2. ~~Cartographier le tampon de lecture~~ — **fait, §11 : 85 registres.**
3. Explorer `/perception/event` et `/perception/state` (nœud
   `perception_bridge_node`), non examinés à ce stade.
4. Traiter le `resync` comme un dossier distinct.
5. **Décision à prendre à froid** : accepter la perte de la Déambulation sur
   2.5.5, ou tenter un retour arrière. Ne rien décider en pleine session.

## 9. ★ Il n'existe aucun chemin logiciel pour le rallumer

Recherche exhaustive dans **toute** l'installation ROS du robot (tous les
binaires et bibliothèques, extraction UTF-8 comprise) : le seul symbole qui
gouverne l'évitement est

```
device_modbus::SlpCore::setAvoidOff()
device_modbus::LinkCore::setAvoidOff()
```

**Il n'y a pas de `setAvoidOn`.** Ce n'est pas une bascule dont le firmware
aurait choisi la position par défaut : seule la direction « éteindre » est
implantée. Et le pilote insiste jusqu'à confirmation — deux autres chaînes du
binaire le montrent :

```
avoid_off=1（已确认）            « avoid_off=1 (confirmé) »
avoid_off=0（失败，将重试）       « avoid_off=0 (échec, on réessaiera) »
```

Vérifié aussi, et négatif partout :

- **Aucun paramètre ROS** lié au ToF, à l'évitement ou à une porte, sur
  `behavior_engine_node`, `sirius_motion_control_node`, `perception_bridge_node`
  ni `lvgl_gui_node`.
- **Aucune variable d'environnement** : le binaire n'en reconnaît que trois
  (`SIRIUS_LINK_PROTOCOL`, `SIRIUS_DOWNLINK_MODE`, `SIRIUS_POSTURE_TRACE`).
- **Aucun service ni topic** d'évitement. *(La piste `liblvgl_ros2_gui_lib.so`
  était une fausse alerte : ses correspondances sont `scaleImageToFit` et
  `avoid_ros_namespace_conventions`. L'écran ne propose rien.)*

➡️ **Sur 2.5.5, le capteur de distance est hors d'atteinte par les voies
normales.** Il ne reste que deux chemins, tous deux à peser à froid :
l'injection d'une commande SLP brute dans le tampon d'écriture — **qui porte
aussi le couple des servos** — ou un retour à une version antérieure.

## 10. Le contexte OTA, et une piste de motif

`GET /api/v1/ota/config` et `/ota/check`, en lecture seule :

```json
{"channel":"default","config_file":"/root/.ota_channel",
 "server_url":"http://8.163.38.44:8080"}

{"available":false,"current_version":"2.5.5","latest_version":"2.4.8",
 "download_size":110892422, "release_notes":"…"}
```

- Le robot est sur le canal **`default`**, dont la dernière version publiée est
  **2.4.8** — la machine tourne donc **en avance sur le canal stable**, et
  `available:false` (rien à installer).
- Le canal se change par le fichier **`/root/.ota_channel`**.

**Les notes de version de 2.4.8 donnent probablement le motif de la coupure :**

> « 1. **Lower machine firmware upgrade, added torque overload protection.** »

Le firmware du bas-niveau a reçu une **protection de surcharge de couple** — et
c'est justement le seul paramètre ROS que le pilote expose
(`motor_overload_protection_enabled: true`). Hypothèse cohérente : un réflexe
d'évitement qui bouge les pattes de son propre chef entre en conflit avec une
protection de couple gérée au même étage. Le constructeur aurait tranché en
retirant le réflexe. **Hypothèse — pas vérifiée.**

## 11. Le tampon de lecture, cartographié (85 registres)

Relevé complet, robot debout au repos :

```
idx  0-19 : 25645 16080 59402 15644 51870 16668 0 15994 0 0
            32768 48827 49807 15989 62914 49176 7864 16793 34750 45
idx 20-33 : 2106 2435 2113 1975 1660 1986 1991 2259 1974 2108 1825 2124 2064 1935
idx 34-47 : 17 7 32 65511 65534 65514 65521 65511 25 2 2 65519 25 65501
idx 48-52 : 18506 17268 61827 16383 72
idx 53-84 : 0 … 0  (sauf idx 65 = 65530)
```

- **20 → 33 : les 14 positions articulaires** (12 pattes + lacet et tangage de tête).
- **34 → 47 : 14 valeurs signées** (vitesses ou courants ; 65511 = −25, 65534 = −2).
- 0 → 19 : quaternion et IMU (paires d'octets de flottants).
- **53 → 84 : la zone morte**, où doit se trouver la fenêtre de 11 registres du
  ToF. Tout est à zéro sauf l'index 65 (= −6 signé).

Les 14 positions se rafraîchissent en direct : **la liaison fonctionne**, seule
la zone du ToF est vide. La démonstration est close.

## 12. ★★ Preuve définitive : la fonction a été AJOUTÉE par la mise à jour

Le robot conserve une **sauvegarde OTA complète de l'installation précédente** :

```
/root/.ota_backup/backup_20260725_003511/install/    (160 Mo, arborescence complète)
```

Les deux versions de la bibliothèque du pilote modbus, sur la même machine :

| Version | Date | Taille | `setAvoidOff` | chaînes ToF / 避障 |
|---|---|---|---|---|
| **ancienne** | 2026-07-17 17:11 | 261 140 o | **NON** | **aucune** |
| **actuelle** | 2026-08-03 14:44 | 297 346 o | **OUI** | les deux messages |

**La fonction qui désactive le télémètre n'existait pas dans le firmware
précédent. Elle a été introduite dans le build du 3 août 2026**, installé sur
cette machine par la mise à jour du 30 août.

Ce n'est plus une corrélation entre un redémarrage et un symptôme : c'est la
comparaison de deux binaires, avant et après, sur la même machine. Le dossier
est clos au niveau de preuve le plus élevé qu'on puisse atteindre sans le code
source.

*(La sauvegarde contient aussi un fichier `VERSION` et l'arborescence `install`
entière : elle permet de dater n'importe quel autre changement de la même
manière. C'est un outil de comparaison durable, à ne pas effacer.)*

---

*Règle du projet : rien de public sans vérification machine. Tout ce document est
vérifié le 01/09/2026 sur firmware 2.5.5, en lecture seule.*
