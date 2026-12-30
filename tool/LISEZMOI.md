# Studio 360 pour Sirius — mode d'emploi

**Studio 360** — kit de développement *pour Hengbot Sirius, projet
indépendant*.

> **Projet indépendant d'explorations360, sans lien ni affiliation avec
> Hengbot.** Sirius et Hengbot sont des marques de leurs propriétaires
> respectifs. Ce kit est le fruit d'un travail de rétro-ingénierie de l'API du
> robot : il n'est ni fourni, ni approuvé, ni soutenu par le constructeur.

> ## ⚠️ À qui s'adresse ce kit — à lire avant de commencer
>
> **Cet outil s'adresse à des personnes qui savent coder et qui savent ce
> qu'elles font.** Il pilote un robot réel : des moteurs qui bougent, un
> appareil qui marche, se lève et peut tomber. Il ne comporte aucun
> garde-fou parental, aucune authentification, et il expose des commandes
> issues de rétro-ingénierie que le constructeur ne documente pas.
>
> **Fourni tel quel, sans assistance et sans garantie d'aucune sorte.**
> Personne ne s'engage à répondre à une question, à corriger un défaut, ni à
> maintenir la compatibilité avec les futurs firmwares. Certaines commandes
> sont marquées « non vérifiées » : elles peuvent ne rien faire, ou faire
> autre chose que ce qu'on croit.
>
> **Vous êtes seul responsable de votre robot, de son environnement et de ce
> qui pourrait être endommagé.** Utilisez-le sur un sol plat et dégagé, en
> restant à portée de main, et n'exécutez pas une commande dont vous ne
> comprenez pas l'effet. Si ces conditions ne vous conviennent pas, ne
> l'utilisez pas.


*L'outil s'appelait « Sirius Studio » jusqu'à la v2.6 ; renommé à la v2.7 pour
ne plus se confondre avec l'application officielle du constructeur. Les archives
déjà diffusées gardent leur nom de fichier.*

**L'interface s'installe sur le téléphone (rendu fonctionnel en v2.8.1).** Par
défaut le helper n'écoute que sur ce PC ; lance **`demarrer_telephone.bat`** pour
le rendre joignable depuis le Wi-Fi. La fenêtre affiche alors l'adresse à taper
dans le navigateur du téléphone (la ligne « à ouvrir sur le téléphone » — même
réseau que le PC). Ouvre-la, puis « Ajouter à l'écran d'accueil » : l'application
s'ouvre en plein écran, sans barre d'adresse, avec sa propre icône. Les cinq
écrans sont utilisables à 390 px de large, et le zoom reste actif si tu en as
besoin.

⚠️ Le mode téléphone rend le pilotage du robot accessible à **tout le Wi-Fi, sans
mot de passe** : à n'utiliser que sur un réseau de confiance. Le coupe-circuit
reste actif, et le mode PC (`demarrer.bat`) n'expose rien.

Sur iPhone, l'ajout à l'écran d'accueil suffit. Sur Android, Chrome réserve la
proposition d'installation aux adresses sécurisées : la page reste parfaitement
utilisable, mais sans l'installation en un clic — c'est une contrainte du
navigateur, pas du kit.

**Le thème suit maintenant l'ordinateur.** Le bouton de la barre du haut
parcourt sombre, clair, puis « système ». Dans ce dernier mode, l'interface
bascule avec le réglage jour/nuit de la machine, même en cours d'utilisation.
Le thème choisi s'applique désormais avant le premier affichage : plus de flash
clair au chargement.

La version s'affiche à trois endroits : dans la fenêtre noire au démarrage,
sur l'écran de connexion, et dans la barre du haut de l'interface. Elle vient
du fichier `VERSION.txt` — un seul endroit à changer, tout suit.

---

## Démarrage

### Avec ton robot

1. Allume le robot, vérifie qu'il est sur **le même réseau Wi-Fi** que ton PC.
2. **Double-clique `demarrer.bat`** — le navigateur s'ouvre tout seul.
3. **Saisis l'adresse IP du robot dans l'interface**, puis clique « Connecter ».
   Elle est mémorisée : les fois suivantes, un clic sur l'adresse récente suffit.

L'IP du robot s'affiche sur son écran, dans le menu Réseau.

### Sans robot (découverte, démonstration)

**Double-clique `demarrer_simulateur.bat`**, puis connecte-toi à `127.0.0.1`
dans l'interface. Un robot simulé répond, avec des données calquées sur les
mesures du vrai. Rien ne peut être endommagé — idéal pour montrer l'outil.

### Déambulation — le robot se promène seul

L'onglet **Déambulation** montre ce que le robot perçoit devant lui (son capteur
de distance, seize zones en grille 4×4), ce qu'il en déduit, et permet de le
lancer. L'évitement lui-même tourne **à bord du robot** : une route réseau existe
bien (`GET /api/v1/sensor/tof`), mais le calcul, lui, se fait à bord. Il faut donc y déposer un fichier, une fois :

```
scp deambulation.py root@<IP_DU_ROBOT>:/root/
ssh root@<IP_DU_ROBOT>
python3 /root/deambulation.py --service
```

L'onglet Déambulation devient alors vivant.

> ⚠️ **Sur firmware 2.5.5, cela ne suffira pas — et ce n'est pas de votre fait.**
> Ce firmware **désactive le capteur de distance à chaque démarrage** : le nœud
> tourne, mais il ne reçoit que des zéros. L'onglet vous le dira au chargement,
> avec la date du relevé. Rien à réparer de votre côté ; la fonction reprendra
> telle quelle le jour où le capteur revient. Vérifié le 01/09/2026. Tant que ce programme ne tourne pas,
il affiche « service injoignable » — c'est normal, il ne manque que ça.

> ⚠️ **SOL PLAT UNIQUEMENT.** Jamais sur une table, un plan de travail ou un lit,
> jamais près d'un escalier, d'une marche ou d'un bord. Le robot sait voir un
> obstacle devant lui, et sait *en principe* voir le vide — mais **cette
> détection du vide n'a jamais été éprouvée au bord d'un vrai dénivelé** : ne
> comptez pas dessus. Il ne voit rien derrière lui. Restez à portée de main.
>
> Au lancement, **rien ne bouge** : le programme observe et écrit ce qu'il ferait.
> Le robot ne marche que si vous cliquez **Démarrer**. **Arrêter**, ou les touches
> **Échap** et **Espace**, le stoppent et remettent les consignes à zéro.

