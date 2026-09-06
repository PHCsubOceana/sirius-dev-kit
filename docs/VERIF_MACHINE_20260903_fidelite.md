# Le robot suit la courbe qu'on lui écrit — mesuré, pas jugé à l'œil

*3 septembre 2026. Une action de 17,23 s écrite par La Leçon d'après une
séance de Boîte noire, jouée par le lecteur natif du robot, la centrale
inertielle lue pendant la lecture. Firmware 2.5.5, robot au sol, mode Plateau.*

> **Le résultat.** La corrélation entre la courbe **écrite dans le `.avi`** et
> l'orientation **mesurée sur la centrale** vaut **+0,910 en roulis** et
> **+0,867 en tangage**, contre **+0,046** pour le témoin de non-relation. Le
> corps a suivi. C'est la première mesure de fidélité du projet : jusqu'ici on
> savait que l'action était *jouée*, pas qu'elle était *suivie*.
>
> ⚠️ **CORRIGÉ LE MÊME SOIR, ET DANS L'AUTRE SENS QUE PRÉVU.** Cette note
> annonçait d'abord un désaccord de signe entre le fichier d'action et
> `attitude_control`. L'essai en aveugle qui devait le trancher a été fait
> (§5) : **il n'y a aucun désaccord.** Les deux chemins portent la même
> convention, et `forge/lecon.py` n'avait rien à changer.
>
> Ce que l'essai a trouvé à la place semblait plus gênant : **les axes de la
> centrale ne sont pas alignés sur ceux du fichier.**
>
> ⚠️⚠️ **CE RÉSULTAT-LÀ EST FAUX, ET IL EST MAINTENANT EXPLIQUÉ — §5 ter.**
> Il n'y a **aucun mélange d'axes**. Le roulis et le tangage tirés du
> **quaternion** tournent d'une séance à l'autre, parce que le lacet dérive
> librement — pas de magnétomètre — et que cette dérive entre dans la
> décomposition d'Euler. Lue sur la **gravité**, qui ne connaît pas le lacet,
> la réponse est propre : **moins de 3 % hors axe en roulis, 5 % en tangage.**
>
> Le §4 mesurait donc bien ce qu'il annonçait, à ceci près qu'il lisait
> l'orientation par le quaternion : **son attribution axe par axe est à
> refaire sur un relevé pris à la gravité**, pas à abandonner.

---

## 1. Pourquoi l'œil ne pouvait pas répondre

L'essai précédent avait établi que le robot **joue** notre action : le lecteur
annonce notre fichier, l'empreinte est identique du PC à la bibliothèque. Mais
regarder un robot bouger ne dit rien de la fidélité du geste — l'œil voit du
mouvement et veut y lire une ressemblance.

Le relevé de la même soirée le montre crûment. L'observateur a rapporté
« oscille haut bas rapide, oscille encore », alors que **le fichier contient
surtout des penchements latéraux lents**. Deux raisons, et aucune n'est un
défaut du lecteur :

- **0,13 rad de roulis, c'est 7,5°**, juste sous le seuil de perception mesuré
  le 02/09 — imperceptible à 0,10, net à 0,20 ;
- **l'œil voit la vitesse, pas l'amplitude.** Un bond de tangage de 0,095 rad en
  une demi-seconde saute aux yeux ; un penchement de même ampleur étalé sur
  trois secondes passe inaperçu.

Ici, les deux termes sont connus et aucun n'est un avis : la courbe écrite est
dans le conteneur, image par image, et la courbe suivie se lit sur
`/api/v1/sensor/imu`. Il ne reste pas une ressemblance à juger mais un
coefficient, une pente et un décalage à mesurer.

---

## 2. Les contrôles, faits avant de regarder le résultat

| contrôle | attendu | mesuré |
|---|---|---|
| âge de la donnée IMU | quelques ms | **médian 2 ms, maxi 9** |
| norme de l'accélération | 9,81 m/s² | **médiane 9,72** |
| échantillons hors pesanteur | moins de 15 % | **29 sur 200, soit 14,5 %** |
| ligne de base au repos | non nulle | roulis −0,0015, tangage **+0,0605** rad |
| cadence de lecture | ~9/s | **10,5 par seconde** |
| témoin machine | notre fichier | le lecteur a annoncé `s360_lecon.avi` |

