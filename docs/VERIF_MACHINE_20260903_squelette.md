# Le squelette du robot — deux séances, et un diagnostic confirmé

*3 septembre 2026. Deux séances de Boîte noire, la même personne devant le même
robot, à vingt minutes d'intervalle. Entre les deux, une seule chose a changé :
**le point de vue.** Analyse hors ligne.*

> **Le résultat.** La première séance concluait que le squelette ne pouvait pas
> piloter une posture, et désignait un coupable précis : **la géométrie de prise
> de vue**, pas le code. La seconde séance a corrigé la prise de vue et rien
> d'autre. Les épaules sont passées de **0,23 / 0,29 à 0,91 / 0,92**, leur
> tremblement de **10 à 12,5 px à 3,6 px**, la présence de squelette de **73,9 %
> à 98,3 %**, et le suivi d'identité de trois morceaux à un seul.
>
> **Le diagnostic était juste, et il avait fait une prédiction falsifiable :**
> que les épaules devaient dépasser les chevilles. Elles les dépassent
> (0,91 contre 0,81).
>
> **F2 La Leçon peut désormais être essayée sur le vrai robot.** Le §6 dit avec
> quel seuil, et le §7 ce qui reste ouvert.
>
> ⚠️ **Deux séances, une personne, deux géométries.** Rien ici n'est une
> propriété générale de la machine.

---

## 0. Ce que disait la première séance, et ce qu'on a changé

La note précédente — remplacée par celle-ci — établissait quatre griefs :
quarante pour cent du temps sans donnée, l'identité perdue deux fois, le **haut
du corps quatre fois moins bien noté que le bas**, et un tremblement d'épaule de
douze pixels par trame. Et elle donnait l'explication : *un robot de trente
centimètres posé au sol qui regarde un humain debout voit surtout ses jambes.*

Sa prescription tenait en une ligne : **remonter le point de vue ou reculer la
personne**, puis refaire exactement le même relevé avec le même script, pour que
la comparaison soit directe.

C'est ce qui a été fait. Les deux enregistrements sont passés dans
`sondes/analyse_squelette.py`, sans modification du script entre les deux.

| | séance 1 | séance 2 |
|---|---|---|
| enregistrement | `bn_20260903_013747` | `bn_20260903_020157` |
| durée | 36,9 s | 23,1 s |
| trames de vision | 1 123 | 703 |

La seconde séance est plus courte. C'est la première réserve à poser, et elle
vaut pour tout ce qui suit : **on compare des taux et des médianes, jamais des
comptes bruts.**

---

## 1. ★ Le haut du corps a changé de camp

C'est le résultat, et c'est celui qui valide le diagnostic.

| point | séance 1 | séance 2 | |
|---|---|---|---|
| nez | 0,13 | **0,82** | ×6,3 |
| oreille G | 0,10 | **0,88** | ×8,8 |
| **épaule G** | **0,23** | **0,91** | **×4,0** |
| **épaule D** | **0,29** | **0,92** | **×3,2** |
| hanches | ~0,67 | **0,88 – 0,91** | |
| genoux | ~0,67 | **0,87 – 0,88** | |
| chevilles | **0,73 – 0,75** | 0,81 – 0,82 | ×1,1 |

Deux lectures, et la seconde est plus forte que la première.

**La lecture évidente :** tout est monté, et le haut du corps est monté
beaucoup plus que le bas.

**La lecture qui compte :** le classement s'est **inversé**. Dans la première
séance, les points les mieux vus de toute la séance étaient les chevilles.
Maintenant ce sont les épaules, et les chevilles sont devenues les moins bons du
tronc. C'est exactement ce que l'explication géométrique prédisait — un point de
vue qui cadre le torse voit mieux le torse et moins bien les pieds. **Une
explication qui prédit un renversement, et qui l'obtient, n'est plus une
hypothèse commode.**

Et le bas du corps n'a pas été sacrifié : les chevilles ont **gagné** dix
centièmes en passant au second plan. On n'a pas déplacé un problème, on a
supprimé une contrainte.

### Ce que ça confirme sur la lecture du score

La première séance disait : *le modèle rend toujours dix-neuf points ; quand il
ne voit pas, il extrapole ; c'est le score qu'il faut lire, jamais la présence.*
La seconde séance le confirme par un autre chemin. La présence est restée à
100 % des squelettes dans les deux cas — elle n'a donc **rien** mesuré. Le score,
lui, a bougé d'un facteur huit sur une oreille. **Le score suit la réalité, la
présence ne suit rien.**

---

## 2. Le cadrage, en coordonnées

Le repère fait 640 × 360. La première séance montrait la personne collée au bord
gauche et la tête hors champ par le haut.

```
              séance 1              séance 2
x parcouru    15  ->  468           217  ->  633
oreille G y   -2  ->  119           touche encore -2 par le haut
```

L'abscisse minimale passe de **15 à 217** : le côté de la personne ne touche plus
le bord gauche, elle est centrée dans le cadre. C'est le changement qui explique
tout le §1.