### Sur le téléphone

**Double-clique `demarrer_telephone.bat`** (au lieu de `demarrer.bat`). La
fenêtre affiche une adresse du type `http://192.168.x.x:8787` : tape-la dans le
navigateur de ton téléphone, sur le **même Wi-Fi** que le PC, puis « Ajouter à
l'écran d'accueil » pour l'installer.

⚠️ Ce mode ouvre le pilotage du robot à tout le réseau Wi-Fi, **sans mot de
passe** — réseau de confiance uniquement.

> La première utilisation installe les dépendances Python (~30 s). Ensuite le
> démarrage est immédiat. Python doit être installé — https://www.python.org/downloads/
> en cochant **« Add Python to PATH »**.

Pour tout arrêter : ferme la fenêtre noire.

---

## ⚠️ Le réglage à connaître : Sol ou Bureau

Le robot a deux **environnements**, et c'est le piège numéro un :

- **Bureau** — il bride sa démarche et ses mouvements amples pour ne pas tomber
  d'une table. Résultat : **il bouge les pattes sans avancer**.
- **Sol** — démarche complète, déplacements réels.

Sorti d'usine il est en mode **Bureau**. Si ton robot piétine sur place, c'est
presque toujours ça — pas la batterie, pas le réseau. Le réglage est dans
**Dashboard → Modes & comportement → Environnement**.

Autre chose utile : le robot **s'endort après un moment d'inactivité** et se
met accroupi. Dans cet état, un ordre de marche ne donne rien. Réveille-le en
jouant une action (par exemple « Posture debout standard ») avant de le piloter.

Sur le robot, ce réglage se change aussi par un **swipe vertical sur l'écran de
la tête**. Le bouton **Sol / Bureau** de l'interface fait la même chose à
distance ; le bouton **Redresser** joue le rôle du réveil.

---

## L'interface

**Dashboard** — batterie, températures moteurs, posture, émotion, nœuds ROS,
vue caméra, pilotage rapide, actions favorites.

**Pilotage** — deux joysticks comme sur la manette Xbox : le gauche pour la
translation, le droit pour l'orientation. Souris et tactile. Au clavier :
`W`/`S` avancer-reculer, `A`/`D` latéral, `Q`/`E` rotation, **`Espace` = arrêt**.
En dessous : télémétrie en direct et journal des appels d'API.

Le sélecteur **Posture** couche et relève le robot. « Debout » rejoue exactement
l'action du bouton Reset — c'est la voie sûre, capturée sur l'interface
officielle. « Au sol » cherche l'action correspondante dans la bibliothèque de
ton robot et t'affiche le nom retenu : vérifie du regard que c'est bien la
bonne la première fois.

**Tête** — un troisième joystick, à part, sur la page Pilotage. Il est
*collant* : la tête garde la direction qu'on lui donne quand on lâche le
pommeau, ce qui est le comportement utile pour regarder autour de soi avec la
caméra. Le bouton **Recentrer** la ramène au neutre. L'amplitude est bridée à
±26° en lacet et ±20° en tangage, sous le domaine déclaré du robot. Cette
commande est la seule du kit qui n'ait pas encore été confirmée sur le
matériel : si la tête ne bouge pas, bascule le sélecteur sur **Corps** et
regarde la réponse du robot dans le journal d'API — elle nous dira lequel des
deux noms de champ est le bon.

**Vue caméra** (sur le Dashboard) — le flux vidéo arrive en direct du robot,
en pair-à-pair. Par-dessus l'image, les **boîtes de détection** et les **points
du squelette** sont dessinés en temps réel. Juste en dessous, le panneau
**Suivi en temps réel** liste ce que la vision sait reconnaître avec, en face
de chaque nom, le nombre d'objets actuellement suivis : `Corps (1)`,
`Main (0)`… Une classe inconnue qui apparaîtrait s'ajoute d'elle-même à la
liste — c'est ainsi qu'on découvrira ce que le modèle embarqué sait vraiment
détecter.

**Actions** — la bibliothèque du robot, filtrable, avec traduction française
des noms (le robot les stocke en chinois).

**Système** *(nouveau en v2.7)* — la page de diagnostic, et celle qui dit le
plus franchement ce que le robot **ne mesure pas**.

- *Vision* — les interrupteurs de détection et de suivi de visage, et les
  compteurs de la perception en temps réel : `face`, `body`, `head`, la cadence
  des trames et l'âge de la dernière.
- *Thermique* — la **température de la batterie** est la seule que le robot
  publie vraiment, et elle est affichée. Les **quatre sondes de patte sont
  muettes** sur ce firmware : elles renvoient 0, c'est écrit à l'écran plutôt
  que maquillé. La **température CPU n'est pas disponible**, et l'interface dit
  pourquoi : elle n'existe ni sur le WebSocket ni sur l'API REST du robot ; sa
  seule source connue est un topic ROS interne (`/fan_breathing/cpu_temp`) que
  rien ne relaie vers le pont web. Un tiret honnête vaut mieux qu'un chiffre
  inventé.
- *Moteurs* — la charge des 14 moteurs et l'état du coupe-circuit.
- *Métriques* — processeur, disque, nœuds ROS actifs, réseau, fraîcheur du lien.

⏳ **Deux interrupteurs de cette page ne sont pas éprouvés**, et l'interface le
signale : la **protection thermique des moteurs**
(`MOTOR_SET_THERMAL_PROTECTION`) et le **suivi de visage**
(`VISION_SET_FACE_TRACKING`). Leur nom réseau est sûr, leur effet ne l'est pas —
et pour le second, le nœud `face_tracker` **ne tourne pas** sur ce firmware : la
commande sera sans doute acceptée sans que rien ne bouge. Si tu constates le
contraire sur ta machine, dis-le-nous : c'est exactement ce qu'on cherche à
savoir.

📌 Il s'agit de **détection** de visage — savoir qu'un visage est là et où il
est. **Pas de reconnaissance faciale identitaire** : le robot ne sait pas *qui*
est devant lui, et rien dans son API ne le permet.

