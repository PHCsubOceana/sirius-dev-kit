# Le format d'action du Hengbot Sirius : décodé, réécrit — et joué

*Brouillon de publication — wiki et site. Studio 360 pour Sirius, projet
indépendant d'explorations360, sans lien ni affiliation avec Hengbot.*

---

Le Sirius danse. Il se penche, il s'assoit, il regarde autour de lui, ses
oreilles changent de couleur — et tout cela sort de fichiers que le
constructeur appelle des « actions ». Il y en a cent quatre-vingts sur la
machine. On peut les jouer par son API, on peut les lister, on peut même les
télécharger. Mais personne, à notre connaissance, n'avait publié **ce qu'il y a
dedans**.

C'est maintenant fait. Et pas seulement lu : **écrit**, puis **joué**. Le
compilateur du constructeur, celui qui tourne sur le robot, ne fait aucune
différence entre une action qui vient de chez lui et une action que nous avons
fabriquée. Et son lecteur, lui, joue la nôtre **sans même passer par ce
compilateur**.

---

## 1. Un fichier d'action est un fichier vidéo

La première surprise tient en une extension : `.avi`. Pas un format maison
déguisé, pas un conteneur propriétaire — un **RIFF/AVI standard**, celui de
1992, que n'importe quel outil vidéo ouvre sans broncher.

```
RIFF 'AVI '
  LIST hdrl
    avih                      10 000 µs/image  →  100,0 images par seconde
    LIST strl × N             N flux, tous « vids », codec Y800
      strh  strf  JUNK
  LIST INFO → ISFT            « Lavf61.7.100 »
  LIST movi                   00dc / 01dc / … entrelacés
  idx1
```

Des flux vidéo en niveaux de gris, de 172 à 700 pixels de large sur **un seul
pixel de haut**. Un lecteur vidéo affichera quelques traits gris qui clignotent.

L'astuce est là : **une « image » n'est pas une image**. C'est une ligne de
texte JSON, complétée jusqu'à une taille fixe. Le constructeur s'est servi d'un
conteneur vidéo comme d'un multiplexeur de pistes synchronisées — ce qu'un
conteneur vidéo est, après tout.

| Flux | Chunk | Taille | Contenu |
|---|---|---|---|
| 0 | `00dc` | 500 o | **Motion** — pose du corps, des pieds et de la tête |
| 1 | `01dc` | 200 o | **Led** — 2 couleurs de tête, 6 de corps |
| 2 | `02dc` | 400 o | **Ui** — les quatre calques des yeux |

### ★ Et il n'y a pas une forme, mais trois

Ce tableau décrit la forme la plus répandue, et elle n'est pas la seule. Sur le
répertoire entier — 228 actions annoncées par le robot, **103 dont le `.avi`
source existe encore** — la même lecture en donne trois :

| Forme | Fichiers | Flux |
|---|---|---|
| **quatre flux** | **56** | Motion 500 · **audio 172** · Led 200 · Ui 400 |
| trois flux | 43 | Motion 500 · Led 200 · Ui 400 |
| deux flux | 4 | Motion **700** · Ui 400, sans LED |

Trois choses en découlent, et aucune ne se voit sur un seul fichier.

**La taille d'une piste n'est pas fixe.** La piste Motion fait 500 octets dans
la plupart des actions et **700** dans celles où les pieds prennent des
coordonnées à trois décimales. C'est la place qu'il faut, arrondie au-dessus.

**Les flux n'ont pas tous la même cadence.** Dans la forme à deux flux, `strh`
déclare 100 images par seconde pour Motion et **20 pour Ui** — 250 chunks contre
50. Une action peut donc animer sa posture cinq fois plus vite que ses yeux.

**Et le numéro d'un flux ne dit pas ce qu'il contient** — ce qui nous amène au
piège de la section suivante.

Une image de la piste Motion, telle quelle :

