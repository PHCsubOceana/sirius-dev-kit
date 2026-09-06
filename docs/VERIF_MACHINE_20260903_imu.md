# La centrale inertielle — l'instrument qui manquait

*3 septembre 2026, 00h40. Robot en firmware 2.5.5, debout, au sol, sur plateau.
Lecture seule : aucun POST, aucune commande.*

> **Le résultat.** `GET /api/v1/sensor/imu` rend une **mesure réelle** de
> l'orientation du corps, vieille de zéro à trois millisecondes. Éprouvé en la
> lisant **côte à côte** avec `transform/status` pendant qu'on inclinait et
> qu'on soulevait le robot à la main : **l'IMU a suivi le corps les trois fois,
> le registre de posture ne s'est pas déplacé d'un millième.**
>
> Le seuil, la tenue et la cohabitation redeviennent mesurables en chiffres —
> **en tangage et en roulis.**
>
> ⚠️ **Convention de signe, établie le 03/09 à 01h11 et non le 00h40** : un
> tangage IMU **négatif** correspond au **museau vers le bas**. La première
> version de cette note disait l'inverse (§4). Et `forge/lecon.py` n'a **rien**
> à changer : une consigne positive penche bien le robot vers l'avant.

---

## 1. D'où vient cette note

Deux heures plus tôt, nous avions établi que `transform/status` est un registre
de consignes, et j'en avais tiré, en gras, que « rien dans cette API ne signale
qu'un robot a été soulevé, poussé ou qu'il est tombé ».

Phil a répondu, de mémoire de son robot et non d'un fichier :

> « si je le mets sur le flanc, il se relève seul »

**Un robot qui se redresse tout seul sait qu'il est tombé.** La phrase était
donc fausse, et il y avait une proprioception quelque part. Elle était sur
`/api/v1/sensor/imu`, déjà interrogée avec succès le 02/09 à 11h07 — encore une
route que nous avions lue sans la regarder.

C'est la cinquième fois de la session qu'une conclusion négative se révèle trop
large. Les quatre premières ont été démasquées par des fichiers ; celle-ci l'a
été par **quelqu'un qui connaît sa machine**. Cela mérite d'être noté à côté des
autres : la mémoire de l'objet est une source, au même titre qu'un relevé.

---

## 2. L'instrument, et ses contrôles

```json
GET /api/v1/sensor/imu
{"data_age_ms": 1,
 "orientation":         {"type":"quaternion", "w":…, "x":…, "y":…, "z":…},
 "linear_acceleration": {"unit":"m/s^2", …},
 "angular_velocity":    {"unit":"rad/s",  …}}
```

Trois contrôles, faits avant de mesurer quoi que ce soit, et tous concordants :

| contrôle | attendu | mesuré |
|---|---|---|
| norme du quaternion | 1,000000 | **1,000000** |
| norme de l'accélération au repos | 9,81 m/s² | **9,70 à 9,77** sur tout le relevé |
| inclinaison par la **gravité** vs par le **quaternion** | identiques | **7,1°** contre **7,0°** |

Deux dérivations indépendantes de la même grandeur qui tombent ensemble : c'est
une vraie centrale, étalonnée. Et l'âge de la donnée est resté entre **0 et
3 ms** pendant toute la séance.

---

## 3. L'épreuve

Le même protocole que la fois précédente — on incline, on soulève, on maintient
— mais en lisant **les deux routes au même instant**.

Ce détail change tout, et il faut le dire : le relevé de 00h24 concluait déjà
« le registre ne bouge pas », mais Phil a signalé ensuite **qu'il n'avait pas
compris comment bouger le robot**. Un registre immobile et un robot immobile
donnent exactement le même relevé — cette épreuve-là ne prouvait donc rien. Ici,
l'IMU fournit le **contrôle positif** qui manquait : elle établit que le corps a
bel et bien bougé, et de combien.