**Modes & comportement** (sur le Dashboard) — l'environnement Sol/Bureau, le
mode autonome, les actions aléatoires, l'interaction IA et le déclenchement
vocal. Le **mode autonome** mérite attention : quand il est actif, le robot
décide seul et peut annuler tes commandes.

Un bouton **Arrêt** reste accessible en permanence dans la barre du haut, à
côté de l'interrupteur **autonome / manuel**. Depuis la v2.7, cet interrupteur
agit pour de bon sur le robot — il envoyait auparavant sa bascule à l'affichage
seulement.

---

## Sécurité

Trois protections se cumulent.

**Le robot** écrête lui-même les angles articulaires et son espace de travail
(`joint_clamp_enabled`, `ws_clamp_enabled`) et détecte les sauts d'angle.

**Le helper** refuse les consignes hors domaine *avant* de les envoyer. Limites
relevées sur le robot : avant 0,24 m/s, arrière 0,16 m/s, latéral ±0,20 m/s,
rotation ±1,2 rad/s, pitch et roll ±30°.

**Le coupe-circuit** surveille la charge des 14 moteurs. Au-delà de
**850 ‰ maintenus 0,8 s**, il arrête le robot et verrouille les commandes
jusqu'à réarmement depuis l'interface. Seuil calibré sur mesures réelles : le
fonctionnement normal plafonne à ~540 ‰ quelle que soit l'allure, un moteur en
butée dépasse 950 ‰ de façon *soutenue*.

L'arrêt est **vérifié** : le helper répète l'ordre jusqu'à ce que la télémétrie
confirme la vitesse nulle, et alerte si ce n'est pas le cas.

### Bonnes pratiques

Robot **au sol**, espace dégagé, gardé à l'œil lors des premiers essais.
Désactive le **mode autonome** pendant tes tests (interface officielle du robot
→ Inner World) : sinon il reprend la main et annule tes commandes. Évite les
sessions très longues en continu, les moteurs chauffent.

---

## Contenu du dossier

```
VERSION.txt                  le numéro de version du kit
demarrer.bat                 lancement avec le robot
demarrer_simulateur.bat      lancement sans robot
demarrer_telephone.bat       lancement en mode réseau (accès téléphone)
sirius_helper.py             le pont robot ↔ navigateur (+ sécurité)
deambulation.html            la page Déambulation, servie sur /deambulation
perception.html              la page Perception, servie sur /perception
boite_noire.html             la page Boîte noire, servie sur /boite
boite_noire.py               l'enregistreur et le rejeu des flux du robot
orgue.html                   l'orgue à LED audio-réactif, servi sur /orgue
sifflement.html              le sonomètre, servi sur /sifflement
tableau.html                 la page Vie du robot, servie sur /tableau
enchainements.html           la page Enchaînements, servie sur /enchainements
accueil.html                 la page « Tous les outils », servie sur /accueil
yeux.html                    la page Yeux et visage, servie sur /yeux
editeur.html                 l'éditeur d'actions, servi sur /editeur
miroir.html                  le Miroir, servi sur /miroir
pilote.html                  le pilotage par IA, servi sur /pilote
coffre.html                  le Coffre, servi sur /coffre
fabrique.py                  fabrique les regards (GIF) et les actions (.avi)
forge.py                     lit et écrit le conteneur des actions
miroir.py                    le calcul du Miroir
coffre.py                    la sauvegarde du robot (lecture seule)
restaure.py                  la restauration d'une copie
sirius_mcp.py                le serveur MCP, lancé par Claude Desktop
i18n.js                      le moteur de traduction partagé par ces pages
pont_ros.py                  le pont HTTP → ROS — à DÉPOSER SUR LE ROBOT
                             (facultatif : sans lui, tout passe par SSH)
deambulation.py              l'évitement d'obstacles — à DÉPOSER SUR LE ROBOT
                             (voir « Déambulation » plus haut · sol plat)
mock_robot.py                le robot simulé
ui/                          l'interface web
lire_limites_servos.sh       relevé des limites (avancé, SSH)
ecran_tete.sh                diagnostic de l'écran de la tête (avancé, SSH)
```

---

## Nouveautés de la v2.9.4

**Le Coffre** (`/coffre`) copie sur le PC ce qui se trouve dans le robot : actions
et visages, réglages et mémoire, logiciel, version précédente. La sauvegarde lit par SSH et
n'écrit rien sur le robot ; chaque archive est relue en entier avant d'être
déclarée bonne. Les copies peuvent contenir le mot de passe du Wi-Fi et vos
conversations : gardez-les pour vous.

**Et il sait restaurer.** La page compare d'abord la copie au robot, sans rien
écrire, puis ne renvoie que les fichiers manquants ou modifiés. Ceux qu'elle
remplace sont copiés sur le PC avant, donc une restauration peut se défaire. Rien
n'est supprimé du robot, et tout est relu à la fin. Le logiciel du robot ne se
remet que sur la **même version**, robot couché : pour changer de version, il faut
le paquet officiel du constructeur.

**La page Yeux est nettoyée.** Le pavé de contrôle par UDP, qui n'a jamais rien
commandé sur ce firmware, est retiré avec ses routes `/api/eyes`. À la place, la
**Fabrique de regards** : une expression, un mouvement, des couleurs, et la page
fabrique un GIF à la taille de l'écran (240 × 284), l'envoie et l'affiche.

**L'éditeur d'actions** (`/editeur`) compose un mouvement pose par pose et en
fait une vraie action `.avi`, lue par le robot comme les siennes. Pattes plantées
seulement. Amplitudes et vitesses sont bornées à ce qui a été relevé sur seize
actions d'origine ; une pose trop rapide est ralentie, et la page le dit.

**Le Miroir** (`/miroir`) : devant la caméra, le robot suit votre buste, de côté
et d'avant en arrière, pieds en place. Rien n'est enregistré. Il s'arrête si la
page se ferme, si la sécurité se déclenche, ou au bout de cinq minutes. La tête
est à l'essai : son sens n'est pas encore vérifié. Pour l'avant et l'arrière, le
robot vous voit mieux à hauteur de poitrine que depuis le sol. **Fonction à
l'essai** : il réagit avec un léger retard, et mieux vaut être seul dans le champ.