```json
{"cmd": "Play_Keyframe", "acc": "Fastest", "speed": "Fastest", "time": 10,
 "Body": {"tran_x": -19.852, "tran_y": 0.0, "tran_z": 164.768,
          "roll": 0.0, "pitch": 0.05, "yaw": -0.0},
 "FootPoint": {"FrontLeftLeg": {"x": 80.0, "y": 70.0, "z": -0.0},
               "FrontRightLeg": {"x": 80.0, "y": -70.0, "z": 0.0},
               "BackLeftLeg": {"x": -80.0, "y": 70.0, "z": -0.0},
               "BackRightLeg": {"x": -80.0, "y": -70.0, "z": 0.0}},
 "Head": {"pitch": 0.0, "yaw": 0.0}}
```

Le `"time": 10` confirme la cadence : dix millisecondes par image, cent hertz.

### Le remplissage est fait d'espaces

Détail minuscule, et pourtant : l'octet de remplissage est **0x20, l'espace**,
pas l'octet nul. Sur les 1 656 chunks des deux actions que nous avons
disséquées — 552 images de trois pistes — sans une exception. Un décodeur qui
coupe sur `\0` récupérera une chaîne suivie de dizaines d'espaces — que
`json.loads` tolère, et que d'autres analyseurs refusent net. C'est le genre de
détail qui coûte une soirée.

---

## 2. Le piège : `00dc` ne veut pas dire « Motion »

Voici l'erreur que nous avons faite, pour que personne d'autre n'ait à la
faire.

Dans un AVI, l'identifiant d'un chunk encode **le numéro du flux**. `00dc`, ce
n'est pas « la piste Motion », c'est « le flux zéro ». Dans la forme à trois
flux, les deux coïncident, parce que les pistes sont toujours dans le même
ordre — et c'est exactement ce qui rend le piège invisible.

Il suffit de changer de forme pour qu'ils divergent. Dans la forme à deux flux,
la piste des yeux est le flux 1 : elle porte `01dc`, pas `02dc`. Un décodeur qui
lit « `01dc` donc LED » y trouvera des paupières.

Et dès qu'on écrit un conteneur partiel, l'écart devient une panne. Nous avons fabriqué un
fichier ne contenant que la piste LED, en gardant l'identifiant `01dc` « parce
que c'est la piste 1 ». Le fichier déclare **un** flux. Résultat mesuré :

```
chunks '01dc', un seul flux déclaré  →    0 paquet démultiplexé
chunks '00dc', un seul flux déclaré  →  200 paquets
```

Zéro. Et pourtant le fichier s'ouvre sans erreur, et `ffprobe` annonce même
fièrement 200 images — parce qu'il lit le nombre déclaré dans l'en-tête, pas ce
qu'il y a dans le conteneur. **Une panne parfaitement silencieuse.**

D'où la règle : numéroter les chunks par rang de flux, et reconnaître une piste
à **ses clés JSON** (`FootPoint` → Motion, `head_led` → Led, `eye_upper` → Ui),
jamais à sa position. C'est la seule méthode qui reste juste sur un fichier
partiel.

---

## 2 bis. ★ La quatrième piste : le robot chante, et c'est du RTP

Dans 56 des 103 actions, un flux de **172 octets** s'intercale en deuxième
position. Il n'est pas lisible : c'est du binaire, et c'est lui qui faisait
échouer notre décodeur sur plus de la moitié du répertoire.

Douze octets d'en-tête, cent soixante de charge utile. Relevé sur les 63
actions sonores, soit 42 332 chunks :

```
version RTP           2
type de charge        8        → G.711 A-law
SSRC                  123456789 (0x075BCD15), fixe
numéro de séquence    +1 par paquet
horodatage            +160 par paquet, sans une exception
charge utile          160 octets
```

Les quatre se vérifient l'un l'autre : c'est un **flux RTP** de parole
compressée, un paquet par image de mouvement. C'est l'événement `AUDIO_RTP` que
le fichier d'en-tête du constructeur documente sur le robot — et que nous
n'avions jamais vu dans un conteneur.

### Tout n'est pas un paquet : 483 chunks sont NULS

Attention à l'échantillon de tête : les quatre cents premiers paquets d'une
action sont tous valides, et un contrôle qui s'y arrête conclut à tort. Sur le
répertoire entier, **483 chunks sur 42 332 (1,1 %) sont entièrement nuls** —
172 octets de zéros. C'est ainsi que le
conteneur garde la piste sonore alignée sur la piste de mouvement pendant les
passages muets : un chunk par image, même quand il n'y a rien à dire. Les
ruptures de numéro de séquence qu'on croit voir sont exactement là, et **hors de
ces chunks nuls il n'y en a aucune**, sur les 63 actions.

