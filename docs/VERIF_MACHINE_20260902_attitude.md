# Vérification machine — `attitude_control` bouge le corps

*2 septembre 2026, 22h46 – 23h05. Robot en firmware 2.5.5, debout, au sol,
sur plateau. Quatre passages, dont trois qui comptent.*

> **Le résultat.** La commande WebSocket `attitude_control`, jamais éprouvée,
> **impose une posture au corps en temps réel** — et le signe est celui que
> `forge/lecon.py` supposait. Il existe donc un canal de posture qui ne passe
> ni par un fichier d'action, ni par la marche. **F1 Le Miroir redevient
> entier.**

---

## 1. Ce qu'on cherchait, et pourquoi c'était ouvert

Le 02/09 au matin, j'avais écrit : « il n'existe aucune route pour imposer une
posture en temps réel ». C'était vrai des 125 routes REST, et faux comme
conclusion générale — le robot écoute aussi une table de **59 commandes
WebSocket**, et elle contient `attitude_control`, décrite par le firmware avec
`{body_pitch, body_yaw, head_pitch, …}`.

Le kit l'envoie depuis longtemps : `POST /api/head` a un paramètre `cible` qui
bascule entre les préfixes `head_*` et `body_*`. **La variante corps n'avait
jamais été essayée.** Ni la variante tête, d'ailleurs — le commentaire du
helper le dit noir sur blanc, et je l'avais lu de travers en appelant la tête
« le témoin dont on sait qu'il marche ».

---

## 2. Trois corrections de méthode, arrachées une par une

Le premier passage réel n'a rien donné, et c'est lui qui a appris le plus.

**Le comportement autonome tournait.** Robot au repos avec des animations de
temps en temps. Deux dégâts, et le second est le pire : on ne voit pas 5,7°
sur un corps qui gigote, **et** le lecteur d'actions réécrit la posture à
100 Hz, donc une consigne tirée une fois est recouverte en dix millisecondes.
Un « non » obtenu là ne distingue pas *« la commande est ignorée »* de *« la
commande est appliquée puis recouverte »*. → **Mode Plateau d'abord**, avec
confirmation d'immobilité avant de mesurer, et restitution garantie en sortie.
→ **Consigne maintenue** pendant trois secondes au lieu d'un tir unique.

**On voyait ce qu'on attendait.** Un « oui » sur un basculement de 11,5°,
observé en sachant à quel instant la commande part, ne fonde rien.
→ **Série mélangée en aveugle** : quatre vrais et quatre nuls dans un ordre
tiré au hasard, la même commande maintenue à zéro pendant le même temps pour
les nuls, rien à l'écran qui trahisse lequel est lequel.

**On demandait à l'observateur de convertir un repère.** « Gauche ou droite »
sans dire *de qui* : les réponses du passage de 22h59 mêlent le repère de
l'observateur et celui du robot — Phil les a annotées lui-même (« gauche du
robot », « droite robot »), ce qui les rend inexploitables.
→ **On demande ce qu'on voit de sa place**, on demande une fois où l'on se
tient, et **le script convertit**. C'est une règle générale, pas un détail de
ce script-là.

---

## 3. Les mesures

### 3.1 Première lecture, à découvert — 22h52

Plateau pris, quatre modes retombés, immobilité confirmée.

| cible | amplitude | vu |
|---|---|---|
| corps | 0,10 rad (5,7°) | imperceptible |
| **corps** | **0,20 rad (11,5°)** | **oui** |
| tête | 0,20 rad | imperceptible |

Rapport : `sondes/essai_attitude_20260902_2252.txt`.

### 3.2 Confirmation en aveugle — 22h59

Huit essais mélangés sur le corps à **0,25 rad**, quatre vrais et quatre nuls.

```
vrais détectés      : 4 / 4
nuls bien ignorés   : 4 / 4
faux positifs       : 0
```

Quatre sur quatre sans un seul faux positif : en désignant au hasard les quatre
essais « vus » parmi huit, cette grille sort **une fois sur soixante-dix**.

Et, dans la foulée, trois essais sur la **tête à 0,30 rad** : 2 vrais détectés
sur 2, le nul ignoré. **La tête n'est pas un canal mort — c'était une affaire
d'amplitude.** Elle est imperceptible à 0,20 et nette à 0,30.

Rapport : `sondes/essai_attitude_confirme_20260902_2259.txt`.

### 3.3 Le signe — 23h05

Six essais mélangés à 0,25 rad, observateur **face au robot**, déclaré une fois
et converti par le script. Tout est ramené ci-dessous au **repère du robot**.

| consigne | vu (repère robot) | prédit par `lecon.py` | accord |
|---|---|---|---|
| `yaw = -0,25` | lacet droite | lacet droite | oui |
| `yaw = +0,25` | lacet gauche | lacet gauche | oui |
| `pitch = -0,25` | tangage arrière | tangage arrière | oui |
| `pitch = +0,25` | tangage avant | tangage avant | oui |
| nul | rien | rien | oui |
| nul | rien | rien | oui |