**Le pilotage par IA** (`/pilote`) branche Claude Desktop, ou tout logiciel
compatible MCP, sur le kit. Les mouvements sont refusés tant que vous ne les avez
pas autorisés sur la page, et l'autorisation tombe à la fermeture. Une photo
n'est envoyée à l'IA que lorsqu'elle demande ce que voit le robot.

**Sécurité : le helper n'accepte plus les autres sites.** Jusqu'ici, une page web
quelconque ouverte dans le même navigateur pouvait appeler le helper, donc
commander le robot, pendant que le Studio tournait. Seules les pages du Studio le
peuvent maintenant, WebSocket compris. Mettez à jour pour cette seule raison.

**Limites connues.** Vérifiés sur un vrai robot (firmware 2.5.5) : la sauvegarde,
la restauration d'un fichier, la Fabrique de regards, l'éditeur d'actions et le
Miroir, d'un côté à l'autre. La restauration du logiciel et le pilotage par IA n'ont tourné que sur simulateur.

## Nouveautés de la v2.9.3

**Plus aucune clé brute à l'écran.** En v2.9.2, la carte LED de l'onglet *Vie du
robot* affichait huit noms de clés (`js.ledToutes`, `js.ledUni`…) au lieu de ses
textes, en français comme en anglais. La grille était dessinée au chargement,
avant que le dictionnaire de la page ne soit installé. Chaque page confie
désormais son dictionnaire à `S360.charge()` dès qu'il est défini, et les textes
de la grille se retraduisent à chaque bascule de langue sans redessiner la carte.

**L'anglais est complet sur les neuf pages.** Passage systématique dans le
navigateur, page par page, texte rendu et infobulles compris : la page
*Perception* (Faces / Gestures / Objects), les tailles de la *Boîte noire*
(KB, MB), les infobulles du pavé de marche de la *Déambulation*, et une dizaine
de libellés des *Enchaînements* et des *Yeux* restaient en français.

**Un contrôle de plus avant chaque publication.** `verif_coherence.py` vérifie
que chaque page charge son dictionnaire avant tout appel de traduction, et que
chaque clé utilisée existe en français ET en anglais. Il a attrapé un oubli
pendant l'écriture même de cette version.

## Nouveautés de la v2.9.2

**Les outils s'ouvrent enfin par-dessus l'interface.** Six pages du kit étaient
servies sans qu'aucun lien de l'interface principale n'y mène : elles existaient,
elles étaient traduites, et il fallait connaître leur adresse. Un bouton
**Outils** ouvre désormais chacune d'elles dans un cadre posé sur l'interface,
avec un bouton pour fermer et un lien « Pleine page » — **rien ne navigue, le
menu principal reste derrière**. La première tentative envoyait l'utilisateur
ailleurs et lui faisait perdre ses repères ; celle-ci ne déplace rien.

> C'est la troisième fois qu'une page part sans point d'entrée. Un contrôle
> l'interdit maintenant : `verif_coherence.py` compare les routes de page du
> helper à ce qui les cite, et **refuse la livraison** si l'une d'elles est
> inatteignable. Il a été éprouvé sur un kit truqué avant d'être cru.

**Repos — couper le couple.** Un Sirius allumé chauffe en permanence : couché,
ses quatorze servos travaillent toujours — 307 ‰ de charge commandée, et
l'arrière du robot chaud au toucher, parce que ce sont les épaules qui portent.
`lie_default_idle` n'est pas une position de repos, c'est une pose
**activement tenue**, pattes avant en l'air.

Une carte de l'onglet *Vie du robot* couche le robot et coupe le couple des
quatorze moteurs. La charge tombe à **5 ‰** et la gravité décide de la posture.
Trois précautions y sont câblées :

- **le réveil est éprouvé avant l'endormissement** — le couple maximal est
  renvoyé d'abord, et rien n'est coupé si le service ne répond pas ;
- **le robot est toujours couché avant** — couper le couple debout le fait
  s'effondrer ;
- **l'autonomie est coupée d'abord**, et rendue au réveil. Sans cela le robot
  redécide sa posture pendant qu'on la lui impose : chaque animation d'attente
  renvoie le couple maximal, et la mise au repos part en boucle couché/debout.

Le robot reste **raide** au toucher : au couple zéro les enroulements sont
court-circuités, ce qui freine sans rien dépenser. Éteint, les pattes pendent —
c'est ainsi qu'on l'a su.

**L'orgue à 18 LED marche vraiment.** Il était livré cassé, et de deux façons
qui ne disaient rien : le flux du micro était rangé dans une propriété en
lecture seule — l'exception était avalée, et **le mode micro n'avait jamais
démarré** — et la boucle d'analyse tournait en `requestAnimationFrame`, qui ne
s'exécute pas quand l'onglet passe en arrière-plan. La page dit maintenant
quand son canal ne s'ouvre pas, distingue « aucun son entendu » de « son
entendu, sortie éteinte », et part avec des réglages qui allument quelque chose
sur un micro d'ordinateur. Chaîne complète vérifiée sur le robot : les **12 LED
de tête et 6 de corps sont adressables une par une**.

**Un sonomètre, pour mesurer au lieu d'écouter.** Un servo qui siffle est un
servo qu'on alimente : ce sifflement suit l'alimentation en temps réel, quand la
température retarde de dizaines de minutes et que la « charge » affichée n'est
qu'une consigne. Une page écoute le micro, affiche le spectre au-dessus de
2 kHz et suit la **saillance** d'une raie — de combien le pic dépasse la médiane
de sa bande, ce qui distingue « une raie est apparue » de « tout est monté ».
Avec un silence de référence, des marques *réveil* / *repos* et un relevé qui
défile. Elle ne parle jamais au robot : le micro ne quitte pas la machine.

**La posture du corps se commande en temps réel — et le kit ne prévient plus à
tort.** Depuis juillet, `POST /api/head` accompagnait chacune de ses réponses
d'un avertissement : « commande déduite du firmware, non encore vérifiée sur le
robot réel ». Elle l'est désormais. `attitude_control` a été éprouvée sur la
machine, et sa variante **corps** incline bien le robot : dans une série en
aveugle, **quatre essais détectés sur quatre, aucun faux positif** sur quatre
essais nuls. Il existe donc un canal de posture qui ne passe ni par un fichier
d'action ni par la marche.

