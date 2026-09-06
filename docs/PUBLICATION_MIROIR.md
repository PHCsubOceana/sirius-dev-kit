# Apprendre un geste à un robot en se plaçant devant lui — et vérifier qu'il l'a appris

*Brouillon de publication — wiki et site. Studio 360 pour Sirius, projet
indépendant d'explorations360, sans lien ni affiliation avec Hengbot.*

---

Une publication précédente montrait que le format d'action du Hengbot Sirius se
décode, se réécrit, et que le robot joue nos fichiers sans même passer par son
compilateur. Elle se terminait sur une remarque en passant : une action
« debout » tient dans six nombres, les quatre pieds ne bougeant pas d'un
millième — *exactement la forme qu'un torse humain sait donner, mais c'est une
autre histoire.*

Voici cette histoire. Une personne se place devant le robot, bouge une
vingtaine de secondes, et le robot rejoue son geste. Pas une approximation
inspirée : **le même geste, et on peut le mesurer.**

Ce qui suit raconte aussi les erreurs. Il y en a eu beaucoup, et deux d'entre
elles ont coûté une soirée à des artefacts qui n'appartenaient pas à la machine.
Elles sont dans le texte parce qu'elles sont la partie utile.

---

## 1. Ce que le robot voit, et ce qu'il croit voir

Le Sirius rend un squelette : dix-neuf points par personne, une trentaine de
fois par seconde. Chaque point porte des coordonnées et un **score**.

Premier résultat, et il renverse l'intuition : **les dix-neuf points sont
renseignés dans cent pour cent des cas.** Aucun ne manque jamais. Ce qui ne veut
rien dire du tout — quand le modèle ne voit pas, il **extrapole**. Une présence
de 100 % mesure la politique du modèle, pas la qualité de l'observation.

*C'est le score qu'il faut lire, jamais la présence.*

Et le score dépend d'une chose qu'on n'attend pas : **la hauteur de la caméra.**

| | robot au sol | robot à hauteur de poitrine |
|---|---|---|
| épaules | 0,23 / 0,29 | **0,96 / 0,97** |
| tremblement d'une épaule | 10 – 12,5 px | **2,2 px** |
| trames portant un squelette | 73,9 % | **100 %** |
| identité de suivi | perdue deux fois | **continue** |

L'explication est géométrique et devient évidente une fois écrite : **un robot
de trente centimètres posé au sol qui regarde un humain debout voit surtout ses
jambes.** Les chevilles étaient impeccables, les épaules devinées — et les
épaules sont précisément ce dont on a besoin.

Cette explication faisait une prédiction qu'on pouvait rater : en remontant le
point de vue, les épaules devaient **dépasser** les chevilles, et pas seulement
s'améliorer avec elles. Elles les dépassent — 0,96 contre 0,90.

> **La consigne de prise de vue**, pour qui voudra refaire : robot à hauteur de
> poitrine, ou personne à deux ou trois mètres. **Torse entier, centré, sans
> toucher les bords.** Le sommet du crâne peut sortir du cadre sans dommage :
> c'est mesuré, l'oreille passe de 0,10 à 0,88 alors qu'elle touche encore le
> haut de l'image.

---

## 2. Six nombres, et trois décisions qui décident de tout

Le squelette est **plat** — deux dimensions. L'action, elle, demande six nombres
par image : trois translations et trois angles du corps, plus deux pour la tête.
Trois choix font le pont, et aucun n'est neutre.

**On compare la personne à elle-même.** Toutes les grandeurs sont rapportées à
la largeur de ses épaules, et l'écart se mesure par rapport à sa propre pose
neutre, relevée sur les premières secondes. La même inclinaison donne donc le
même chiffre à un mètre ou à trois, et pour n'importe quelle morphologie.

⚠️ **Mais pas par la largeur de l'image courante.** C'est l'erreur qui a coûté le
plus cher. La largeur d'épaules ne vaut qu'une quarantaine de pixels et tremble
de 7 %, quand la distance épaules-chevilles en fait deux cents et ne tremble que
de 2 %. Diviser par ce petit nombre bruité injectait dans l'axe de hauteur un
bruit valant **121 % de son échelle utile** : l'axe était promené d'une butée à
l'autre par le seul tremblement du squelette. Le dénominateur doit être la
largeur de la pose **neutre** — médiane de deux secondes, huit fois moins
bruitée.

> **On ne lisse pas un signal dont le bruit vaut son échelle.** On le
> renormalise, ou on laisse l'axe au repos. Augmenter le lissage n'y changeait
> rien, et c'est ce qui a mis sur la piste.