**Ce qui n'a pas changé :** l'ordonnée des oreilles touche encore **−2**, donc le
sommet du crâne sort toujours du cadre par le haut. Le score de l'oreille est
pourtant passé de 0,10 à 0,88 — ce qui veut dire que le modèle se passe très bien
du sommet du crâne tant qu'il a le visage et le cou. **La tête entièrement dans
le cadre n'est donc pas nécessaire.** Bon à savoir : c'est une contrainte de
cadrage en moins pour l'utilisateur.

---

## 3. Le flux est devenu régulier

```
                              séance 1        séance 2
trames de vision              1 123 / 36,9 s  703 / 23,1 s
cadence brute                 30,4 Hz         30,4 Hz
trames PORTANT un squelette   73,9 %          98,3 %
cadence utile                 22,5 Hz         29,9 Hz
écart médian entre trames     2 ms            22 ms
écart maximal                 517 ms          285 ms
trous > 100 ms                101, cumul 14,8 s   43, cumul 5,7 s
part de la séance sans donnée 40 %            25 %
```

Les 30 Hz du constructeur se confirment une seconde fois, et cette fois la
**cadence utile** les rejoint presque : 29,9 trames de squelette par seconde
contre 22,5.

Le chiffre le plus parlant est l'écart médian. À la première séance il valait
**2 ms** pour un écart moyen de 33 : les trames arrivaient en rafales serrées
séparées de silences, une distribution franchement bimodale. Il vaut maintenant
**22 ms**, beaucoup plus près de la moyenne. **Le flux ne pulse plus, il coule.**

L'explication la plus simple est que le modèle, quand il voit mal, rend ses
trames par à-coups ; quand il voit bien, il tient sa cadence. Ce n'est pas
établi — ce serait une seconde hypothèse tirée d'une seconde séance — mais c'est
cohérent avec tout le reste.

**Ce qui reste :** un quart de la séance encore sans donnée, et un trou qui peut
durer **285 ms**. C'est mieux qu'un demi-second, et surtout c'est **dans le
budget** : `forge/lecon.py` prévoit un retour au repos après 400 ms de perte de
suivi. Le pire trou de la séance passe dessous. Cette valeur de 400 ms, choisie
avant tout relevé, se trouve être la bonne — il faut le dire comme une chance
vérifiée, pas comme une prévision réussie.

---

## 4. Le suivi d'identité tient maintenant du début à la fin

```
                          séance 1              séance 2
identifiants distincts    3                     2
plus long segment         490 trames (59 %)     691 trames (100 % ou presque)
```

Une seule personne était devant le robot dans les deux cas. La première séance
lui avait attribué trois identités ; la seconde en compte deux, mais **le segment
le plus long couvre les 691 trames avec squelette** — autrement dit le second
identifiant est un accident d'une trame, pas une coupure.

Une seule trame de toute la séance a d'ailleurs porté **deux squelettes** au lieu
d'un (690 trames à un, une trame à deux). Les deux anomalies se lisent
probablement ensemble : sur une trame, le modèle a cru voir deux personnes et a
ouvert un identifiant qu'il a refermé aussitôt.

**Conséquence pour La Leçon.** L'étalonnage sur la pose neutre — largeur
d'épaules — n'a de sens que pour une identité continue. Il était intenable à 59 %
de couverture ; il est tenable sur une identité qui ne se brise pas. Le
réétalonnage sur changement d'identifiant reste nécessaire, mais il devient un
**cas de bord** au lieu d'être le régime normal.

---

## 5. Le tremblement s'est effondré

Déplacement d'un point d'une trame à la suivante, en pixels, repère 640 × 360 :

| point | médiane s1 | médiane s2 | 9ᵉ décile s1 | 9ᵉ décile s2 |
|---|---|---|---|---|
| nez | 19,9 | **3,6** | 122,3 | ~9 |
| **épaule G** | **12,5** | **3,6** | 93,0 | **~9** |
| **épaule D** | **10,0** | **3,6** | 78,1 | **~9** |
| hanches | 8,2 | **3,6** | 58,3 | |
| chevilles | 5,0 | 4,5 – 5,0 | 32,9 | |
| poignets | 12 – **64,0** | 9,0 – 10,9 | 246,0 | |

Trois choses, et la troisième est la plus importante.

**Le haut du corps a été divisé par trois à cinq.** Une épaule tremblait de
12,5 px par trame, soit 2 % de la largeur de l'image et environ **4 % de la
largeur d'un torse**. Elle tremble de 3,6 px, soit **1,2 % de la largeur du
torse**. C'est encore visible, mais ce n'est plus du même ordre.

**Les chevilles n'ont pas bougé** — elles étaient déjà bonnes, elles le restent.
Le gain est là où il manquait.

**Et le 9ᵉ décile a changé de nature.** Il valait 78 à 93 px sur les épaules : une
trame sur dix faisait sauter l'épaule d'un huitième de l'image. Il vaut environ
**9 px**. Ce n'étaient donc pas des sauts inévitables du modèle mais des
**raccrochages sur une autre hypothèse de pose** — ce que fait un modèle qui
devine. Il ne devine plus.

