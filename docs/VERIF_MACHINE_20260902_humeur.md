# L'humeur du Sirius est pilotable, et le robot suit

**Vérification machine du 2 septembre 2026, firmware 2.5.5.** Cette enquête
**écrit** — elle modifie des valeurs internes du robot, puis les remet. Aucun
moteur, aucun son, aucun mouvement. Scripts et rapports dans `Sirius/sondes/`
(`sonde_humeur.sh`, `essai_humeur.sh`, `remise_humeur.sh`).

---

## En une phrase

**Le modèle émotionnel du Sirius — l'argument marketing n° 1 du produit — est
adressable depuis l'extérieur : une écriture de valence et d'éveil est acceptée,
appliquée au delta près, et l'état symbolique du robot bascule tout seul
(`calm` → `curled_up`).**

---

## 1. Le point de départ

La commande réseau `EMOTION_SET_STATE` répond « service indisponible ». Mais
trois services ROS existent sur le robot, avec leurs signatures commentées par
le constructeur — nous traduisons :

```
/emotion_manager/set_emotion_state   valence 0-100, éveil 0-100 (valeurs cibles)
                                     → success, message, new_valence, new_arousal
/emotion_manager/adjust_emotion      deltas ±100 → mêmes retours
/emotion_manager/adjust_satiety      delta de satiété ±100
```

## 2. ★ L'essai, et son résultat

| | valence | éveil | état |
|---|---|---|---|
| avant | 54,04 | 62,63 | `calm` |
| après `adjust_emotion(-45, -35)` | **9,04** | **27,63** | **`curled_up`** |
| après le retour `(+45, +35)` | 54,04 | 62,63 | `calm` |

Le service répond `success=True, message='ok'` et rend les nouvelles valeurs.
Le delta est appliqué **exactement** — au dernier chiffre près, dans les deux
sens. Et l'**état symbolique suit sans qu'on le lui demande** : c'est le robot
qui décide qu'à valence 9 et éveil 27, il est « recroquevillé ».

**C'est une boucle fermée mesurable** : on écrit, on relit, on voit changer.

## 3. Deux services du même préfixe, deux nœuds différents

- `/emotion_manager/adjust_emotion` et `/adjust_satiety` sont servis par
  **`character_state_node`**.
- `/emotion_manager/set_emotion_state` est servi par **`core_api_node`** — le
  pont REST lui-même.

Et **il n'existe aucun nœud nommé `emotion_manager`** dans le graphe : le
gestionnaire d'émotions a été absorbé, comme `unified_api_node` dans
`core_api_node` et `mono2d` dans `camera_publisher`. **Le firmware consolide ses
nœuds et conserve les anciens noms de topics et de services comme contrat de
compatibilité.** C'est la troisième occurrence du même motif ; il mérite d'être
retenu comme une caractéristique de cette architecture, pas comme un accident.

*Conséquence pratique :* deux services voisins n'ont pas la même fiabilité.
`adjust_emotion` a répondu ; `set_emotion_state`, appelé dans la foulée, a rendu
`rcl node's context is invalid`. **Statut : à confirmer** — nous n'avons pas
établi si l'échec vient du nœud, du moment, ou de l'appel.

## 4. ★ La bonne porte, désignée par le constructeur

Un quatrième service, jamais documenté, porte dans son commentaire l'explication
de toute l'architecture. `/character/adjust` (`sirius_msg/srv/AdjustState`) —
traduction :

> *« Point d'entrée générique pour modifier l'état du personnage (la feuille
> `AdjustState` de l'arbre de comportement passe par là). Pourquoi passer par un
> service plutôt que laisser l'arbre écrire directement : **CharacterState est
> la source unique de vérité** ; le bornage, la sémantique de gel et les chaînes
> de conversion sont tous entre les mains de `character_state`. **L'arbre ne
> fait que proposer ; c'est la source d'autorité qui décide comment la valeur
> change.** »*

```
string  key     # hunger / thirst / pee_desire / poop_desire / valence / arousal
                # satiety est le miroir de hunger (+10 de satiété = -10 de faim)
float32 delta   # borné par max_delta_per_call, défini dans character_rules
---
bool    success
string  message # cause de l'échec : clé inconnue / borné à combien
float32 new_value
```

C'est **la porte qu'un outil extérieur devrait emprunter**, et l'essai l'a
confirmée sur les quatre points qui comptent :

| Essai | Réponse du robot | Effet |
|---|---|---|
| `valence −90` | `success`, *« borné à −50,000000 (plafond par appel 50,000000) »* | 54,04 → **4,04**, état **`sad`** |
| `valence +90` | `success`, *« borné à +50,000000 »* | 4,04 → **54,04**, état `calm` |
| `satiety −15` puis `+15` | `success`, `ok` | 99,49 → 84,49 → **99,49** |
| `key: humeur_imaginaire` | `success=False`, *« grandeur d'état inconnue »* | rien |

**Le firmware borne chaque appel à 50 et le dit, chiffres à l'appui.** Un outil
extérieur ne peut donc pas mettre le robot dans un état aberrant, même en cas de
bug de son côté — c'est exactement la garantie qui manquait à `adjust_emotion`,
qui, lui, applique le delta demandé sans discuter.

**Et un troisième état symbolique apparaît** : `calm`, `curled_up`, `sad`. Le
robot nomme son humeur à partir du couple valence/éveil, et cette nomenclature
n'est documentée nulle part.

## 5. Ce que ça ouvre pour Studio 360

**Le pont d'humeur est en place dans la v2.9.2** : l'onglet *Vie du robot*
permet d'agir sur le plaisir, l'éveil et la satiété, et de **rendre l'humeur
relevée à la connexion**. La lecture ne coûte rien — l'humeur arrive déjà sur le
WebSocket ; seule l'écriture passe par SSH.

Deux choix de conception méritent d'être notés. **Le kit ne borne rien de son
côté** : il envoie le delta demandé et rapporte le message du robot, borne
comprise. Deux bornages successifs valent mieux qu'un plafond inventé par
l'outil, qui divergerait le jour où le constructeur changera le sien. Et
**l'humeur de départ est celle de la connexion courante** : elle est remise à
zéro à chaque nouvelle liaison, pour qu'on ne propose jamais de « rendre »
l'humeur d'un autre robot.

Au-delà, quatre idées du carnet reposent sur cette brique : le Colocataire, le
Tamagotchi inversé, la Tapisserie émotionnelle, le laboratoire MBTI.

## 6. Une erreur de méthode, et sa règle

L'aller passait par `adjust_emotion`, le retour par `set_emotion_state` — **sans
avoir vérifié que le second répondait**. Il n'a pas répondu, et le robot est
resté à valence 9 / éveil 27, recroquevillé, jusqu'à ce qu'un second script le
remette par le service qui, lui, avait fait ses preuves.

**Règle retenue : le chemin de restitution s'éprouve AVANT de s'autoriser
l'aller, et il emprunte le même service.** Elle vaut pour toute sonde qui écrit.

---

*Vérifié le 02/09/2026 sur firmware 2.5.5. Le robot a été rendu à son état
d'avant, aux décimales près. Aucun secret, aucun identifiant, aucune adresse,
aucun contenu du canal bêta dans ce document.*
