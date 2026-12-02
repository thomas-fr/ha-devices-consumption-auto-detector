# État de l'art

Étude de l'existant réalisée le 2 décembre 2026, par lecture du code source (et pas seulement des README) de trois projets.

## 1. ha-nilm — [lgarciamarrero92/ha-nilm](https://github.com/lgarciamarrero92/ha-nilm)

- **Licence :** Apache-2.0.
- **Forme :** deux add-ons Home Assistant (pas une intégration) :
  - `nilm_edge` : inférence et interface web ;
  - `nilm_trainer` : serveur d'entraînement FastAPI.

  Ils communiquent avec HA via l'API REST et WebSocket.

### Modèle « RefQuery »

- Un **extracteur** pré-entraîné (`extractor.tflite`, ~850 Ko) transforme une fenêtre du capteur général en embedding. La fenêtre fait 599 points à 8 s, soit environ 80 min, et la charge de base (minimum de la fenêtre) est soustraite.
- Une **tête** (`head.tflite`) prend `(embedding de référence de l'appareil, embedding de la fenêtre)` et prédit l'état on/off et la puissance.
- **L'entraînement n'optimise que l'embedding de référence** de l'appareil : Adam écrit en numpy, 200 epochs, arrêt anticipé. Le réseau reste figé, c'est de l'apprentissage few-shot. Les seuils on/off sont ensuite calibrés en maximisant le F1.
- **Supervision :** intervalles ON annotés à la main, ou capteur de puissance existant sur l'appareil.

### Limites pour notre projet

- Le pré-entraînement de l'extracteur n'est pas publié : on ne peut ni réentraîner ni auditer le réseau.
- La fenêtre d'entraînement est limitée aux 7 derniers jours d'historique.
- Il faut un add-on (HA OS ou Docker) et environ 4 Go de RAM.
- Aucune découverte d'appareils inconnus.
- Les entités d'activation ne sont pas utilisées comme étiquettes.

### À retenir

- L'idée d'un embedding de référence par appareil, avec un seuil calibré par F1.
- La plomberie HA :
  - rééchantillonnage par maintien de la dernière valeur (*zero-order hold*) sur une grille régulière, avec un maximum de maintien ;
  - reprise de l'historique au démarrage ;
  - publication des entités puissance, énergie cumulée et on/off ;
  - prise en charge du multi-phase (un modèle par capteur général).

## 2. WashData — [3dg1luk43/ha_washdata](https://github.com/3dg1luk43/ha_washdata)

- **Licence :** **AGPL-3.0**. On ne peut pas reprendre de code sans contaminer notre licence : inspiration uniquement.
- **Forme :** vraie intégration HA (config flow, HACS, dépendance numpy seule), environ 77 000 lignes.
- **Périmètre :** suit **un appareil sur sa propre prise mesurée**. Ce n'est pas du NILM.

### Algorithmes

- Une machine à états découpe les cycles : seuils, temporisations, pauses, détection de fin.
- Une signature compacte par cycle : durée, énergie, puissance max, quantiles p05 à p95, temps jusqu'à la première phase forte, part du temps en phase forte.
- Une reconnaissance de programme en plusieurs étapes : filtre de durée → alignement et corrélation → DTW à bande → score combiné durée et énergie.
- Des profils appris par l'utilisateur (enregistrement ou étiquetage après coup) et une file de revue des cycles incertains.
- De petits modèles ML embarqués (fin de cycle, qualité de courbe).

### À retenir

- La notion de cycle, la signature compacte et le DTW pour les appareils à programme : lave-linge, lave-vaisselle, sèche-linge.
- L'expérience utilisateur : profils, boucle de revue et correction, entités riches.

## 3. NILMTK — [nilmtk/nilmtk](https://github.com/nilmtk/nilmtk)

- **Licence :** Apache-2.0.
- **Version et activité :** v0.4.1, modernisé (Python ≥ 3.11, uv, pandas 2), toujours actif en 2026.
- **Rôle :** le cœur est désormais la **couche données et évaluation** :
  - convertisseurs vers HDF5 : REDD, UK-DALE, REFIT, AMPds, ECO, iAWE, DEDDIAG, etc. ;
  - prétraitement, statistiques, métriques.
- **Algorithmes de référence :** CO (optimisation combinatoire), FHMM exact, Mean, **Hart85**.
- **`feature_detectors` :** détection des états stables et des transitions, puis regroupement en clusters. C'est la brique de base pour découvrir des appareils inconnus.
- **Écosystème :** les modèles neuronaux sont dans `nilmtk-contrib`, le benchmark reproductible dans `NILMbench`.
- **Données :** les jeux de données ne sont pas redistribués. UK-DALE et REFIT sont en accès libre (CC-BY).

## Ce qu'aucun des trois ne fait (notre créneau)

1. **Utiliser les entités HA comme étiquettes faibles.** Un appareil connecté, un interrupteur ou une prise donnent l'instant d'activation. La variation « avant / après » sur le capteur général donne alors la signature, sans annotation manuelle.
2. **Découvrir des appareils inconnus** de façon légère (numpy, sans tflite) et intégrée nativement à HA, pas en add-on.

## Sources

- [ha-nilm sur GitHub](https://github.com/lgarciamarrero92/ha-nilm) et [annonce sur le forum HA](https://community.home-assistant.io/t/appliance-level-energy-insight-from-one-mains-power-sensor-non-intrusive-load-monitoring/1009596)
- [ha_washdata sur GitHub](https://github.com/3dg1luk43/ha_washdata) et [fil sur le forum HA](https://community.home-assistant.io/t/washdata-thread/964758)
- [NILMTK sur GitHub](https://github.com/nilmtk/nilmtk) et [article NILMTK (arXiv:1404.3878)](https://arxiv.org/pdf/1404.3878)