Deux remarques sur ce tableau.

**La ligne de base n'est pas zéro et n'a pas été supposée telle.** Trois secondes
de relevé au repos, robot immobile, avant de jouer : 0,0605 rad de tangage, soit
3,5°. C'est la ligne de base connue depuis le 03/09, et elle est soustraite.

**Le contrôle de quasi-statique passe de justesse.** 14,5 % des échantillons
sortent de la pesanteur à ±0,5 m/s², pour un seuil de refus fixé d'avance à
15 %. C'est la réserve la plus sérieuse de cette note : sur une action plus vive,
ce contrôle échouerait, et l'inclinaison déduite deviendrait douteuse.

---

## 3. L'alignement, cherché et non supposé

Le relevé horodate **l'envoi de la commande**, pas le premier mouvement. Le
décalage se cherche donc, entre −500 et +2000 ms, en maximisant la corrélation.

**Retenu : +190 ms.** Et voici le contrôle qui compte, parce qu'il pouvait
échouer : les deux axes ont été alignés **indépendamment**, et ils culminent au
**même décalage**.

```
  decalage   r(roulis)   r(tangage)
      +0 ms   +0.739      +0.791
    +100 ms   +0.840      +0.799
    +200 ms   +0.912      +0.860     <- maximum des DEUX axes
    +300 ms   +0.873      +0.800
    +500 ms   +0.723      +0.768
```

Deux mesures indépendantes qui désignent la même latence de deux cents
millisecondes entre la commande et le mouvement : c'est une latence physique,
pas un artefact d'ajustement.

---

## 4. Le résultat, et le témoin qui le rend lisible

| axe | amplitude écrite | amplitude mesurée | **r** | pente |
|---|---|---|---|---|
| roulis | 0,254 rad | 0,210 | **+0,910** | 0,788 |
| tangage | 0,247 rad | 0,230 | **+0,867** | 0,804 |
| *témoin de non-relation* | | | **+0,046** | |

**Le témoin est la même courbe écrite, lue à l'envers du temps** : même forme,
même distribution, aucun lien causal possible. Une corrélation ne se lit pas
dans l'absolu, elle se lit contre ce chiffre-là. 0,91 contre 0,046, ce n'est pas
une nuance.

### ★ Les deux axes sont-ils une seule mesure déguisée ?

C'est la question qui pouvait tout renverser : si la courbe écrite faisait bouger
roulis et tangage ensemble, ou si la centrale mélangeait ses axes, les deux
corrélations n'en feraient qu'une, et le résultat en tangage ne vaudrait rien.

```
Les deux axes ECRITS sont-ils independants ?    r = -0.101
Les deux axes MESURES sont-ils independants ?   r = -0.173

                 roulis IMU   tangage IMU
   roulis ecrit    +0.910       -0.524
   tangage ecrit   +0.271       +0.867
```

**La diagonale domine largement.** Les deux résultats sont indépendants. Le
terme croisé « roulis écrit contre tangage IMU » à −0,524 n'est pas nul et
mérite d'être noté — un penchement latéral se lit partiellement en tangage, ce
qui est attendu d'une décomposition d'Euler à roulis non négligeable — mais il
ne porte pas la diagonale.

### La pente

Autour de **0,80** sur les deux axes : le corps atteint quatre cinquièmes de ce
qui est demandé. Cohérent avec le gain de **0,92** mesuré le 03/09 par
`attitude_control` sur des consignes tenues, et l'écart s'explique sans mystère —
ici la consigne change à 100 Hz et les servos n'ont pas le temps de s'établir.

---

## 5. ⚠️ L'essai en aveugle : pas de désaccord, mais un repère qui n'est pas le nôtre

Le protocole est celui qui a déjà tranché deux fois : quatre actions témoins de
4 s, un seul axe bougé par action, **ordre tiré au hasard**, une seule question
sans détour, posée dans le repère de l'observateur — et la centrale lue dans le
même essai, journalisée avec la réponse.

