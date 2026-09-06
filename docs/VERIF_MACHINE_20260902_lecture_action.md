# Vérification machine — le robot joue nos actions, sans compilation

*2 septembre 2026, 23h18 – 23h35. Robot en firmware 2.5.5, debout, au sol,
sur plateau. Deux passages.*

> **Le résultat.** Le lecteur d'actions du robot lit, démultiplexe et joue un
> conteneur `.avi` **écrit par nous**, sans son `.sact`, sans aucune étape de
> compilation. Le `.sact` est bien ce que le constructeur en dit : une
> optimisation, pas une condition. La chaîne est bouclée de bout en bout —
> **écrire → jouer** — et le compilateur n'est même pas sur le chemin.

---

## 1. Ce qui restait à prouver

Le 02/09 à 18h37, `action_compiler` acceptait nos conteneurs et produisait, à
partir du nôtre, un `.sact` **identique** au sien
(`FORGE_COMPILATEUR_20260902.md`). Mais compiler n'est pas jouer, et la
question ouverte tenait en une phrase : *que fait le lecteur de notre
fichier ?*

---

## 2. Premier passage, 23h18 — le fait, et une ambiguïté

`s360_forge_neuve.avi` déposé dans `/root/material/actions/` et joué par
`POST /api/action/play_ex`, priorité 5, robot sur plateau.

| étape | fichiers déposés | LED | corps |
|---|---|---|---|
| A | `.avi` seul | **non** | oui |
| B | `.avi` + `.sact` | **oui** — « vert bleu (trop rapide) » | oui |

Le lecteur a annoncé notre fichier dans les deux cas
(`/api/player` → `/root/material/actions/s360_forge_neuve.avi`).

**Le fait majeur était acquis** : du vert et du bleu sur des LED dont la
couleur d'origine est un rouge fixe `(194, 0, 0)`, cela ne peut venir que de
notre piste. Mais l'étape A restait à deux lectures :

1. le `.sact` est **exigé** pour que la piste LED soit jouée ;
2. le témoin — un balayage du cercle des teintes en **deux secondes à 35 % de
   luminosité** — a simplement été **manqué**, l'œil étant sur le corps.

Un témoin qu'on peut manquer n'est pas un témoin. Rapport :
`sondes/essai_jouer_action_20260902_2318.txt`.

---

## 3. Second passage, 23h35 — un témoin qu'on ne peut pas rater

`forge/temoin_led.py` fabrique `s360_temoin_led.avi` : **six secondes**, trois
blocs de deux secondes, couleurs **pures et saturées**, à pleine luminosité.

```
0,0 - 2,0 s   VERT      (0, 255, 0)
2,0 - 4,0 s   BLEU      (0, 0, 255)
4,0 - 6,0 s   MAGENTA   (255, 0, 255)
```

Piste Motion figée sur la pose d'ouverture d'une action debout du
constructeur, pieds plantés aux coordonnées officielles. L'outil se relit
après écriture et vérifie image par image que les couleurs sont conformes.

Et la question posée n'est plus « as-tu vu quelque chose » mais **dans quel
ordre** — à quoi on ne répond pas par hasard.

### Le relevé

| étape | fichiers dans la bibliothèque | rapporté |
|---|---|---|
| **A** | `.avi` **seul**, aucun `.sact` à côté | **vert bleu fuchsia rouge** |
| **B** | `.avi` + `.sact` | **vert bleu fuchsia rouge** |

**La suite exacte, identique aux deux étapes.** Le « rouge » final n'est pas
une erreur : c'est le retour à la couleur d'origine du constructeur quand
l'action se termine — il confirme la lecture au lieu de la contredire.

L'étape A a été jouée avec la garantie explicite, vérifiée sur la machine et
inscrite au journal, qu'**aucun `.sact` n'existait à côté du fichier**.

Rapport : `sondes/essai_avi_seul_20260902_2334.txt`.

### Conclusion

**Le `.sact` n'est pas exigé.** Le lecteur ouvre notre conteneur RIFF/AVI, le
démultiplexe, retire le remplissage, analyse le JSON et joue ses pistes. Le
chemin lent est vivant sur ce firmware, et il accepte un fichier qu'aucun
outil du constructeur n'a touché.

Et le « LED : non » de 23h18 était bien un **témoin manqué**, pas un refus.