**Le tangage repose sur une hypothèse, et l'outil le dit.** Un squelette plat ne
distingue pas se pencher en avant de se pencher en arrière : les deux
raccourcissent le torse de la même façon. La convention retenue est « torse
raccourci = penché en avant », et une option la retourne. C'est une hypothèse,
pas une mesure, et elle est écrite dans le rapport que l'outil imprime.

**La vitesse est bridée à celle du constructeur.** Mesuré sur ses propres
actions, l'axe le plus rapide qu'il s'autorise bouge de **0,012 par image**.
Notre premier essai filait à **0,061** — cinq fois plus, simplement parce qu'un
geste humain rééchantillonné à cent hertz demande aux servos une vitesse que le
constructeur ne demande jamais. L'outil bride donc chaque axe au maximum relevé
chez lui, et compte les images bridées.

---

## 3. Une pose neutre qui n'était pas neutre

L'étalonnage prend la médiane des premières secondes comme référence. Si la
personne bouge encore à ce moment-là — parce qu'elle revient du clavier après
avoir lancé l'enregistrement — **tout le geste est mesuré par rapport à une pose
qui n'a jamais été tenue.**

Ça se voit à un symptôme net : l'action **démarre à 100 % de son amplitude** et
son premier mouvement est d'en sortir. Deux contrôles le disent maintenant, et
une option permet de jeter le début d'une séance. Avec trois secondes écartées,
le départ tombe à **2 %**.

> Le premier jet de ce contrôle criait au loup sur une séance parfaitement
> immobile : il mesurait le tremblement du squelette, pas le mouvement. Il a
> fallu lisser d'abord, puis l'éprouver **dans les deux sens** — silencieux sur
> l'immobile, déclenché sur le mouvement.

---

## 4. Le robot joue le fichier, et il n'a besoin de rien d'autre

L'action écrite est déposée dans la bibliothèque du robot et jouée par son
lecteur natif. **Le `.avi` seul suffit**, sans le binaire compilé qui
l'accompagne d'habitude : empreinte identique du PC jusqu'à la bibliothèque, et
le lecteur annonce notre fichier.

La courbe écrite ressemble à la chorégraphie enregistrée : immobile, penché d'un
côté, droit, penché de l'autre avec six millimètres de report du bassin,
accroupi tête basse, relevé.

**Mais l'observateur, lui, a vu autre chose.** Il a rapporté « oscille haut bas
rapide » alors que le fichier contient surtout des penchements latéraux lents de
0,13 rad — juste sous le seuil de perception mesuré par ailleurs, où 0,10
n'était pas vu et 0,20 l'était nettement.

> **L'œil voit la vitesse, pas l'amplitude.** Un bond de 0,095 rad en une
> demi-seconde saute aux yeux ; le même écart étalé sur trois secondes passe
> inaperçu. C'est précisément pour ça qu'il faut un instrument.

---

## 5. ★ Et il suit — mesuré, pas jugé à l'œil

La centrale inertielle est lue pendant la lecture, et comparée à la courbe
**écrite dans le fichier**. Les deux termes sont connus : il ne reste pas une
ressemblance à juger, mais un coefficient, une pente et un décalage à mesurer.

| axe | amplitude écrite | mesurée | **corrélation** |
|---|---|---|---|
| roulis | 0,251 rad | 0,227 | **−0,840** |
| tangage | 0,244 rad | 0,242 | **+0,782** |
| *témoin de non-relation* | | | **+0,229** |

**Le témoin est la même courbe écrite, lue à l'envers du temps** : même forme,
même distribution, aucun lien causal possible. Une corrélation ne se lit pas
dans l'absolu, elle se lit contre ce chiffre-là.

Et un contrôle interne qui pouvait échouer : les deux axes, alignés
**indépendamment**, désignent le **même décalage** entre la commande et le
mouvement — deux cents millisecondes. Deux mesures séparées qui tombent sur la
même latence, c'est une latence physique, pas un ajustement heureux.

---

## 6. Ce que le robot fait d'une consigne d'axe pur

Pour le savoir, deux actions en escalier : un seul axe bougé, trois amplitudes
dans les deux sens, chaque palier tenu près de deux secondes avec retour au
repos entre chacun.

| axe | gain | linéarité | diaphonie |
|---|---|---|---|
| **tangage** | **0,94** | proportionnel, 7 % d'étalement sur ×2,7 d'amplitude | ~5 % |
| **roulis** | **0,77** | 13 % d'étalement, le gain monte avec l'amplitude | < 3 % |