### Ce que l'œil a répondu

| fichier joué | question | réponse | d(tangage) IMU |
|---|---|---|---|
| tangage **+0,20** | museau monté ou descendu ? | **DESCENDU** | **−0,147** |
| tangage **−0,20** | museau monté ou descendu ? | **MONTÉ** | **+0,092** |

**Un tangage positif dans le fichier fait descendre le museau.** C'est
exactement ce que fait une consigne `attitude_control` positive, établi en
aveugle le 03/09. **Les deux chemins partagent la même convention**, la centrale
compte bien un tangage négatif quand le museau descend, et **`forge/lecon.py`
n'avait rien à corriger** — pour la troisième fois de la semaine.

Le désaccord annoncé par le §4 n'existait pas. Il venait de la lecture, pas de
la machine.

### ★ Et ce que l'essai a trouvé sans le chercher

Chaque témoin ne bouge **qu'un seul axe** dans le fichier. La centrale, elle,
répond sur les deux.

```
Reponse de l'IMU a 0,20 rad ecrits sur UN SEUL axe
(moyenne antisymetrique des deux sens : toute derive commune s'annule)

  axe ecrit    d(roulis IMU)  d(tangage IMU)   norme   direction
  roulis         -0.0948       -0.1011        0.139   -133 deg
  tangage        +0.1476       -0.1196        0.190    -39 deg

  produit scalaire des deux reponses : -0.0019   ->  94 deg entre elles
```

Deux choses, et la seconde est ce qui rend la première utilisable.

**Les axes sont fortement mélangés.** Un fichier qui ne bouge que le tangage
fait varier le **roulis** lu de 0,148 rad — plus que le tangage lui-même. Un
fichier qui ne bouge que le roulis fait varier le **tangage** lu de 0,101 rad.

**Mais le mélange est systématique, pas du bruit.** Les deux réponses sont
**orthogonales à 94°**, et les deux sens de chaque axe se répondent
antisymétriquement. C'est une relation de repère, stable, et donc inversible.

### ★ Et l'explication a été éprouvée dans la foulée : ce n'est pas la centrale

Trois candidates au départ : la centrale montée de biais ; le robot qui répond
physiquement de biais à une consigne d'axe pur ; ou la décomposition d'Euler qui
mélange en présence d'un lacet non nul et de 4° d'inclinaison au repos.

`sondes/sonde_repere_imu.ps1` sépare la première des deux autres, et **sans
envoyer la moindre commande** : c'est une main qui incline le robot, lequel ne
fait que subir. Si une inclinaison purement en tangage se lisait déjà mélangée,
le défaut serait dans la lecture.

```
  geste             d(roulis)  d(tangage)   direction   part hors axe
  museau_haut        -0,003     +0,158      +90,9 deg        2 %   <- propre
  museau_bas         +0,212     -0,264      -51,2 deg       63 %
  vers_ta_gauche     +0,247     +0,218      +41,5 deg       66 %
  vers_ta_droite     +0,915     +0,444      +25,9 deg       44 %
```

**Une seule inclinaison sur quatre était propre, et une seule suffit.**
`museau_haut` donne **+90,9°** — du tangage pur à un degré près, **2 % hors
axe**. Les trois autres sont contaminées par le geste : `vers_ta_droite` incline
de 58°, presque sur le flanc, et `vers_ta_gauche` a sa ligne de base prise avec
‖g‖ = 10,91 au lieu de 9,81, donc pendant qu'on manipulait encore le robot.

> **Pourquoi une seule mesure suffit, et pourquoi il faut lire le MINIMUM et
> jamais la moyenne.** L'erreur de geste est **asymétrique** : une inclinaison
> imparfaite *ajoute* de la réponse hors axe, elle n'en retire jamais. Une
> lecture mélangée ne prouve donc rien — le geste l'était peut-être. Une lecture
> propre, elle, prouve que la centrale sait lire proprement. **Le meilleur essai
> majore le mélange propre à la centrale ; les autres ne majorent que la main de
> l'opérateur.** La première version du dépouillement moyennait les quatre et
> rendait « entre les deux » : elle noyait la seule mesure informative sous les
> ratées. Corrigé.