Un piège en découle, et il est sonore : **en A-law, l'octet nul n'est pas le
silence.** `0x00` se décode en −5504, un plateau très audible. Le silence A-law,
c'est `0xD5`. Un décodeur qui recopie les chunks nuls tels quels produit un
craquement à chaque passage muet — et une composante continue mesurable, qui est
d'ailleurs comment nous l'avons vu.

### ★ Et la fréquence se déduit, sans oreille

Le type de charge 8 vaut nominalement 8 kHz. Il n'est pourtant pas besoin
d'oreille pour trancher : en RTP, l'horodatage se compte en **échantillons à la
fréquence du codec**, et il avance de 160 par paquet. Le conteneur, lui, déclare la
**cadence** du flux audio dans son `strh`. Le produit des deux est la fréquence :

```
160 échantillons/paquet × 100 paquets/s = 16 000 Hz
```

**Les 63 actions donnent 16 000 Hz, sans exception.** Et trois contrôles
indépendants tombent d'accord : le nombre de paquets égale exactement le nombre
d'images de mouvement (un paquet par image) ; la durée obtenue vaut la durée de
l'action au centième près — 42,72 s de son pour 42,72 s de mouvement sur
`ChristmasDance` — alors qu'à 8 kHz elle en ferait le double ; et le tempo
mesuré sur l'enveloppe de cette même action donne **117,6 battements par
minute**, ce qui est une danse, quand 8 kHz en ferait 58,8, ce qui est une marche
funèbre.

Le constructeur a donc mis du **16 kHz dans un type qui en annonce 8** — ce que
son propre en-tête indiquait déjà (« PCM 16 kHz mono »), et que la mesure
confirme.

Le répertoire tient donc **423 secondes de son**, et non les 847 que donnait
l'hypothèse à 8 kHz.

---

## 3. Ce que le robot embarque vraiment : le `.sact`

Le `.avi` n'est pas ce que le robot lit en production. Le constructeur le
compile en un format binaire, le **`.sact`**, dont l'en-tête source est présent
sur la machine — il le documente donc pour lui-même.

La raison est écrite dans les commentaires : à chaque image, lire un `.avi`
demande un démultiplexage, un retrait de remplissage et une analyse JSON.
L'animation d'attente, rejouée toute la nuit, **dominait le coût du fil de
lecture** — mesuré au profileur, sur la machine réelle. Le `.sact` précalcule
tout ; la lecture devient une projection mémoire et une suite d'événements.

```
[ en-tête 64 o ][ pose 160 o ][ événements × 24 o ][ zone de données ]

magic = "SACT", version 1
empreinte FNV-1a 64 du .avi source, et sa taille
six types d'événement : MOTION · LVGL_JSON · GIF · LED · AUDIO_RTP · AUDIO_PCM
```

Deux conséquences intéressantes. D'abord, une action **peut embarquer un GIF et
de l'audio** — le conteneur accepte plus que les trois pistes vidéo qu'on y
voit. Ensuite, les produits publiés n'emportent que le `.sact` : si le `.avi`
source est présent, le lecteur vérifie l'empreinte et retombe sur le chemin
lent en cas de désaccord ; s'il est absent, le `.sact` est cru sur parole.

Sur la machine que nous avons ouverte, la bibliothèque compte **180 `.avi` pour
384 `.sact`** : plus de deux cents actions n'ont plus leur source. Ce qui pose
la question qui commande tout le reste — **ce chemin lent, est-il encore
vivant ?** La réponse est au §5, et elle est oui.

Et une frontière, posée noir sur blanc par le constructeur dans son propre
en-tête :

> « Généré par `action_compiler` […] ; l'écriture à la main ou par un tiers
> n'est pas prise en charge. »

Le format est *documenté*. Il n'est pas *ouvert*. Nous le citons tel quel.

---

## 4. L'épreuve : son compilateur ne voit pas la différence

Décoder est une chose. Écrire en est une autre, et la seule qui prouve qu'on a
compris.

