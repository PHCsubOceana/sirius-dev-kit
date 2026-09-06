# Le Hengbot Sirius n'a pas de mode veille — et il ne sait pas vous dire ce qu'il consomme

*Brouillon de publication — wiki et site. Studio 360 pour Sirius, projet
indépendant d'explorations360, sans lien ni affiliation avec Hengbot.*

---

Le constat de départ tient en une phrase, et c'est celle d'un propriétaire, pas
d'un ingénieur : **allumé, ce robot est chaud. Tout le temps.** Même couché.
Même en ne faisant rien. Posez la main sur ses épaules arrière après une heure
d'inactivité : c'est chaud.

Ce qui suit explique pourquoi, et comment on lui fabrique le mode veille qu'il
n'a pas — sans jamais disposer du seul instrument qui aurait tout réglé en dix
secondes.

---

## 1. « Couché » n'est pas « au repos »

Le firmware propose plusieurs postures allongées. On envoie `lie_default_idle`,
la plus naturelle, et on regarde ce que le robot dit de lui-même sur son canal
temps réel.

Les quatorze moteurs **travaillent**. Charges de 10 à 172 ‰ selon les canaux,
somme des valeurs absolues entre 700 et 1300 ‰, pic à 307 ‰. Rien ne bouge, et
tout pousse.

L'explication se voit à l'œil nu dès qu'on regarde le robot au lieu de l'écran :
dans cette posture, **il tient ses deux pattes avant en l'air**. Ce n'est pas une
position de repos, c'est une **pose activement tenue**. Le poids repose sur les
épaules arrière — et ce sont précisément elles qui sont brûlantes, tandis que
l'avant reste tiède. La chaleur est là où le travail est.

Ce qui vaut pour tout ce qui suit : **une posture nommée « allongée » ne dit rien
de l'effort qu'elle coûte.** Le nom d'une action ne renseigne pas sur ce qu'elle
consomme.

---

## 2. ★ On est aveugle sur la grandeur qui inquiète

Vient la question évidente : combien ça consomme ? Et là, une série de portes
fermées, qu'il faut énumérer parce que chacune est un résultat.

**Les sondes de température moteur renvoient zéro.** L'API expose quatre valeurs
de température moteur. Elles valent `0 / 0 / 0 / 0`, en permanence. On a d'abord
cru à un défaut d'exposition — un pont qui ne relaie pas. C'est plus simple que
ça : en parcourant les zones thermiques du noyau et les capteurs `hwmon` de la
machine entière, **il n'existe qu'un seul thermomètre sur ce robot**, celui du
processeur (`soc-thermal`, autour de 56 à 63 °C selon la séance). Aucun capteur
moteur, nulle part. **La mesure n'existe pas.**

**La « charge moteur » n'est pas une mesure.** C'est une **consigne de PWM**, en
pour mille. Un servo qui force, qui est en butée ou qui tient une charge lourde
peut consommer beaucoup en affichant une consigne modeste. On ne peut donc rien
conclure de « 12 ‰ » — ni dans un sens ni dans l'autre.

**Les topics par moteur ont disparu.** Une analyse du firmware 2.3.6 documentait
`/state_sensor/motor_sirius/temperature`, `/current` et `/position` pour les
quatorze moteurs. En 2.5.5, ils **ne sont plus publiés** : l'inventaire des
topics ne rend que le ventilateur, le mode moteur et la protection thermique.
Une capacité présente dans une version antérieure, et retirée.

**Et la batterie ne mesure rien non plus.** C'est la piste qu'on a regardée en
dernier, et la seule qui restait : un message `sensor_msgs/BatteryState` porte
tension **et courant**, et le courant de batterie, c'est la consommation de toute
la machine. Le topic existe bien. Son contenu :

```
voltage: 0.0     current: 0.0     percentage: 0.0
present: false
capacity: 2.25   design_capacity: 2.5      ← des constantes de configuration
```

`present: false`. Le nœud est câblé et ne lit pas la jauge. Dix relevés espacés
de deux secondes, tous identiques. Les routes REST correspondantes rendent vide.

**Bilan : sur ce robot, il n'existe ni mesure de courant, ni mesure de tension,
ni mesure de température moteur.** Un utilisateur ne peut pas savoir ce que sa
machine consomme, ni si un servo chauffe.