| épreuve | inclinaison (IMU) | tangage (IMU) | registre `transform` |
|---|---|---|---|
| poussée n° 1 (étiquetée « vers l'avant ») | 4,2° → **23,6°** — écart **19,4°** | 0,072 → **0,341** rad | **0,0000** |
| poussée n° 2 (sur le côté) | 6,1° → **20,7°** — écart **14,6°** | roulis 0,049 → **0,305** rad | **0,0000** |
| robot soulevé, pattes en l'air | 3,7° → **29,3°** — écart **25,5°** | 0,065 → **−0,511** rad | **0,0000** |

**Trois sur trois pour l'IMU, zéro sur trois pour le registre**, dans le même
relevé, à la même seconde. Il n'y a pas de lecture alternative.

> ⚠️ Les **étiquettes** de ces épreuves décrivent ce qui était **demandé**, pas
> ce qui a été fait. La première annonçait « le museau descend » et le relevé du
> 03/09 à 01h11 montre que le tangage y est allé dans l'autre sens. Ces lignes
> établissent donc **l'amplitude** du mouvement, pas sa direction : c'est tout
> ce dont on avait besoin ici, et c'est tout ce qu'il faut leur faire dire.

Et le retour au repos est propre : après chaque relâchement, l'inclinaison
retombe à 6,2°, 3,6° puis 4,0°, contre 4,1° au départ.

---

## 4. Deux mesures qui tombent juste au passage

> ### ⚠️ Ce paragraphe disait l'inverse, et il était faux
>
> J'avais écrit ici que « pousser le museau vers le bas fait monter le tangage
> lu », en me fiant à l'étiquette de l'épreuve — *« incline le corps vers
> l'avant, le museau descend »* — sans savoir ce que le geste avait réellement
> produit. L'essai en aveugle du 03/09 à 01h11 a tranché dans l'autre sens, et
> il est net : **quatre essais sur quatre**.

**La convention de la centrale : un tangage NÉGATIF, c'est le museau vers le
bas.**

| consigne envoyée | tangage IMU mesuré | ce que l'œil a vu |
|---|---|---|
| +0,25 | −0,184 | museau **descendu** |
| +0,25 | −0,181 | museau **descendu** |
| −0,25 | +0,143 | museau **monté** |
| −0,25 | +0,142 | museau **monté** |

Deux conséquences, et la première est un soulagement.

**`forge/lecon.py` avait raison depuis le début.** Une consigne `body_pitch`
positive penche bien le robot **vers l'avant**. L'essai à l'œil du 02/09, six
sur six, disait vrai. **Rien à corriger dans la Forge**, et rien à retourner.

**C'est ma lecture de l'IMU qui était inversée**, et le gain négatif du relevé
de 00h51 s'explique entièrement par là : la centrale compte le tangage dans le
sens opposé à la commande. La commande et le corps vont dans le même sens ; ce
sont les deux conventions de signe qui diffèrent.

**Le soulèvement se relit du même coup.** Soulevé par les flancs, le robot part
à −0,511 rad, soit — avec la convention corrigée — **museau vers le bas** de
29°. Ce qui est cohérent : on le tient par le milieu, l'avant plonge.

---

## 5. Ce que ça débloque, et ce que ça ne débloque pas

**Mesurable en chiffres, désormais :**

- le **seuil** : envoyer 0,05 / 0,10 / 0,15 / 0,20 rad de tangage et lire ce que
  le corps fait réellement. On saura enfin séparer « la commande n'est pas
  appliquée » de « elle est appliquée mais invisible à l'œil » ;
- la **tenue** : cesser d'émettre et suivre l'inclinaison seconde par seconde ;
- la **cohabitation** : jouer une action et lire pendant ce temps ;
- le **signe de la commande** en tangage et en roulis ;
- et, pour toute boucle de posture à venir, savoir si le robot est **réellement**
  incliné, soulevé ou tombé.

**Toujours à l'œil, et il faut le dire :**

- le **lacet**. Sans magnétomètre — les données ne montrent qu'un accéléromètre
  et un gyroscope — le cap n'est pas observable et dérive. La gravité donne la
  verticale, pas le nord ;
- tout ce qui n'est pas une orientation : les LED, les yeux, le visage.

**Trois réserves à garder en tête :**

- l'inclinaison au repos vaut **environ 4°**, pas zéro. Montage de la centrale
  ou aplomb du robot debout : on ne sait pas, et il faudra soustraire cette
  ligne de base plutôt que la prendre pour du signal ;
- toutes les mesures ci-dessus sont **quasi statiques** — la norme de
  l'accélération est restée à la pesanteur. En mouvement rapide, l'accélération
  propre s'ajoute à la gravité et l'inclinaison déduite devient fausse. Pour un
  geste vif, il faudra se fier au quaternion, pas à la gravité seule ;
- une lecture coûte un aller-retour réseau. La cadence utile est de l'ordre de
  **neuf par seconde** (relevé du 03/09 à 00h15), pas de cent.

---

## 6. Ce que ça change dans les documents

- `VERIF_MACHINE_20260902_transform.md` §4.1 disait « rien dans cette API ne
  signale une chute ». **Corrigé** : c'est vrai du service de posture, faux du
  robot.
- La phrase « seul l'œil dit ce que le corps fait » était juste tant qu'on ne
  regardait que `transform/*`. Elle devient : **seul l'œil juge le lacet, les
  couleurs et le visage ; le tangage et le roulis se mesurent.**
- Les séries en aveugle du 02/09 gardent toute leur valeur. Elles répondaient à
  une question différente et légitime — *un humain voit-il ce mouvement ?* —
  et c'est encore la bonne question pour régler une interface. Et sur le signe,
  elles avaient **raison** contre ma lecture de l'instrument.

## 7. La leçon, et c'est la sixième de la session

J'ai déduit une direction physique de **l'étiquette d'une consigne** — « incline
vers l'avant, le museau descend » — au lieu de la demander. Deux fois de suite :
une première fois pour établir le sens de lecture de l'IMU, une seconde fois
pour en conclure que la Forge était à retourner.

Ce qui a tranché, les deux fois, c'est la même forme : **ordre tiré au hasard,
une seule question sans détour, posée dans le repère de l'observateur.** Quatre
essais ont suffi.

> **Une consigne dit ce qu'on demande. Seule une observation dit ce qui arrive.**
> Une étiquette d'expérience est une intention, pas une mesure.

---

*Relevés sur un Sirius en firmware 2.5.5, le 3 septembre 2026, en lecture seule.
Aucun POST, aucune commande, aucun fichier modifié sur le robot. Aucun mot de
passe, aucune clé, aucune adresse. Studio 360 pour Sirius est un travail
indépendant d'explorations360, sans lien ni affiliation avec Hengbot.*