---

## 4. Une mesure offerte par le compilateur

En compilant le nouveau témoin pour l'étape B, `action_compiler` a écrit :

```
motion=600   led=3 (597 dédupliquées)   lvgl=600   700 Ko -> 271 Ko
```

**600 images de LED réduites à 3 événements.** Notre témoin est fait de trois
blocs constants : la déduplication en garde exactement un par bloc. C'est la
confirmation la plus nette qu'on pouvait espérer du mécanisme décrit dans la
publication, où l'action officielle passait de 291 images à 285 événements —
un rapport de 1,02 contre **200 pour 1** ici. Le même mécanisme, mesuré à ses
deux extrêmes.

---

## 5. Ce que ça change

- **La publication peut aller plus loin.** Elle dit aujourd'hui que le
  compilateur du constructeur ne distingue pas son conteneur du nôtre. Elle
  peut désormais dire que **son lecteur joue le nôtre sans compilation du
  tout**. C'est une affirmation plus forte, et plus utile à qui voudra écrire
  une action.
- **La Forge n'a besoin de rien d'autre qu'elle-même.** Écrire un `.avi`,
  le déposer, le jouer : aucune étape sur le robot, aucun outil du
  constructeur sur le chemin. C'est la porte pratique pour **F2 La Leçon** et
  pour tout ce que la Forge débloque — mouvement, lumière et son à 100 Hz.
- **Le `.sact` reste ce qu'il est** : une optimisation, pour un lecteur qui
  rejoue l'animation d'attente toute la nuit. Sur les 180 `.avi` et 384
  `.sact` de la bibliothèque, plus de deux cents actions n'ont plus leur
  source — mais ce n'est pas une contrainte du lecteur, c'est un choix de
  livraison.

---

## 6. Ce qui reste ouvert

- **Le coût du chemin lent n'a pas été mesuré.** Le constructeur écrit que
  lire un `.avi` dominait le coût du fil de lecture. Rien n'a été chronométré
  ici : on sait que ça joue, pas ce que ça coûte.
- **Les deux chemins n'ont pas été comparés image par image.** On a comparé
  ce que l'œil voit, pas ce que les servos reçoivent. Une action longue ou
  rapide pourrait diverger là où une pose figée ne le montre pas.
- **Un seul observateur, à l'œil.** Suffisant pour une suite de trois
  couleurs pures rapportée deux fois dans le même ordre ; ce n'est pas une
  mesure photométrique.
- **La piste audio n'a jamais été essayée.** Le `.sact` prévoit `AUDIO_RTP` et
  `AUDIO_PCM`, et notre conteneur n'en contient pas.
- **Ménage à faire sur le robot** : `s360_forge_neuve.avi` (+ son `.sact`) et
  `s360_temoin_led.avi` (+ son `.sact`) restent dans
  `/root/material/actions/`. `-menage` sur chacune des deux sondes les retire.

---

## 7. Deux corrections de méthode arrachées ce soir

**Un témoin qu'on peut manquer n'est pas un témoin.** Deux secondes à 35 % de
luminosité pendant qu'on regarde le corps : le premier essai a failli conclure
au négatif sur une inattention. Six secondes en couleurs pures, et la question
posée sur l'**ordre**, ne laissent pas cette place.

**Un juge trop littéral rejette une bonne réponse.** La réponse « vert bleu
fushia rouge » est la suite exacte — le script l'a classée « partiel » parce
que son vocabulaire ignorait *fuchsia* et prenait le rouge de retour pour une
erreur. Il jugeait le vocabulaire, pas la couleur. Corrigé : les synonymes du
magenta sont acceptés, et un rouge terminal est reconnu comme le retour à la
couleur d'origine.

---

*Relevés sur un Sirius en firmware 2.5.5, le 2 septembre 2026, par le helper
du kit (donc par le coupe-circuit) et sur plateau. Le chemin de restitution a
été éprouvé avant chaque aller. Aucun fichier des dossiers officiels n'a été
modifié : les dépôts portent un préfixe `s360_` et le script refuse d'écraser.
Aucun mot de passe, aucune clé, aucun contenu de canal privé. Studio 360 pour
Sirius est un travail indépendant d'explorations360, sans lien ni affiliation
avec Hengbot.*