---

## 3. Le levier, et la fausse piste avant lui

Puisqu'on ne peut pas mesurer, on peut au moins agir : **existe-t-il un moyen de
relâcher les servos ?**

⚠️ Un service porte un nom trompeur : `/scs_config/set_motor_mode` **n'a rien à
voir avec le couple**. C'est un bascule de limite d'accélération — `NORMAL 254`,
`GAIT 0`, `CUSTOM` réservé et non implémenté — et son nœud n'est même plus actif.

Le levier est ailleurs :

```
/device_modbus/set_motor_torque        sirius_msg/srv/SetMotorTorque

    uint16[] motor_indices     les quatorze moteurs, 0 à 13
    uint16[] torque_values
    bool     set_all
  → bool success, string message, uint16[] failed_motors, uint32 duration_ms
```

Et l'échelle se lit dans l'application du constructeur elle-même : elle envoie
`torque: 2047` — 2¹¹−1, le maximum — dans ses commandes de mouvement. **Le
chemin de restitution était donc écrit d'avance**, ce qui permet de le prouver
*avant* de s'autoriser l'aller. C'est une règle qu'on s'impose depuis le début de
ce projet : on ne coupe rien qu'on ne sache rendre.

⚠️ Le type du service ne suit pas le nom de son nœud : ce n'est pas
`device_modbus_node/srv/…` comme la symétrie le suggère, mais bien
`sirius_msg/srv/SetMotorTorque`. Il se lit sur la machine en une commande —
`ros2 service type` — et une réponse « type de service invalide » vient
généralement de là.

---

## 4. Ça marche — et la preuve physique vaut mieux que le chiffre

Robot couché au sol, sur une surface qui pardonne. Restitution éprouvée d'abord
(2047, `success=True`). Puis couple 0.

```
charge commandée      307 ‰   →   5 ‰      et elle y reste, deux minutes durant
```

Mais le chiffre est le moins convaincant des deux témoins. Le bon est celui-ci :

> Dans `lie_default_idle`, le robot **tient ses deux pattes avant en l'air**. Au
> couple 0, **elles retombent**. À la restitution, **il les relève**.

Binaire, visible à trois mètres, impossible à confondre. Quand on peut choisir
son témoin, on prend celui qu'on ne peut pas mal lire.

---

## 5. ★ Le piège : le robot redécide pendant qu'on lui commande

Première tentative depuis la station debout : le robot part en **boucle** —
couché, debout, couché, debout. Et une fois couché « au repos », il joue une
**animation d'attente** : la tête oscille, les pattes bougent légèrement.

Il n'est pas au repos du tout. Et le mécanisme est limpide dès qu'on rapproche
deux faits qu'on connaissait séparément : l'application du constructeur envoie
`torque: 2047` **dans chaque commande de mouvement**. Donc :

```
on coupe le couple  →  le robot rejoue une animation d'attente
                    →  cette animation RÉARME le couple
                    →  il tient de nouveau, il chauffe de nouveau
```

**Une commande de posture adressée à un robot qui délibère encore n'est pas une
commande, c'est un avis.** Il faut d'abord faire taire ce qui décide —
comportement autonome et actions aléatoires — puis coucher, puis couper. Et
rendre l'autonomie au réveil, après le couple : on ne rend pas l'autonomie à un
robot mou.

⚠️ Conséquence pratique pour qui mesure : **notez l'état de l'autonomie dans
votre protocole.** Le même essai donne deux résultats opposés selon qu'elle
tourne ou non, et rien à l'écran ne vous dira lequel des deux vous êtes en train
d'observer.

---

## 6. ★ Couple zéro ne veut pas dire moteurs libres

Le robot ne se tient plus. Mais les pattes **restent raides**, et il faut faire
tourner les moteurs avec la patte pour les bouger. En revanche elles **ne
reviennent pas** à leur position quand on les lâche.

La tentation est de mettre cette raideur sur le compte de la mécanique : il n'y
a aucun moteur au genou, et la jambe est menée par des tringles depuis l'épaule.
L'épreuve qui tranche coûte dix secondes, et elle dit le contraire :