Les signes sont établis, dans le repère du robot — sa gauche est à la droite de
qui lui fait face :

| consigne | effet sur le corps |
|---|---|
| `yaw` positif | le robot tourne vers **sa gauche** |
| `pitch` positif | il se penche vers l'**avant** |

**Et un seuil qui explique une fausse panne.** Sous une certaine amplitude, la
commande part et ne se voit pas : **0,20 rad pour le corps, 0,30 pour la tête**.
Une consigne plus petite donne l'impression que rien ne répond. Le helper
expose maintenant ces seuils dans `/api/limits`, et signale dans sa réponse
qu'une consigne est passée en dessous.

Ce qui n'est **pas** établi, et que le kit ne prétend pas : le signe de la tête
— les deux essais se sont contredits — son tangage, jamais essayé, et la tenue
de la posture quand on cesse d'émettre. Relevés, chiffres et réserves dans
`docs/VERIF_MACHINE_20260902_attitude.md`.

**Une action écrite hors du robot s'y joue telle quelle.** Le format `.avi` des
actions était décodé ; il est maintenant écrit, compilé et **joué**. Le
compilateur du constructeur ne distingue pas notre conteneur du sien, et son
lecteur joue le nôtre **sans compilation du tout** : déposé seul, sans son
`.sact`, le fichier est lu, démultiplexé et joué. Écrire une action native,
c'est écrire un fichier.

Ce n'est pas encore un outil de l'interface — la Forge vit à côté du kit — mais
c'est ce qui ouvre la suite : mouvement, lumière et son à cent hertz, dans le
format que le robot considère comme le sien. Détail dans
`docs/VERIF_MACHINE_20260902_lecture_action.md`, et dans les deux publications
FR et EN.

**La Boîte noire — les douze flux du robot, enregistrés et rejouables.** Le robot
pousse son état sur un seul canal temps réel : humeur, charge des moteurs,
batterie, comportement, réseau, vision… Un nouvel onglet les note au vol dans un
fichier daté, et sait les **rejouer** ensuite, avec une table de montage : une
bande par flux, un point d'entrée, un point de sortie, la vitesse, et
« enregistrer la coupe » qui écrit un **nouveau** fichier — l'original ne se
réécrit jamais.

> **Le rejeu ne parle jamais au robot.** Il réémet vers le navigateur des trames
> déjà écrites, marquées comme telles, et un bandeau orange le dit tant qu'il
> tourne : ce qui s'affiche alors dans les autres onglets est un souvenir, pas
> l'instant présent. Aucune route de la Boîte noire ne commande quoi que ce soit.

À quoi ça sert, concrètement : revoir au ralenti la seconde où le robot a
trébuché ; comparer deux réglages sur la même séquence ; mesurer une cadence
réelle plutôt que de la supposer ; et fournir la matière des analyses hors ligne
— le premier outil qui s'en sert, `analyse_squelette.py`, répond à la question
« ce squelette est-il assez stable pour piloter une posture ? ».

Le format est du JSON par lignes, une ligne par événement, dans le dossier
`enregistrements/` du kit. Il se lit avec n'importe quoi.

**L'orgue à 18 LED — le son fait la lumière.** Douze LED de tête et six de corps
réagissent à la musique ou au micro, en trois modes : spectre sur dix-huit
bandes, graves au dos et aigus aux oreilles, ou VU-mètre. L'éditeur officiel du
constructeur n'adresse que deux LED de tête sur douze ; la cartographie des
douze mini-LED d'oreilles a été relevée sur le robot, et l'API interne de
l'agent embarqué la confirme.

> **Le son est analysé dans le navigateur** : rien de ce que capte le micro ne
> quitte la machine, seules dix-huit couleurs partent vers le robot. Le canal
> dédié n'accepte que des couleurs — **aucun moteur n'est joignable par là** —
> et le helper écrête à 40 images par seconde. À la fermeture, les LED
> reviennent à la couleur d'origine du constructeur.

Un détail que seule une cartographie mesurée permet : l'oreille gauche est
câblée à l'envers de la droite. La case « oreilles symétriques » écrit donc le
miroir, pour que les deux montrent la même chose. Et un bouton « essai sans
son » balaie les dix-huit LED une par une — de quoi vérifier le câblage en dix
secondes.

> Le micro n'est accordé par le navigateur que sur une adresse sûre : il
> fonctionne sur `127.0.0.1`, pas depuis le téléphone en http. Un fichier audio,
> lui, marche partout.

**Les huit pages autonomes parlent enfin anglais.** L'interface principale était
bilingue depuis longtemps ; Déambulation, Enchaînements, Vie du robot, Yeux,
Perception et la page « Tous les outils » étaient restées en français seul — et
la Boîte noire et l'orgue à LED sont nés bilingues. Un
bouton **EN / FR** apparaît en haut à droite de chacune, et la langue suit celle
choisie dans l'interface principale — c'est la même clé. Le changement se
propage d'un onglet à l'autre, cadres compris.

> Le français reste écrit dans le HTML et sert de **repli** : si une traduction
> manque, la phrase française s'affiche telle quelle plutôt que de disparaître.
> Une traduction oubliée doit se voir.

**Deux outils manquaient dans la page « Tous les outils »** : Yeux et
Perception. Ils y sont, et avec la Boîte noire et l'orgue à LED décrits
ci-dessus, la page compte désormais sept onglets.

**Un onglet « Perception » : ce que le robot voit, en direct.** Une vignette par
classe détectée — corps, têtes, visages, mains — alimentée par le canal temps
réel du robot, celui-là même qui trace les suivis sur la page Pilotage. Les
vignettes restent **toujours affichées** : à zéro quand le flux tourne et que
rien n'est vu, au tiret quand le flux est arrêté, car alors on ne sait pas et un
zéro serait une affirmation. Ce n'est pas une liste blanche pour autant : toute
classe inconnue rapportée par le modèle s'ajoute à la suite, signalée comme
nouvelle. Un interrupteur lance et arrête la détection, et son libellé suit
l'état **réel** renvoyé par le robot, jamais le fait qu'on ait cliqué. La page
lit aussi, à la demande, la mémoire de travail du robot — les faits perçus avec
leur date de dernier changement.