Nous avons donc écrit un outil qui démonte un `.avi` en trois fichiers de texte
et le remonte. Premier test, hors ligne : **les deux actions officielles
ressortent identiques octet pour octet** — 355 242 et 320 082 octets, en-tête
compris, index compris.

Puis l'épreuve réelle, sur le robot. Trois fichiers déposés dans `/tmp` :
l'action officielle telle que téléchargée, la même démontée puis remontée par
nos soins, et une action **entièrement fabriquée par nous**. Puis
`action_compiler`, le compilateur du constructeur, lancé sur les trois.

```
✅ action officielle    motion=291  led=285 (6 dédupliquées)  lvgl=291   346 Ko → 165 Ko
✅ la même, remontée    motion=291  led=285 (6 dédupliquées)  lvgl=291   346 Ko → 165 Ko
✅ action fabriquée     motion=200  led=200 (0 dédupliquée)   lvgl=200   242 Ko → 113 Ko

1 fichier, 1 compilé, 0 sauté, 0 échec — pour chacun des trois.
```

**Les deux `.sact` du témoin sont identiques.** Même taille, même empreinte de
source, même compte d'événements. Le compilateur du constructeur ne distingue
pas son conteneur du nôtre.

Et le rapport confirme au passage quatre choses que nous n'avions que déduites :

- l'empreinte de source est bien un **FNV-1a 64** — celle que nous calculions
  hors ligne tombe exactement ;
- la disposition annoncée par l'en-tête source est **juste à l'octet** : les
  événements commencent à l'offset 224, soit 64 d'en-tête plus 160 de pose ;
- la **déduplication des LED est réelle**, et se vérifie dans les deux sens :
  l'action officielle passe de 291 images à 285 événements — six images
  consécutives identiques fusionnées — tandis que notre dégradé, dont aucune
  image ne répète la précédente, donne 200 pour 200. Nous y sommes revenus plus
  tard avec un fichier fait de **trois blocs de couleur constante** : 600 images
  de LED, **3 événements**. Le même mécanisme, mesuré de 1,02 pour 1 à **200
  pour 1** ;
- le `.sact` fait bien **la moitié du volume**, comme le dit un script de
  publication du constructeur.

---

## 5. Et son lecteur les joue — sans compilation du tout

Un compilateur qui accepte notre fichier prouve que nous avons compris son
format d'entrée. Il ne prouve pas que le robot en fera quelque chose. Restait
donc la vraie question : **que fait le lecteur d'actions de notre conteneur ?**

Le témoin demande à être construit avec soin, car il se juge à l'œil. Un
balayage de teintes de deux secondes à 35 % de luminosité **se manque** pendant
qu'on surveille le corps, et un essai manqué ressemble à s'y méprendre à un
essai négatif. D'où un témoin qu'on ne peut pas rater : **six secondes, trois
blocs de deux secondes, couleurs pures et saturées.**

```
0,0 - 2,0 s   VERT      (0, 255, 0)
2,0 - 4,0 s   BLEU      (0, 0, 255)
4,0 - 6,0 s   MAGENTA   (255, 0, 255)
```

La couleur d'origine des LED est un rouge fixe, `(194, 0, 0)` : aucune des
trois n'en est proche, et aucune animation du constructeur ne produit cette
suite. La question posée n'est plus « as-tu vu quelque chose », mais **dans
quel ordre** — à quoi on ne répond pas par hasard.

Le fichier est alors déposé dans la bibliothèque du robot **seul**, sans
`.sact` à côté, l'absence vérifiée sur la machine et inscrite au journal. Puis
joué. Puis le `.sact` est compilé et posé à côté, et le **même** fichier est
rejoué.

```
.avi seul, aucun .sact   ->  vert, bleu, magenta, puis retour au rouge
.avi + .sact             ->  vert, bleu, magenta, puis retour au rouge
```

La même suite, exacte, aux deux passages. Le rouge final n'est pas une erreur :
c'est le retour à la couleur d'origine quand l'action se termine.

**Le `.sact` n'est donc pas une condition.** Le lecteur ouvre notre conteneur
RIFF/AVI, le démultiplexe, retire le remplissage d'espaces, analyse le JSON
image par image et joue ses pistes. Le chemin lent est vivant, et il accepte un
fichier qu'aucun outil du constructeur n'a touché.