```
robot ÉTEINT        les pattes sont MOLLES, elles pendent selon la façon
                    dont on tient le robot
robot au couple 0   il reste RAIDE dans sa position
```

Le réducteur est donc rétro-entraînable. La raideur est **électrique**.

L'explication tient à un fait qu'on oublie facilement : un pont en H a **trois**
états, pas deux.

| état du pont en H | au toucher | revient en position |
|---|---|---|
| asservi | dur, et ça pousse | **oui** |
| roue libre (transistors ouverts) | mou, ça pend | non |
| **frein** (enroulements court-circuités) | **résiste** | **non** |

Le frein, c'est exactement la description : ça résiste sans jamais ramener. Le
moteur devient une génératrice débitant dans un court-circuit. `set_motor_torque`
à zéro met donc la **limite** de couple à zéro — le robot n'a plus la force de se
tenir — et laisse un frein passif.

Restait la question qui décide de tout : **ce frein coûte-t-il quelque chose ?**

---

## 7. ★★ L'alimentation est un ampèremètre — il suffit de l'écouter

Ce robot émet, depuis toujours, un **sifflement très aigu**. Beaucoup d'adultes
ne l'entendent pas ; les oreilles jeunes le trouvent pénible. Ce détail, signalé
en passant, est la clé de toute l'affaire — parce qu'un sifflement aigu sur une
machine à servos est la signature du **découpage de son étage de puissance**, et
qu'il suit l'alimentation en temps réel, là où la température retarde de dizaines
de minutes.

L'épreuve n'est pas un silence, c'est un **aller-retour**, fait avec les oreilles
qui entendent :

```
arrêt d'action  →  bruit
redémarrage     →  bruit
mise au repos   →  SILENCE
couple rendu    →  bruit
```

Deux fois, dans les deux sens. Et une observation qui vaut autant que le
résultat : **le bruit vient de l'avant, entre les deux épaules** — donc du corps,
pas des moteurs. C'est la signature d'une alimentation à découpage qui chante
d'autant plus fort qu'on lui tire du courant : magnétostriction de l'inductance,
effet piézoélectrique des condensateurs céramique.

D'où la conclusion, et l'ironie :

> **Cette machine n'a ni sonde de courant, ni sonde de tension, ni sonde de
> température moteur — mais son alimentation dit sa consommation à voix haute.**
> Il fallait seulement l'écouter.

Le frein ne coûte donc rien : des enroulements court-circuités ne dissipent que
lorsqu'on les rétro-entraîne. Le robot **cesse de consommer**, et la raideur qui
reste est gratuite.

Nous ne prétendons pas avoir mesuré un courant : nous n'en avons pas les moyens
sur cette machine, et nous venons d'expliquer pourquoi. Ce que nous avançons,
c'est un faisceau — la charge commandée qui s'effondre, les pattes qui retombent,
le sifflement qui s'arrête et revient à la demande, et sa localisation à
l'alimentation. Chacun est faible seul ; ensemble ils ne laissent guère de place.

### ★ Et l'instrument, lui, n'a rien vu — voici pourquoi c'est utile

Un témoignage à l'oreille dépend de l'âge de l'oreille. Nous avons donc tenté
d'en faire une mesure, avec l'instrument le mieux placé qui soit : **le micro du
robot lui-même**, à quelques centimètres de son alimentation.

Le protocole tient en trois phases de douze secondes — couple 0, couple 2047,
couple 0 — et la troisième n'est pas du luxe : deux mesures donnent une
différence, trois donnent un aller-retour. On ne cherche pas un niveau mais une
**raie tenue** : un sifflement de découpage est étroit et permanent, alors qu'une
voiture qui passe ne l'est pas. Pour chaque raie, on compte donc la part du temps
où elle domine son voisinage.

**Résultat : rien.** Aucune raie n'est présente en éveillé et absente des deux
repos. La meilleure candidate au seuil relâché tient 34 % du temps contre 9 % au
repos, là où un vrai sifflement donnerait 100 % contre 0. Et la méthode n'est pas
aveugle : sur le contrôle, elle ne produit qu'**une seule** fausse détection.

Deux raisons, et la première est la bonne :