**Un piège du firmware, neutralisé.** La route de détection des visages du robot
répond `503 Service Unavailable` quand elle ne voit **personne**, et `200` dès
qu'un visage entre dans le champ. Ce n'est pas une panne : c'est un résultat vide
mal codé, et sa route sœur pour les gestes répond `200 count: 0` correctement
dans la même situation. Le kit traduit ce 503 en « aucun visage » — sans quoi un
outil honnête grise une fonction qui marche. Vérifié le 02/09/2026 par une
expérience en trois phases : 503 sans personne, `count: 1` dès qu'on se place
devant, cinq et huit relevés sans exception.

**Gestes maison — la classification que le firmware n'a pas livrée.** Les notes
de version 2.5.5 annonçaient les gestes ; la route `/vision/gestures` du robot
répond vide. Le kit fait donc la reconnaissance lui-même, dans l'onglet
*Perception*, à partir de la **trajectoire du cadre de la main** relevée à
31 images par seconde sur le canal temps réel. Quatre gestes : **coucou**
(oscillation horizontale), **main levée** (haute et tenue), **balayage**
(traversée franche et sans retour), **main qui approche** (le cadre grossit).

> **Ce que le kit ne promet pas.** Le squelette du robot s'arrête aux poignets :
> pas de pouce levé, pas de doigts. Et les détections ne portent **aucun
> identifiant de suivi** — vérifié le 02/09, elles n'ont que `class_id`,
> `class_name`, `confidence` et `rect`. Le kit suit donc **une seule main**, par
> continuité de position ; à deux personnes dans le champ, les gestes deviennent
> douteux. C'est écrit dans la page, sous les vignettes.

Au passage, une classe non documentée : le modèle rapporte bien `hand`
(`class_id` 3), là où la documentation ne mentionne que `body`, `head` et
`face`.

**Le pont ROS — de treize secondes à un demi-tour de main.** Chaque commande
passant par ROS coûtait **13 secondes**, mesurées sur le robot. Ce n'était ni le
robot ni le réseau : `ros2 service call` lance un processus Python complet qui
refait la découverte DDS à chaque appel, pour oublier aussitôt ce qu'il a
trouvé. Un client gardé en vie répond, lui, en **5 millisecondes**.

D'où **`pont_ros.py`**, un petit serveur à déposer sur le robot, qui garde ses
clients ROS vivants et répond en HTTP. Mesuré de bout en bout depuis le
navigateur :

| | avant | avec le pont |
|---|---|---|
| ajuster l'humeur | 13 000 ms | **300 – 480 ms** |
| afficher une animation | ~13 000 ms | **680 ms** |
| rendre l'écran au robot | ~13 000 ms | **760 ms** |

**Le kit n'exige pas le pont.** S'il n'est pas lancé, tout continue par SSH,
plus lentement, et l'interface le dit avec la marche à suivre. Chaque réponse
porte sa `voie` : `pont` ou `ssh`.

> **Sécurité.** Le pont écoute sans authentification, comme `deambulation.py`.
> Il n'accepte que **sept services nommés**, avec leurs champs déclarés — un
> champ inconnu est refusé. **Aucun service de mouvement n'y figure** : il ne
> peut ni faire marcher le robot, ni jouer un son. Réseau de confiance
> uniquement, et on l'arrête quand on n'en a plus besoin.

**Un gel corrigé, plus ancien que la fonction qui l'a révélé.** Toutes les
routes qui passent par SSH — le visage, le suivi, et maintenant l'humeur —
appelaient le sous-processus **directement dans la boucle d'événements**. Le
helper se figeait donc entièrement pendant l'aller-retour, jusqu'à 25 secondes :
plus de relais WebSocket, plus d'états poussés, interface bloquée. Le défaut
existait depuis la v2.9.0 ; les boutons d'humeur, qu'on clique plusieurs fois de
suite, l'ont rendu évident. Le SSH part désormais dans un fil séparé — mesuré :
la boucle passe de **0 à 20 battements** pendant deux secondes de SSH. Les
boutons se désarment aussi pendant l'appel, pour que trois clics impatients
n'empilent pas trois connexions.

**Le pont d'humeur — le robot devient réglable.** Le modèle émotionnel du
Sirius est adressable de l'extérieur : vérifié sur la machine le 02/09, une
écriture de plaisir ou d'éveil est acceptée, appliquée au delta près, et **l'état
symbolique du robot bascule tout seul** — nous l'avons vu passer de `calm` à
`sad` puis à `curled_up`. L'onglet *Vie du robot* permet d'agir sur le plaisir,
l'éveil et la satiété, et de **rendre l'humeur relevée à la connexion**.

Le kit passe par `/character/adjust`, la porte que le firmware désigne lui-même
comme sa source d'autorité, et qui **borne chaque appel à 50 en le disant**. Le
kit ne borne rien de son côté : il rapporte ce que le robot répond. C'est plus
sûr — le jour où le constructeur changera sa borne, l'outil suivra sans rien
inventer. Détails et preuves : `docs/VERIF_MACHINE_20260902_humeur.md`.

**« Plateau » — le mode scène.** Toute séance sérieuse commence par les mêmes
gestes : mettre le comportement autonome en pause, couper les actions
aléatoires, le dialogue et le mot de réveil, allumer la détection. L'onglet
*Vie du robot* les applique désormais d'un seul bouton — et **restitue l'état
d'avant** quand tu en sors.

C'est la partie qui compte : un outil qui change l'état du robot doit savoir le
lui rendre. Le kit **capture avant de toucher à quoi que ce soit**, affiche ce
qu'il rendra, et — s'il ignorait la valeur d'un réglage parce que le robot ne
l'avait jamais annoncée — **le dit** au lieu de le remettre arbitrairement à
« coupé ». La posture de référence n'est pas incluse par défaut : elle fait
bouger le robot, et une bascule d'interface ne doit pas surprendre celui qui la
clique. Elle se coche explicitement.

**Une table de disponibilité réelle, dans l'outil.** L'onglet *Vie du robot*
gagne une carte **« Ce qui répond vraiment »** : un bouton éprouve les routes de
lecture du robot une par une et affiche, pour chacune, son code, son temps de
réponse et un verdict — *répond*, *répond à vide*, *en erreur*, *muette*. Que des
lectures : aucun moteur, aucun son.