C'est l'affirmation la plus forte que nous puissions faire sur ce format, et
c'est aussi la plus utile : **écrire une action native, c'est écrire un
fichier.** Pas de chaîne d'outils, pas d'étape sur le robot, pas de
compilateur. Un `.avi` bien formé, déposé, joué.

---

## 6. Une bizarrerie, et ce qu'elle raconte

`lvgl=291` : le compilateur compile la piste des yeux, et produit ses 291
événements.

Or cette piste ne sert plus. Les notes de version 2.4.8 annoncent le
« passage complet aux émotions en GIF », et depuis, le calque des quatre
paupières est orphelin : la commande qui devrait le jouer répond `success: true`
et ne journalise rien. Elle acquitte, et elle jette.

La chaîne d'outils, elle, continue de le compiler. C'est la trace d'une
migration inachevée — le genre de chose qu'on ne voit qu'en regardant les deux
bouts en même temps. Et une mise en garde : **une réponse « succès » ne prouve
rien** sur ce firmware.

---

## 7. Ce que ça ouvre

Écrire des actions natives, c'est écrire du mouvement, de la lumière et du son à
cent hertz, dans le format que le robot considère comme le sien — et, on l'a vu,
sans rien d'autre qu'un éditeur de fichiers. C'est aussi pouvoir **décompiler tout le
répertoire officiel** et lire, image par image, le
vocabulaire gestuel que le constructeur a écrit pour son animal.

Une mesure, tirée de cette lecture, mérite d'être connue de quiconque écrira une
action : dans une action « debout », **les quatre pieds ne bougent pas d'un
millième**. Toute l'animation tient dans six nombres — la translation du corps
et ses trois angles — plus deux pour la tête.

### ★ Mais « les pieds ne bougent pas » ne veut pas dire ce qu'on croit

Il serait tentant d'en conclure que le robot est « animé comme une plateforme à
pieds plantés ». Le corpus complet l'interdit, en une seule ligne :

| `forward_jump.avi` | |
|---|---|
| corps, hauteur | 117,4 → 181,3 |
| corps, avance | −45,0 → +27,6 |
| pied avant gauche | **80,0 → 80,0**, et **0,0 → 0,0** |

Le robot fait un vrai saut — il monte de 64 et avance de 72 — pendant que le
pied ne bouge pas d'un millième. Si les coordonnées étaient celles du sol, les
pieds auraient suivi. Elles sont donc **relatives au corps** : « pieds
constants » signifie *jambes rigides sous le corps*, et un saut passe le filtre
sans difficulté.

Ce qui reste vrai, et qui est l'essentiel pour qui écrit une action : une
posture debout s'obtient en gardant les coordonnées d'appui constantes et en
bornant les six nombres du corps. **La sûreté vient de ces bornes, pas des
pieds.**

---

## Avertissements

⚠️ **Jouer un `.avi` joue toutes ses pistes, moteurs compris.** Une action
écrite à la main ne s'essaie pas « pour voir » : robot au sol, dégagé, à portée
de main, arrêt d'action prêt.

⚠️ `action_compiler --verify` **n'est pas en lecture seule** : sur un `.sact`
périmé, il recompile. Et il écrit son `.sact` à côté de sa source — ne jamais le
lancer sur un fichier des dossiers officiels, sous peine d'en écraser un.

⚠️ Rester dans l'enveloppe de valeurs **observée sur les actions du
constructeur** tant que les butées réelles de la machine ne sont pas connues.

⚠️ Déposer une action dans la bibliothèque du robot, c'est écrire dans le
dossier du constructeur. **Ne jamais écraser un fichier existant** : un nom
préfixé, et un outil qui refuse d'écrire par-dessus. Nos dépôts d'essai portent
tous un préfixe `s360_` et se retirent d'une commande.

---

*Relevés effectués sur un Sirius en firmware 2.5.5, du 1er au 6 septembre 2026.
Aucun mot de passe, aucune clé, aucun contenu de canal privé n'apparaît dans
cette publication. Studio 360 pour Sirius est un travail indépendant
d'explorations360 ; l'application officielle du robot est celle de Hengbot, et
ce projet n'émane pas d'eux.*