Le corps atteint donc **94 % de ce qu'on lui demande en tangage et 77 % en
roulis**, sans mélange mesurable entre les axes. Le roulis répond moins bien, et
moins bien aux petites consignes — et c'est aussi l'axe dont la posture de repos
dérive le plus. Les deux se tiennent : quelque chose freine latéralement. C'est
un fait, pas encore une explication.

---

## 7. ★ Et la mise en garde qui vaut pour quiconque lira cette centrale

`GET /api/v1/sensor/imu` rend un quaternion, une accélération et une vitesse
angulaire, avec un âge de la donnée de zéro à quelques millisecondes. C'est une
vraie centrale, étalonnée : deux dérivations indépendantes de l'inclinaison —
par la gravité et par le quaternion — tombent à un dixième de degré l'une de
l'autre.

**Et pourtant, il ne faut pas lire le roulis et le tangage sur le quaternion.**

Le même fichier, rejoué vingt minutes plus tard sans rien déplacer, a rendu la
**même amplitude** et le **même gain**, avec une **direction pivotée de deux
cent huit degrés**. Une amplitude conservée et une direction qui tourne, ce
n'est pas une machine qui change de comportement : c'est un repère qui tourne.

La cause est connue et documentée dans nos propres notes depuis le matin même :
**sans magnétomètre, le lacet dérive librement** — et cette dérive entre dans la
décomposition d'Euler, emportant le roulis et le tangage avec elle.

**La parade est l'accéléromètre.** La gravité se lit dans le repère du *corps*
et ne connaît aucun lacet. Lue ainsi, la réponse du robot est propre — c'est
elle qui donne les chiffres du §6.

Avec une limite qu'il faut dire : **l'inclinaison tirée de la gravité ne vaut
qu'à l'arrêt.** Dès que le corps accélère, l'accélération propre s'ajoute à la
pesanteur. Sur un relevé de cent trois lectures, dix-sept étaient prises en
mouvement — et elles suffisaient à faire lire une amplitude de tangage de 0,652
rad pour une action qui en demande 0,246. **Les compter ne suffit pas : il faut
les écarter.**

> **Une limite connue d'un instrument doit être vérifiée dans chaque mesure qui
> s'en sert, pas seulement écrite une fois.** Trois heures ont été passées à
> traquer un « mélange d'axes » qui était cette dérive, dans un dossier qui
> portait déjà la réserve.

---

## 8. Ce que ça ouvre, et ce que ça ne prouve pas

La chaîne complète tient : un humain devant le robot, un enregistrement de
squelette, une action écrite par nous, jouée par le lecteur natif — et le corps
qui suit la courbe, avec des chiffres pour le dire.

Ce que ça n'établit pas :

- **une séance, une personne, une géométrie.** Aucun de ces chiffres n'est une
  propriété générale de la machine ;
- **le nommage des dix-neuf points reste une hypothèse de lecture.** Le
  constructeur ne documente pas l'ordre de ses points ; « épaule gauche » veut
  dire « le sixième point », et la correspondance n'est pas établie ;
- **le sens du tangage repose sur une convention assumée**, le squelette étant
  plat ;
- **le lacet n'est pas observable** sur cette centrale, et n'est pas mesuré.

---

## Avertissements

⚠️ **Jouer une action joue toutes ses pistes, moteurs compris.** Une action
écrite d'après un humain ne s'essaie pas « pour voir » : robot au sol, dégagé, à
portée de main, arrêt d'action prêt.

⚠️ **Rester dans l'enveloppe de valeurs observée sur les actions du
constructeur** tant que les butées réelles de la machine ne sont pas connues, et
garder les quatre pieds aux coordonnées officielles.

⚠️ **Ne jamais écraser un fichier de la bibliothèque du robot.** Un nom préfixé,
et un outil qui refuse d'écrire par-dessus — en vérifiant **toutes** les
destinations avant d'en écrire une seule.

⚠️ **Un enregistrement de squelette est une donnée corporelle.** Les
enregistrements dont sont tirés tous les chiffres de cette publication n'ont
jamais quitté la machine de leur auteur : ni image, ni trajectoire, ni capture
ne circule. Seules les statistiques ci-dessus sont publiées, et les outils qui
lisent ces fichiers ne recopient jamais une trajectoire — l'action produite ne
contient aucune coordonnée de squelette.

---

*Relevés effectués sur un Sirius en firmware 2.5.5, le 3 septembre 2026. Aucun
mot de passe, aucune clé, aucun contenu de canal privé n'apparaît dans cette
publication. Studio 360 pour Sirius est un travail indépendant
d'explorations360 ; l'application officielle du robot est celle de Hengbot, et
ce projet n'émane pas d'eux.*