> Trois routes sont **écartées d'office** et affichées comme telles :
> `/ota/check` contacterait le serveur du constructeur, `/network/scan`
> déclencherait un balayage Wi-Fi, `/action-file/download` téléchargerait un
> fichier. Une sonde de diagnostic ne doit pas avoir d'effet hors du robot.

Le verdict décrit la **santé de la route**, pas le contenu : un `503` sur une
route de vision veut dire « rien à voir en ce moment », il compte donc comme
*répond*, avec la mention en clair. C'est tout l'intérêt — ne jamais compter
comme panne une fonction qui marche.

**Le relevé qui a motivé tout ça.** Les 51 routes de lecture ont été
éprouvées une à une : 41 répondent, 3 répondent à vide, 4 échouent — alors que la
carte des capacités du constructeur les déclare **toutes** prêtes, son champ
`availability` n'étant jamais renseigné. Détail, preuves et causes dans
`docs/VERIF_MACHINE_20260902_disponibilite_reelle.md`. Deux défauts francs y sont
signalés : deux routes d'enregistrement audio renvoient la même réponse, et son
drapeau `is_recording` contredit son propre message.

> Sans robot connecté, l'onglet Perception affiche les vignettes au tiret et le
> bouton désactivé : c'est le comportement attendu, pas une panne.

## Nouveautés de la v2.9.1

**L'onglet Yeux était introuvable.** Sa page existait, sa route aussi, son
libellé bilingue également — mais l'entrée avait disparu de la barre de
navigation, vraisemblablement retirée à l'époque où l'on avait conclu que les
yeux n'étaient pas pilotables. La nouvelle section « Visage — animations » de la
v2.9.0 était donc livrée dans une page que rien ne permettait d'atteindre.
L'onglet est rétabli, en huitième position, après Déambulation.

> Le fichier d'interface porte une **empreinte de contenu** dans son nom : il est
> renommé à chaque changement, ce qui casse proprement le cache du navigateur.
> En cas de doute, **Ctrl+F5** reste sans effet de bord.

## Nouveautés de la v2.9.0

Version issue d'une campagne de mesure sur le robot les 31 août et 1er septembre
2026 (firmware **2.5.5**). Deux corrections importantes, deux ajouts vérifiés.

**Le capteur de distance est désactivé par le firmware — la Déambulation est
suspendue.** Sur firmware 2.5.5, le pilote bas niveau coupe l'évitement ToF à
chaque démarrage (`setAvoidOff`, `mode=OFF`) : la route réseau répond, mais les
seize canaux sont invalides, y compris les registres bruts. La comparaison avec
la sauvegarde OTA du firmware précédent, conservée sur le robot, montre que
cette fonction **n'existait pas** avant et a été introduite par la mise à jour.
Aucun moyen de la rallumer n'existe dans ce firmware.
→ L'onglet Déambulation **interroge maintenant le robot au chargement** et
affiche un bandeau daté si le capteur est muet ; le bouton « Démarrer » est
désactivé. La fonction n'est **pas périmée** : elle remarcherait telle quelle si
le capteur revenait. Rien n'a été retiré du kit.

**Les yeux : une porte qui marche.** Notre résultat négatif de juillet portait
sur le canal UDP et **reste vrai**. Mais l'écran joue un **GIF** ou un **Lottie**
arbitraire, par les services ROS `play_gif` et `play_lottie`, avec chemin absolu,
position, taille, boucle infinie et masquage du calque des yeux. Essai réussi le
01/09/2026.
→ Nouvelle section **« Visage — animations »** dans l'onglet Yeux : liste les
animations présentes sur le robot, en joue une, et rend l'écran. Écran de
**240 × 284**. Passe par SSH, comme le suivi de la main.

**Nouvelles routes du helper** : `GET /api/tof` (grille et verdict de
disponibilité), `GET /api/visage/animations`, `POST /api/visage/jouer`,
`POST /api/visage/stop`.

**Un piège à connaître** : `POST /api/v1/behavior/pause` **sans champ `paused`
valide met le robot en pause** — une clé inconnue est ignorée et la valeur par
défaut est `true`. Rencontré en séance.

**Confirmation** : les **12 LED de tête + 6 de dos** que ce kit adresse depuis la
v2.8.5 sont confirmées par la documentation interne du constructeur, alors que
son éditeur public n'en pilote que 2 + 6.

## Nouveautés de la v2.8.7

- **Suivi de la main — natif.** Le robot suit ta main avec sa propre cinématique
  (fluide, à bord, sans latence). Deux interrupteurs dans l'onglet **Vision** :
  *Suivi du visage* et *Suivi de la main*, sous le maître **Détection**. La main
  est prioritaire ; quand elle disparaît, repli automatique sur le visage.
- **Comment.** Le nœud natif `face_tracker` gère visage ET main (commande
  `follow_hand` sur `/face_tracker/control`). Le kit pilote ce mode via un petit
  nœud ROS persistant tenu à bord par une connexion SSH — bascules instantanées,
  aucun service permanent installé sur le robot.
- **Prérequis : une clé SSH sans mot de passe** du PC vers le robot (voir
  `README_suivi_cible.md`). Un script en ligne de commande `suivi_cible.ps1` est
  fourni pour les bidouilleurs (`.\suivi_cible.ps1 hand` / `face`).
- **Correction de texte.** L'ancien avertissement erroné « commande non éprouvée,
  le nœud face_tracker ne tourne pas » est retiré partout : ce nœud tourne et
  fonctionne (vérifié sur firmware 2.5.5).

## Nouveautés de la v2.8.6

- **Température CPU / système enfin affichée.** La pastille de la barre du haut
  montrait les sondes moteurs, muettes sur ce firmware (« — ») ; elle affiche
  désormais la **température réelle du processeur** (~57 °C), lue en direct sur le
  WebSocket du robot. L'onglet Système, qui la déclarait à tort « non disponible »,
  la fournit aussi. (Correction de fond : cette valeur EST publiée par le robot,
  on la cherchait au mauvais endroit.)
- **Suivi de visage confirmé, indépendant de la Détection** : les textes et la
  doc ne disent plus « non éprouvé » — le suivi tourne à bord et marche même
  Détection coupée.