**La centrale lit juste. Hypothèse écartée.** Le mélange vu sur les fichiers ne
vient pas de la lecture : il vient de **la façon dont le robot exécute une
consigne d'axe pur** — ou de ce que les noms d'axes du fichier ne désignent pas
les axes du corps. Dans les deux cas c'est une **propriété de la machine**,
documentée nulle part, et qu'une matrice de correction masquerait au lieu de la
dire.

⚠️ Une inclinaison à la main n'est jamais parfaitement pure, et ce résultat
repose sur **un seul essai propre**. Il écarte une hypothèse ; il ne décrit pas
encore ce qui reste.

### Ce que ça fait au §4

| ce qui tient | ce qui tombe |
|---|---|
| le corps a bougé **en correspondance avec la courbe écrite** — r de 0,87 à 0,91 contre un témoin de non-relation à 0,046 | l'attribution **axe par axe** : le « r du tangage » ne mesurait pas le seul tangage |
| la **latence de 200 ms**, trouvée deux fois indépendamment | la pente de 0,80, qui mélange deux gains différents (0,95 et 0,69 selon l'axe) |
| le **témoin de non-relation** et tout le protocole | la conclusion de signe, remplacée par l'essai en aveugle ci-dessus |

Et le terme croisé de **−0,524** que le §4 avait noté sans y insister prend son
sens : ce n'était pas un résidu, c'était la trace du mélange.

### La suite, et elle a changé de nature

Puisque la lecture est juste, **il ne s'agit plus de corriger un instrument mais
de décrire un comportement.** Ce que le robot fait quand on lui demande un axe
pur est un résultat en soi, et il vaut d'être mesuré pour lui-même :

1. rejouer les témoins à deux ou trois amplitudes, pour savoir si la relation
   est **linéaire** — auquel cas une matrice 2×2 la décrit entièrement ;
2. la même chose par `attitude_control`, l'autre chemin : si le mélange y est
   identique, il est dans la mécanique ; s'il diffère, il est dans la
   correspondance entre les noms d'axes du fichier et ceux du corps ;
3. alors seulement, appliquer cette matrice dans `analyse_fidelite.py` — en la
   **nommant pour ce qu'elle est**, la réponse mesurée de la machine, et non
   une correction d'instrument.

Tant que ce n'est pas fait, la mesure de fidélité juge un ensemble et non des
axes, et il faut le dire ainsi.

---

## 5 bis. ⚠️ Le mélange d'axes est suspendu — un champ mal écrit dans mes témoins

*Écrit deux heures après le §5, après avoir voulu mesurer ce mélange
proprement.*

Les escaliers du §5 ter devaient décrire la réponse hors axe pour la ramener à
une matrice. Ils ont rendu des chiffres cohérents — réponse proportionnelle,
direction constante à 2,5° près, matrice bien conditionnée. **Et cette matrice,
appliquée au relevé de fidélité du §4, l'a rendu pire au lieu de meilleur** :
la corrélation passait de +0,91 à −0,94.

Les deux relevés ne disent pas la même chose du même geste :

```
  meme consigne de roulis, deux seances du meme soir

  fidelite  (action de La Lecon)  roll ecrit +0.125 -> roulis IMU +0.1246
                                  gain 1.00, hors axe 9 %
  escalier  (mon temoin)          roll ecrit +0.134 -> roulis IMU -0.0671
                                  gain 0.79, hors axe 78 %
```

Une matrice ajustée sur chacun des deux relevés donne **quatre coefficients de
signes opposés**. Ce n'est pas du bruit.

**La différence est dans les fichiers, et elle tient dans un champ.**

```
  lecon.py            "time": 10     la periode d'image, comme le constructeur
  temoin_tangage.py   "time": 0
  temoin_escalier.py  "time": 0
```

`forge/lecon.py` avait copié la valeur sur les actions officielles. Mes deux
générateurs de témoins, écrits le même soir, ont mis zéro — et le lecteur du
robot leur a répondu avec un gain de 0,79 et un fort mélange d'axes, là où une
action correcte donne 1,00 et presque rien hors axe.

**Ce qui tombe donc, en attendant de remesurer :**

- le « mélange d'axes » du §5 — très probablement une propriété de **mes
  fichiers** et non du robot ;
- la matrice de réponse machine, qui n'a pas été posée dans
  `analyse_fidelite.py` et ne doit pas l'être ;
- et par ricochet, la relecture du §4 : si les axes ne sont pas mélangés,
  l'attribution axe par axe du §4 redevient recevable — le relevé de fidélité
  était, lui, écrit correctement.

**Ce qui tient :** le résultat de signe du §5 se lisait **à l'œil**, sur un
mouvement franc de 0,20 rad, et l'œil ne dépend pas du champ `time`. Un tangage
positif fait descendre le museau, dans les deux chemins.

**Les deux générateurs sont corrigés** (`"time"` vaut désormais la période
d'image). Les deux mesures — signe et réponse hors axe — sont à refaire avec
les fichiers corrigés, et c'est la première chose de la reprise.

> **La leçon, et c'est la onzième.** J'ai écrit un instrument de mesure en
> copiant la forme d'un fichier sans copier une de ses valeurs, et j'ai
> ensuite attribué au robot ce que mon instrument faisait. Un témoin se
> compare à une référence connue **avant** de servir à mesurer : il aurait
> suffi de jouer un témoin et une action de La Leçon à la même consigne pour
> voir l'écart tout de suite. C'est ce qui a fini par le révéler, deux heures
> trop tard.

---

## 5 ter. ★★ Résolu : ce n'était pas les axes, c'était le lacet

*Trois heures et six relevés après le §5.*

### Ce qui a mis sur la voie

Deux relevés du même escalier, **vingt minutes d'écart, sans rien déplacer** :

```
  22h07   direction de la reponse  +165 deg   norme 0,107   gain 0,80
  22h29   direction de la reponse   -44 deg   norme 0,107   gain 0,80
```

**Même amplitude, même gain, direction pivotée de deux cent huit degrés.** Une
amplitude conservée et une direction qui tourne, ce n'est pas une machine qui
change de comportement : c'est un **repère qui tourne**.

Et le lacet, on le savait depuis le matin même, **dérive librement faute de
magnétomètre**. Je ne l'avais pas relié : cette dérive entre dans la
décomposition d'Euler et fait tourner le roulis et le tangage qu'on en tire.

### La parade était déjà écrite dans nos propres notes

La **gravité**. L'accéléromètre donne l'inclinaison dans le repère du **corps**,
et ne connaît aucun lacet. Le contrôle avait même déjà été fait le 03/09 au
matin — 7,1° par la gravité contre 7,0° par le quaternion — puis oublié.

Les trois sondes enregistrent désormais les composantes brutes de
l'accélération, et l'analyse lit l'inclinaison sur elles. Les relevés antérieurs
ne les portent pas : l'outil le **dit** au lieu de faire semblant.

### Le résultat, et il était prédit avant d'être lu

Prédiction posée avant le relevé : si l'hypothèse est bonne, la direction de la
réponse doit tomber sur **180°** en roulis et **90°** en tangage — c'est-à-dire
des axes qui ne se mélangent pas.

```
  ROULIS    direction -179,3 deg   ecart maximal 1,3 deg   hors axe < 3 %
            gain 0,77   pente -0,7731   R2 0,998
            terme croise vers le tangage : pente -0,0087, R2 0,27  -> rien

  TANGAGE   direction  +92,6 deg   ecart maximal 6,5 deg   hors axe ~ 5 %
            gain 0,94   pente +0,9439   R2 0,9997
            terme croise vers le roulis : pente -0,0251, R2 0,29  -> rien
```

**Les axes du robot sont propres.** Le « mélange » de 78 % du §5 était fait de
deux artefacts empilés : un champ `time` mal écrit dans mes témoins, et le lacet
du quaternion. Ni l'un ni l'autre n'appartient à la machine.

### Ce que le robot fait vraiment d'une consigne d'axe pur

| axe | gain | linéarité | hors axe |
|---|---|---|---|
| **tangage** | **0,94** | proportionnel, 7 % d'étalement sur ×2,7 d'amplitude | ~5 % |
| **roulis** | **0,77** | 13 % d'étalement, le gain monte avec l'amplitude | < 3 % |

Le corps atteint donc **94 % de ce qu'on lui demande en tangage** et **77 % en
roulis**, sans diaphonie mesurable. Le roulis répond moins, et moins bien aux
petites consignes — et c'est aussi l'axe dont la posture de repos dérive le plus
(0,016 rad contre 0,008). Les deux se tiennent : quelque chose freine
latéralement. C'est un fait, pas une explication.

### Ce qu'il faut faire de la mesure de fidélité

Le relevé du §4 lisait l'orientation par le quaternion. Sa **corrélation
d'ensemble** tient — le corps a bien suivi la courbe écrite, contre un témoin de
non-relation à 0,046 — mais son **attribution axe par axe** doit être refaite
sur un relevé pris à la gravité. C'est une seule lecture à recommencer, avec la
sonde déjà corrigée.

> **La leçon, et c'est la douzième.** Nous avions écrit noir sur blanc, le matin
> même, que *le lacet dérive librement*. Trois heures ont été passées à traquer
> un « mélange d'axes » qui était cette dérive, dans une note qui portait déjà la
> réserve. **Une limite connue d'un instrument doit être vérifiée dans chaque
> mesure qui s'en sert, pas seulement écrite une fois** — et ce qui a fini par
> trancher, c'est de rejouer *le même fichier* et de constater que seule la
> direction avait bougé.

---

## 5 quater. La mesure de fidélité refaite à la gravité — et tout concorde

Un dernier relevé, la même action de 17 s, la sonde corrigée.

**Un contrôle a échoué d'abord, et il avait raison.** Dix-sept lectures sur cent
trois étaient prises **en mouvement** — hors pesanteur — et elles suffisaient à
faire lire une amplitude de tangage de **0,652 rad** pour une action qui en
demande 0,246. L'inclinaison tirée de la gravité ne vaut qu'à l'arrêt, et une
action qui varie en continu n'est jamais tout à fait à l'arrêt.

**Les compter ne suffisait pas : il faut les jeter.** L'outil les écarte
désormais et dit combien. Sur les 86 lectures restantes :

| axe | amplitude écrite | mesurée | **r** | pente |
|---|---|---|---|---|
| roulis | 0,251 | **0,227** | **−0,840** | −0,89 |
| tangage | 0,244 | **0,242** | **+0,782** | +0,71 |
| *témoin de non-relation* | | | **+0,229** | |

Les amplitudes lues collent à celles écrites — 0,242 contre 0,244 en tangage.

**Et les deux expériences s'accordent enfin sur les deux axes :**

```
                       escalier (paliers tenus)   fidelite (geste continu)
  consigne roulis  +   inclinaison laterale  -    r = -0,840
  consigne tangage +   inclinaison longit.   +    r = +0,782
```

C'est la cohérence qu'on poursuivait depuis le §5. Elle n'est arrivée qu'une
fois les deux artefacts retirés — le champ `time` et le lacet du quaternion —
et les échantillons en mouvement écartés.

**Ce que la mesure de fidélité vaut, et ne vaut pas.** Son témoin de
non-relation est monté à 0,229 (contre 0,046 sur le relevé au quaternion), parce
qu'il reste trois fois moins d'échantillons. Les corrélations de 0,78 et 0,84
restent largement au-dessus, mais **l'escalier est le meilleur instrument** : il
mesure des paliers tenus, là où la centrale est fiable. La mesure de fidélité
répond à une autre question — *le corps suit-il une courbe quelconque ?* — et
elle y répond, avec moins de précision.

---

## 6. Le roulis, dont la convention n'avait jamais été établie

Les deux autres témoins la proposent, et l'observateur a répondu dans son
repère — c'est le script qui a converti, jamais lui.

| fichier joué | vu de sa place (face au robot) | soit, pour le robot |
|---|---|---|
| roulis **+0,20** | vers sa gauche à lui | **vers SA droite** |
| roulis **−0,20** | vers sa droite à lui | **vers SA gauche** |

**Un roulis positif dans le fichier penche le robot vers sa droite**, dans le
repère du robot — la convention du projet, comme un pilote.

⚠️ **Un essai par sens n'est pas une série.** Deux lectures cohérentes lèvent une
ambiguïté ; elles ne fondent pas une convention à elles seules. Et le mélange
d'axes du §5 concerne ce résultat aussi : ce que l'œil a vu est net, mais les
chiffres IMU qui l'accompagnent ne se lisent pas axe par axe.

---

## 7. Ce que ça change pour le carnet

- **La chaîne complète est mesurée, pas seulement constatée** : un humain devant
  le robot, un enregistrement de squelette, une action écrite par nous, jouée par
  le lecteur natif, et **le corps suit la courbe**.
- **F2 La Leçon** a désormais un instrument de contrôle qui ne dépend pas de
  l'œil. Toute amélioration de la conversion peut être mesurée.
- **F1 Le Miroir** hérite du même : une boucle de posture peut être jugée sur sa
  fidélité, pas sur une impression.
- **Reste à faire, dans cet ordre** : décrire la réponse hors axe du robot à une
  consigne d'axe pur — à plusieurs amplitudes, et par les deux chemins — puis
  seulement l'appliquer dans `analyse_fidelite.py` ;
  confirmer le roulis par une vraie série ; refaire cette mesure sur une action
  plus vive, pour savoir où le contrôle de quasi-statique lâche.
- **Et une leçon de méthode, la dixième** : la table croisée du §4 montrait une
  diagonale dominante, et j'en avais conclu que les axes étaient indépendants.
  Ils ne l'étaient pas. Une diagonale dominante dit que le mélange est partiel,
  pas qu'il est absent — et il suffisait d'un fichier ne bougeant qu'un axe pour
  le voir. **Un contrôle qui se contente d'un signal riche ne remplace pas un
  contrôle où l'on choisit ce qui bouge.**

---

## 8. Réserves

- **Une séance, une action, une géométrie.** Rien ici n'est une propriété du
  robot.
- **Le contrôle de quasi-statique passe à 14,5 % contre 15 % de seuil.** Sur une
  action plus rapide, ces chiffres ne vaudraient plus.
- **La centrale rend dix lectures par seconde, l'action en fait cent.** Un geste
  bref passe entre deux lectures : seule l'allure générale est jugeable.
- **Le lacet n'est pas observable** sans magnétomètre, et n'est pas comparé.
- **Les axes de la centrale ne sont pas alignés sur ceux du fichier** (§5), et
  tant que cette réponse hors axe n'est pas décrite, aucun chiffre de cette note
  ne se lit axe par axe.
- Le fait que la centrale lise juste repose sur **un seul essai propre sur
  quatre**. C'est suffisant pour écarter une hypothèse — l'erreur de geste ne
  peut qu'ajouter du hors axe — mais une seconde séance plus soignée serait la
  bienvenue.
- Le résultat de signe repose sur **un essai par sens**. Il est cohérent avec
  deux séries antérieures, ce qui le rend solide ; il ne s'y substitue pas.

---

*Relevés du 03/09/2026 sur un Sirius en firmware 2.5.5. Sondes :
`sondes/essai_fidelite.ps1`, `sondes/analyse_fidelite.py`,
`sondes/essai_signe_action.ps1`, `sondes/sonde_repere_imu.ps1` et
`forge/temoin_tangage.py`. L'enregistrement de
squelette dont l'action est tirée est une **donnée corporelle** : il reste sur la
machine de son auteur, et seules les statistiques circulent. Aucun mot de passe,
aucune clé, aucune adresse. Studio 360 pour Sirius est un travail indépendant
d'explorations360, sans lien ni affiliation avec Hengbot.*