**Quatre sur quatre, zéro contraire, zéro axe croisé, les deux nuls écartés.**
Il ne s'agissait pas de dire « ça a bougé » mais de désigner le bon axe *et* le
bon sens parmi quatre mouvements possibles : quatre sur quatre tombent une fois
sur 256, sans même compter les deux nuls.

Rapport : `sondes/essai_signe_20260902_2305.txt`.

**Conclusion sur le signe :**

```
attitude_control, cible corps
  body_yaw   > 0  ->  le robot tourne vers SA GAUCHE
  body_pitch > 0  ->  le robot se penche vers L'AVANT
```

C'est exactement l'hypothèse de `forge/lecon.py`. **Rien à corriger dans la
Forge** — et l'option `--tangage-inverse` reste ce qu'elle était, une sécurité,
pas une correction en attente.

---

## 4. Ce que la réponse du firmware vaut : rien

Chaque appel rend `ok: true`, avec toujours le même avertissement du helper
(« commande déduite du firmware, non encore vérifiée sur le robot réel ») et un
`data` qui n'est que **l'écho de ce qu'on vient d'envoyer** — pas une relecture
d'état. La réponse est identique pour la tête et pour le corps, identique qu'il
se passe quelque chose ou non.

On le savait depuis le 01/09 et le canal UI de `combo-play`. C'est ici démontré
ligne par ligne, sur une commande qui, elle, **marche**. Une réponse « succès »
ne prouve rien sur ce firmware, dans les deux sens.

**Mesure gratuite au passage** : un aller-retour `POST /api/head` coûte **143 à
516 ms**, très variable. La consigne « maintenue à 10 Hz » tenait en réalité
2 à 7 Hz. Le maintien a bien eu lieu ; la cadence annoncée était fausse.

---

## 5. Ce que ça change

- **F1 Le Miroir redevient entier.** Le corps est atteignable en temps réel,
  sans passer par un fichier d'action ni par la marche. La conclusion du matin
  — « aucune porte pour une posture en temps réel » — est **réfutée** : elle
  valait pour REST, pas pour le WebSocket.
- **La Forge garde son sens intact** : `attitude_control` donne la posture
  vivante, la Forge donne le mouvement écrit à 100 Hz avec LED et audio. Ce
  sont deux canaux, pas deux concurrents.
- **Les signes de `forge/lecon.py` sont confirmés sur la machine**, ce qui
  n'était jusqu'ici qu'une hypothèse assumée.
- **Le bridage du kit est à revoir.** Le helper borne à 0,45 rad en lacet et
  0,35 en tangage, mais le mouvement est *imperceptible* à 0,20 sur la tête :
  les valeurs par défaut de l'interface produisent probablement des gestes que
  personne ne voit. Et l'avertissement « non encore vérifiée sur le robot
  réel » est désormais faux pour les deux cibles.

---

## 6. Ce qui reste ouvert — et qu'il ne faut pas écrire avant de l'avoir mesuré

- **Le seuil.** Le corps est imperceptible à 0,10 et net à 0,20. Le seuil est
  entre les deux et n'a pas été cherché. Idem pour la tête, entre 0,20 et 0,30.
- **La tenue.** La consigne était réémise en continu. On ne sait pas si la
  posture **tient** quand on cesse d'émettre, ni au bout de combien de temps
  elle retombe, ni ce qui arrive si la liaison se coupe en pleine consigne.
- **La cohabitation.** On ne sait pas ce que `attitude_control` fait pendant
  qu'une action joue, ni qui gagne.
- **Les butées réelles.** On est resté dans l'enveloppe relevée sur les actions
  du constructeur (tangage −0,335 à +0,261). Rien ne dit ce que la machine
  accepte au-delà, et rien ne presse de le savoir.
- **Un seul observateur, à l'œil, sans télémétrie.** Aucune lecture d'état ne
  confirme la posture. C'est suffisant pour établir *que* le corps répond et
  *dans quel sens* ; ce n'est pas une mesure d'amplitude.

---

## 7. Documents à corriger

- `MIROIR_ET_LECON_20260902.md` — écrit « il n'existe aucune route pour imposer
  une posture en temps réel ». À reformuler : vrai des routes REST, faux du
  canal WebSocket, et **réfuté sur la machine**.
- `HANDOFF_SESSION_20260902.md` §3 — même phrase, même correction. La note « ★
  Une correction à ma propre conclusion » avait vu juste ; elle est maintenant
  tranchée dans le sens qu'elle envisageait.
- Le helper du kit — l'avertissement `warning` de `POST /api/head` et le
  bridage de `HEAD_LIMITS`.

---

*Relevés sur un Sirius en firmware 2.5.5, le 2 septembre 2026, par le helper du
kit (donc par le coupe-circuit) et sur plateau. Le chemin de restitution a été
éprouvé avant chaque aller. Aucun mot de passe, aucune clé, aucun contenu de
canal privé. Studio 360 pour Sirius est un travail indépendant
d'explorations360, sans lien ni affiliation avec Hengbot.*