- **Compatibilité firmware 2.5.5 vérifiée.** Après mise à jour du robot en 2.5.5,
  le pilotage, les LED (UDP 8768), l'API et les commandes réseau répondent comme
  avant : aucune régression côté kit.

## Nouveautés de la v2.8.5

- **LED — pilotage mini-LED par mini-LED.** Les deux oreilles s'affichent en
  cercles (6 points chacune, 1 = midi, sens horaire) et se pilotent LED par LED,
  comme les 6 LED de dos ; un mode **Identifier** allume une diode à la fois. Les
  4 voyants des jonctions/queue ne sont pas colorables : ce sont les témoins de
  batterie (relevé du manuel officiel). Le helper passe de 2 à 12 canaux de tête.
- **Plan Humeur corrigé.** Valence / éveil / satiété sont lus sur l'échelle 0–100
  du robot : le curseur reflète enfin l'état réel (couché = calme, en bas) au lieu
  de rester bloqué en haut.
- **Vie du robot réorganisée** : Volume audio et Écran de la tête remontés,
  Interactions récentes et Dialogue IA regroupés au-dessus de la charge moteurs.
- **Interface principale** : bouton **Reset** dans la barre du haut, et
  **Recovery** (affiché **Relever** en français) corrigé — il déclenche la vraie
  mécanique de relevage après chute (`/api/recovery`), distincte de la remise debout.
- **Déambulation** : un bandeau en tête de page rappelle que rien ne fonctionne
  sans le service embarqué (à lancer en SSH / par `deambulation_robot.bat`), avec
  lien vers le wiki ; et **anticipation du vide renforcée** (nœud v16) — arrêt
  immédiat dès qu'un vide est suspecté, et détection d'un bord franc sur une seule
  zone pour rattraper les approches en diagonale. ⚠ Réduit le risque, ne rend pas
  la table sûre : reste à portée de main.
- **README anglais** ajouté à côté du LISEZMOI.

## Nouveautés de la v2.8.4

**Les nouveaux outils sont des onglets de l'interface principale** — plus rien
à ouvrir à part. Ordre du menu : Dashboard · Système · Vie du robot · Actions ·
Enchaînements · Pilotage · Déambulation.

- **Vie du robot** — tableau de bord : humeur du robot (plaisir, éveil,
  satiété, fatigue), **volume audio**, **LED** (2 à la tête, 6 sur le corps),
  **écran de la tête** (message texte et animations de sa bibliothèque),
  batterie, réseau, charge des 14 moteurs, interactions tactiles, journaux,
  réinitialisation de la mémoire du dialogue IA.
- **Enchaînements** — éditeur « Play Blocks » : animations, groupes à tirage
  aléatoire, pauses et blocs d'errance mis bout à bout, en boucle ou non ;
  sauvegarde sur le PC, export/import JSON.
- **Déambulation** — refondue en trois colonnes (voir / mesurer / agir), avec
  **marche pas-à-pas** (déplacements bornés en foulées), bouton **Réveil /
  Debout** et caméra à la demande.
- **`deambulation_robot.bat`** — dépose le nœud sur le robot et lance son
  service avec le bon environnement ROS, en un double-clic.
- Correctifs : fin du biais gauche à l'évitement, recul sur détection de vide
  désormais borné, bouton « Recentrer » de la tête qui commande réellement le
  robot, et suppression d'une interrogation en boucle qui saturait le pont.

⚠️ **L'interface (`ui/`) est un build patché à la main** pour ajouter ces
onglets et deux correctifs. Un futur rebuild du frontend depuis les sources
écraserait ces modifications : il faudra les réappliquer.


Cette version ajoute plusieurs modules, tous reliés par une **navigation commune**
en haut de chaque page. Point d'entrée : **`/accueil`** (ouvre depuis n'importe
quelle page via le menu « Accueil »).

- **Accueil** (`/accueil`) — un hub avec une tuile par module.
- **Enchaînements** (`/enchainements`) — éditeur « Play Blocks » : on place des
  animations, des groupes (tirage aléatoire), des pauses et des blocs
  « auto-wander » les uns après les autres, puis on lance le cycle (en boucle ou
  arrêt en fin de cycle). Les enchaînements se sauvegardent sur le PC (via le
  helper) avec repli navigateur et export/import JSON.
- **Yeux et visage** (`/yeux`) — affiche un GIF ou un Lottie sur l'écran du robot,
  et fabrique vos propres regards. Écran seulement — aucun moteur, aucun son.
- **Vie & Système** (`/tableau`) — tableau de bord : humeur (valence/éveil/
  satiété/fatigue), **volume audio**, batterie, réseau, charge par moteur (14),
  interactions tactiles, journaux, réinitialisation de la mémoire du dialogue.
- **Déambulation** — deux ajouts : bouton **Réveil / Debout** (réveille et fige
  le robot debout : mode sol + autonome en pause + redressement tenu — utile au
  premier démarrage), et **marche pas-à-pas** (déplacements bornés en foulées).
- **Volume audio** — réglable de 0 à 100 (paramètre `audio_volume` du nœud
  `wmix_audio_player_node`, commande vérifiée sur l'interface officielle).
- Correctifs du nœud de déambulation (v15) : fin du biais gauche à l'évitement,
  recul déclenché par un vide désormais borné, et animation optionnelle jouée à
  l'approche d'un obstacle avant le recul.

## En cas de souci

**« Impossible de joindre le robot »** — vérifie l'IP, et que robot et PC sont
sur le même réseau.

**Le navigateur ne s'ouvre pas** — va sur http://127.0.0.1:8787

**« Python introuvable »** — installe Python en cochant « Add Python to PATH ».

**Il bouge les pattes mais n'avance pas** — deux causes possibles :
il est en mode **Bureau** (bascule sur **Sol** dans Modes & comportement),
ou la vitesse demandée est trop faible. Monte le curseur de vitesse : à
0,24 m/s le robot marche à pleine amplitude.

**Il ne réagit pas du tout** — soit il dort (joue une action pour le réveiller),
soit le **mode autonome** est actif et annule tes commandes (coupe-le dans
Modes & comportement).

**Voir ce qui se passe** — l'API du helper est documentée et testable sur
http://127.0.0.1:8787/docs