- **l'enregistreur du robot tourne à 16 kHz.** Il ne voit donc rien au-dessus de
  **8 kHz** — précisément le domaine où vit un sifflement que les adultes
  n'entendent plus et que les jeunes oreilles trouvent pénible. Le négatif ne
  contredit pas l'oreille : **il resserre le domaine du signal à plus de 8 kHz** ;
- **et la séance elle-même ne valait rien en niveaux.** Le témoin — l'écart entre
  deux repos censés identiques — vaut **+5 à +7 dB par octave**, quand l'effet
  cherché n'en fait que **+2**. Le bruit de la pièce avait dérivé.

Ce dernier point mérite d'être dit franchement : **sans ce troisième
enregistrement, nous aurions lu ces +2 dB comme une confirmation.** Un témoin qui
coûte douze secondes évite une conclusion fausse.

Pour capturer la raie il faudrait échantillonner plus haut, donc prendre la carte
son au nœud qui la détient — ce qui coupe la voix et l'IA du robot jusqu'au
redémarrage. Nous ne l'avons pas fait. Une figure ne vaut pas ce risque quand
l'aller-retour à l'oreille a déjà été reproduit deux fois.

---

## 8. Le levier qui existe, et qu'on ne tire pas

Reste une question ouverte, et nous la laissons ouverte exprès : peut-on ouvrir
franchement les moteurs, plutôt que de les freiner ? Sur les servos à bus série,
cela s'appelle « torque enable » et c'est un registre — le 40, d'ordinaire —
distinct de la limite de couple.

Le firmware **contient** ce qu'il faut : une définition de service
`WriteScsRegister`, l'écriture directe d'un registre de servo. Mais **aucun
service ne l'expose** — le nœud qui devrait le servir n'existe plus dans le
graphe. Le chemin sûr a été retiré.

Ce qui reste ouvert, c'est l'écriture brute sur le bus des servos. Et là :

⚠️ **Nous ne le faisons pas, et nous recommandons de ne pas le faire.** Il
n'existe **aucun service de relecture**. On écrirait donc à l'aveugle dans des
registres où vivent l'identifiant du servo, la vitesse du bus et les butées
d'angle. C'est ainsi qu'on transforme un robot en presse-papier. Notre règle —
le chemin de restitution s'éprouve avant l'aller — ne peut pas être satisfaite
ici, donc on n'y va pas.

---

## 9. Ce qu'il faut en retenir, si vous avez ce robot

**Un Sirius allumé chauffe en permanence.** Ses quatorze servos sont alimentés en
continu dès la mise sous tension, quelle que soit sa posture, y compris celles
qui portent le mot « repos » dans leur nom. Le constructeur n'a pas prévu de mode
veille.

**On peut lui en fabriquer un**, avec son propre service : coucher, faire taire
l'autonomie, couple 0. Le robot se pose comme la gravité le décide et cesse de
consommer.

**Et vous ne pourrez pas surveiller vos moteurs.** Ni température, ni courant.
Si un servo force, rien ne vous le dira — sauf votre main, et le sifflement.

---

## Avertissements

⚠️ **Couper le couple d'un robot DEBOUT le fait s'effondrer.** Toute manipulation
de ce genre se fait robot couché, au sol, sur une surface qui pardonne.

⚠️ **Éprouvez le chemin de restitution AVANT l'aller**, et par le même service.
Un robot qu'on endort sans savoir le réveiller est un robot qu'on a cassé.

⚠️ **Faites taire le comportement autonome et les actions aléatoires d'abord**,
sinon la première animation d'attente réarmera le couple sans rien vous dire.

⚠️ **N'écrivez pas à l'aveugle sur le bus des servos.** Voir § 8.

⚠️ Des moteurs très chauds sont une plage où l'on se brûle et où un aimant se
démagnétise. Entre deux séances, le geste juste n'est pas un réglage : c'est
d'éteindre la machine.

---

*Relevés effectués sur un Sirius en firmware 2.5.5, le 6 septembre 2026. Aucun
mot de passe, aucune clé, aucune adresse et aucun contenu de canal privé
n'apparaissent dans cette publication. Studio 360 pour Sirius est un travail
indépendant d'explorations360 ; l'application officielle du robot est celle de
Hengbot, et ce projet n'émane pas d'eux.*