**Ce qui reste vrai malgré tout :** l'axe le plus rapide que le constructeur
s'autorise dans ses propres actions bouge de **0,012 rad par image**. Trois
virgule six pixels de tremblement à chaque trame, envoyés sans lissage dans une
chaîne de servos, restent une demande que la machine ne se fait jamais à
elle-même. **Le lissage reste obligatoire** — il est simplement passé de
« sévère, et on ne sait pas s'il suffira » à « normal ».

---

## 6. Le seuil de confiance, qu'on peut enfin fixer

La note précédente laissait ce point ouvert : *« le seuil reste à fixer, et il se
fixera sur le relevé suivant »*. Le relevé est là, et il sépare de lui-même.

```
ce dont La Leçon a besoin      nez 0,82   épaules 0,91 / 0,92   hanches 0,88 - 0,91
ce qu'elle peut ignorer        poignet D 0,63   point 17 0,57   point 18 0,48
                               -------------------------------------------------
                               un fossé entre 0,63 et 0,82
```

**Proposition : seuil à 0,70.** Il laisse passer tout le tronc avec de la marge
et coupe les extrémités, sans couper au milieu d'un groupe. Ce n'est pas une
valeur mesurée — c'est le milieu d'un fossé observé **une fois**, et il faudra le
revoir si une séance montre le tronc plus bas.

La règle, elle, ne dépend pas de la valeur : **tout code qui consomme ce flux
ignore un point sous le seuil au lieu de le croire.** Elle valait quand les
scores étaient mauvais, elle vaut encore maintenant qu'ils sont bons, parce que
la présence à 100 % continue de ne rien garantir.

Les **points 17 et 18** restent les plus faibles de tous, à 0,57 et 0,48, dans les
deux séances. Ce sont les seuls qui n'ont pas profité du changement de cadrage.
Deux lectures possibles — des extrémités réellement mal vues, ou des points dont
notre hypothèse de nommage est fausse — et **le relevé ne tranche pas**. Ils sont
sous le seuil dans les deux cas, donc la question peut attendre.

---

## 7. Ce que ça change pour le carnet

- **F2 La Leçon** attendait ce relevé. La réponse est **oui, on peut essayer** :
  l'entrée est propre, l'identité tient, le tremblement est dans un ordre de
  grandeur traitable par lissage, et le seuil est fixé. Ce n'est pas une garantie
  que la boucle marchera — c'est la levée de l'obstacle qui empêchait de la
  tenter. **Aucune ligne de `lecon.py` n'a eu besoin d'être touchée** : le code
  n'a jamais été en cause.
- **F1 Le Miroir**, partie tête et attitude : inchangée, elle n'avait besoin que
  de l'orientation générale. Partie **buste fidèlement suivi** : débloquée par ce
  relevé, au même titre que F2.
- **La consigne de prise de vue** devient une donnée du kit et pas une astuce :
  robot à hauteur de poitrine ou personne à deux ou trois mètres, personne
  centrée, torse entier dans le cadre. Le sommet du crâne peut sortir. Cela
  mérite une ligne dans la documentation de l'onglet Perception.
- **La Boîte noire** a fait son travail deux fois : elle a mesuré un problème,
  puis elle a mesuré sa disparition, avec le même script et sans qu'on ait à lui
  faire confiance sur parole.

---

## 8. Ce qui reste ouvert

- **Un quart de la séance sans donnée**, et des trous jusqu'à 285 ms. C'est
  compatible avec le retour au repos à 400 ms, mais une boucle de miroir doit
  toujours prévoir l'absence, pas la supposer rare.
- **Le seuil 0,70 est proposé, pas mesuré.** Il tient sur un fossé vu une fois.
- **Les points 17 et 18** restent inexpliqués.
- **Le nommage des dix-neuf points reste une hypothèse de lecture.** Le
  constructeur ne documente pas l'ordre. « épaule G » veut dire « le sixième
  point », et la correspondance n'est toujours pas établie — deux séances
  concordantes ne l'établissent pas davantage qu'une. C'est la réserve la plus
  lourde de cette note, parce que tout le §1 en dépend.
- **Le score est supposé être une confiance de détection.** Cette lecture est
  maintenant soutenue par un argument qu'elle n'avait pas : le score a bougé d'un
  facteur huit quand la visibilité a changé, et dans le sens attendu. Elle reste
  une lecture, pas une documentation.
- **Deux séances, une personne, deux géométries, deux durées différentes.** Aucun
  de ces chiffres n'est une propriété du robot.

---

*Analyse hors ligne de deux enregistrements de Boîte noire du 03/09/2026. Les
fichiers d'enregistrement sont des **données corporelles** : ils restent sur la
machine de leur auteur, ne sont ni copiés, ni transmis, ni publiés. Seules les
statistiques ci-dessus circulent. Studio 360 pour Sirius est un travail
indépendant d'explorations360, sans lien ni affiliation avec Hengbot.*
