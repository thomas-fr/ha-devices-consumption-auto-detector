# Proposition d'architecture

> Statut : **proposition**, à discuter. Voir aussi [l'état de l'art](etat-de-l-art.md). Le découpage en PR est dans [le plan d’implémentation](plan.md).

## 1. Principes

1. **Un noyau indépendant de HA.** Ce sont des fonctions pures, avec numpy pour seule dépendance (déjà fournie par HA). On le teste hors HA, sur des données synthétiques et des jeux publics.
2. **Une intégration HA fine.** Elle se contente de collecter les données (recorder et événements), d'appeler le noyau, de stocker les résultats et d'exposer les entités. Aucun algorithme dans l'intégration.
3. **Des signaux explicables.** On travaille sur les fronts de puissance (Δ W) et les activations, pas sur un réseau opaque. Une signature se lit : « +1 850 W, 45 min, 2 fois par jour ».
4. **Léger.** Pas de tflite, pas de torch, pas d'add-on : ça doit tourner sur un Raspberry Pi. Les calculs lourds (apprentissage, découverte) passent dans l'executor, de façon périodique.
5. **Licence Apache-2.0.** On s'inspire de NILMTK et de ha-nilm, mais aucun code de WashData (AGPL).

## 2. Organisation du dépôt

```
ha-devices-consumption-auto-detector/
├── core/                         # package Python « watt_detective_core » (publié sur PyPI)
│   ├── pyproject.toml
│   ├── src/watt_detective_core/
│   │   ├── model.py              # types : PowerSeries, StateEvent, Edge, Activation, Signature, Candidate
│   │   ├── preprocess.py         # rééchantillonnage (maintien de la dernière valeur), trous, unités
│   │   ├── edges.py              # états stables + détection des fronts
│   │   ├── pairing.py            # appariement front montant / front descendant → activations
│   │   ├── signatures.py         # objectif 1 : apprentissage depuis les entités d'activation
│   │   ├── discovery.py          # objectif 2 : regroupement des activations inexpliquées
│   │   ├── tracker.py            # suivi en ligne (flux) : état, puissance, énergie par appareil
│   │   └── serialization.py      # conversion vers et depuis JSON (stockage HA)
│   └── tests/                    # pytest, générateurs de signaux synthétiques
├── evaluation/                   # hors runtime : NILMTK, UK-DALE / REFIT, notebooks, métriques
│   ├── pyproject.toml            # dépendances lourdes : nilmtk, pandas…
│   └── ...
├── custom_components/watt_detective/       # intégration HA (installable par HACS)
│   ├── manifest.json             # requirements: ["watt_detective_core==x.y.z"]
│   ├── __init__.py, config_flow.py, coordinator.py, store.py
│   ├── sensor.py, binary_sensor.py
│   └── translations/ (fr, en)
├── tests_ha/                     # pytest-homeassistant-custom-component
└── docs/
```

Le noyau et l'intégration vivent dans le même dépôt, mais sont versionnés et testés séparément. L'intégration dépend d'une version **figée** de `watt_detective_core` sur PyPI : c'est la pratique standard de HA. Pour le développement, on fait un `pip install -e core/`.

Le domaine HA est `watt_detective` et le package PyPI `watt_detective_core`.

## 3. Modèle de données (noyau)

| Type | Contenu |
|---|---|
| `PowerSeries` | `t: ndarray[float]` (epoch en s), `p: ndarray[float]` (W) ; série brute irrégulière telle que HA la stocke |
| `StateEvent` | `entity_id`, `t`, `on: bool` : un indicateur d'activation, déjà converti en booléen |
| `Edge` | `t`, `delta_w`, `p_before`, `p_after`, `noise` |
| `Activation` | `t_on`, `t_off`, `delta_w`, `energy_wh`, `shape?` : une paire de fronts, ou un cycle |
| `Signature` | `appliance_id`, statistiques robustes de ΔP (médiane, MAD), durée (distribution), type (`on_off` \| `multi_state` \| `cycle`), gabarit de forme optionnel, nombre d'échantillons, confiance |
| `Candidate` | appareil découvert : centre du cluster (ΔP, durée), occurrences, répartition horaire, énergie estimée par jour, exemples |

Toutes les fonctions prennent et renvoient ces types. Aucun objet HA ne passe la frontière du noyau.

## 4. Pipelines du noyau

```
                  ┌──────────────┐   ┌─────────┐   ┌──────────┐
PowerSeries ────▶ │ preprocess   │──▶│ edges   │──▶│ pairing  │──▶ Activations
 (capteur général)└──────────────┘   └─────────┘   └──────────┘         │
                                                                         │
StateEvents ────────────────────────────────────┐                        │
 (indicateurs)                                   ▼                        ▼
                                         ┌──────────────┐       ┌──────────────┐
                                         │ signatures   │       │ discovery    │
                                         │ (objectif 1) │──────▶│ (objectif 2) │
                                         └──────┬───────┘  ce qui └──────┬───────┘
                                                │        est expliqué     │
                                                ▼                         ▼
                                           Signatures                Candidates
                                                │
                                                ▼
                         échantillons live ─▶ tracker ─▶ état / W / Wh par appareil
```

### 4.1 Prétraitement et fronts

- On rééchantillonne par maintien de la dernière valeur, sur une grille régulière (1 à 10 s selon le capteur), avec un maximum de maintien. Au-delà, c'est un trou : on ne fabrique pas de fronts dedans.
- On détecte les états stables en s'inspirant de `find_steady_states` de NILMTK (seuil de bruit, durée minimale). Chaque changement d'état stable produit un `Edge`.
- Le **bruit est estimé automatiquement** à partir de la série (MAD des différences), plutôt que de demander un seuil à l'utilisateur.

### 4.2 Objectif 1 : signatures depuis les indicateurs d'activation

Pour chaque appareil connu, on dispose d'une entité d'activation : `switch`, `binary_sensor`, `input_boolean`, une prise, ou l'état d'un `sensor` ramené à on/off par une règle.

1. **Alignement.** Pour chaque basculement off→on (puis on→off), on cherche le front le plus plausible dans une fenêtre `[t − δ, t + Δ]`. Δ couvre le délai de reporting du capteur général, réglé par défaut à 30 s et appris ensuite.
2. **Agrégation robuste.** On calcule la médiane et la MAD des ΔP (on et off), la distribution des durées et l'énergie par activation. Les valeurs aberrantes, dues aux collisions avec d'autres appareils, sont rejetées par MAD.
3. **Typologie.**
   - `on_off` : ΔP stable, comme une bouilloire ou un radiateur.
   - `multi_state` : plusieurs plateaux, comme un four ou une plaque.
   - `cycle` : un programme, comme un lave-linge. Pour ce type, on stocke un gabarit de courbe (résidu « général − charge de base », moyenné sur les activations), comparé ensuite par DTW à bande.
4. **Confiance.** Elle combine le nombre d'activations exploitées, la dispersion relative (MAD / médiane) et le taux d'appariement réussi. En dessous d'un seuil, la signature reste « en apprentissage ».

Bonus : si l'appareil a aussi une prise mesurée, elle sert de **vérité terrain** pour valider la signature, comme le mode capteur de ha-nilm.

### 4.3 Objectif 2 : découverte d'appareils inconnus

1. On retire les activations **expliquées** par les signatures connues.
2. On représente chaque activation restante par des caractéristiques : `log ΔP`, `log durée`, et éventuellement l'heure de la journée et la puissance réactive si elle est disponible.
3. On regroupe par clustering à densité (DBSCAN léger, ou mean-shift comme Hart85), implémenté en numpy. Le volume est faible : quelques milliers d'activations par mois.
4. On ne garde que les clusters **récurrents** : au moins N occurrences, sur au moins M jours distincts. Ils deviennent des `Candidate`, triés par énergie estimée.
5. Les cas difficiles sont traités à part :
   - **appareils à cycles** (cycles cohérents et rapprochés, comme un compresseur de frigo) : on détecte une périodicité ;
   - **charge de base** : c'est le minimum glissant, présenté comme « talon de consommation ».

### 4.4 Suivi en ligne (tracker)

- Il consomme les échantillons live un par un, avec un état interne borné.
- Il détecte les fronts en flux et les rapproche des signatures connues. Le score combine la proximité de ΔP (en z-score selon la MAD), la plausibilité de la durée et le respect de la contrainte « un appareil éteint ne peut pas s'éteindre ».
- En sortie, par appareil : état, puissance estimée, énergie cumulée et confiance. Il fournit aussi la puissance **non expliquée** (général moins somme des appareils estimés).
- Si l'entité d'activation d'un appareil est disponible, elle **prime** sur l'estimation : le tracker ne fait alors qu'estimer la puissance.

## 5. Intégration Home Assistant

### 5.1 Configuration

- **Entrée de configuration** : un capteur de puissance générale (W ou kW, normalisés), éventuellement un par phase par la suite.
- **Sous-entrées** (*config subentries*), une par appareil connu. On y choisit :
  - l'entité d'activation et sa règle de conversion en on/off (état ou seuil) ;
  - optionnellement, une prise mesurée de validation ;
  - un nom et une icône.
- **Options** : profondeur d'historique, fréquence de réapprentissage, sensibilité de la découverte.

### 5.2 Exécution

```
setup ──▶ chargement Store ──▶ import historique (recorder, dans l'executor)
                                   │
                                   ▼
                     learn_signatures + discover   (watt_detective_core, executor)
                                   │
          ┌────────────────────────┴──────────────────────┐
          ▼                                               ▼
  tracker live  ◀── async_track_state_change_event   tâche périodique (ex. 1×/jour)
  (capteur général + indicateurs)                    → réapprentissage + découverte
          │
          ▼
  mise à jour des entités
```

- **Historique.** Le recorder ne garde que 10 jours par défaut. On réapprend donc de façon **incrémentale** : on cumule dans le `Store` les activations déjà extraites, ce qui évite de dépendre de la rétention. Les statistiques long terme (moyennes sur 5 min) sont trop grossières pour les fronts : on ne les utilise que pour la charge de base.
- **Stockage.** `helpers.storage.Store` (JSON versionné) contient les signatures, les candidats, les activations récentes et les paramètres appris (délai d'alignement, bruit).
- **Le coordinateur** est la seule pièce qui parle à la fois à HA et à `watt_detective_core`.

### 5.3 Entités

| Par appareil connu | Global |
|---|---|
| `sensor.<app>_power` (W, estimée) | `sensor.watt_detective_unexplained_power` |
| `sensor.<app>_energy` (kWh, `total_increasing`, compatible tableau Énergie) | `sensor.watt_detective_base_load` |
| `binary_sensor.<app>_running` (si pas d'indicateur natif) | `sensor.watt_detective_candidates` (nombre, détail en attributs) |
| `sensor.<app>_signature_confidence` (diagnostic) | |

### 5.4 Appareils découverts

Chaque `Candidate` stable déclenche un **config flow de découverte**, du type « Nouvel appareil détecté : ~1 200 W, ~40 min, 2×/jour ». L'utilisateur peut :
- le **nommer**, ce qui crée une sous-entrée « appareil sans indicateur » dont la signature vient de la découverte ;
- le **rattacher** à un appareil existant ;
- l'**ignorer**.

C'est le pont entre l'objectif 2 et l'objectif 1.

## 6. Évaluation (hors runtime)

- On convertit UK-DALE ou REFIT avec NILMTK (`nilmtk-convert`), puis on écrit un adaptateur `DataSet → PowerSeries`.
- **Objectif 1.** On simule les entités d'activation à partir des sous-compteurs (seuil on/off, avec du bruit et un délai aléatoire). On apprend sur N semaines et on teste ensuite. Métriques :
  - F1 sur l'état on/off ;
  - erreur relative sur l'énergie ;
  - erreur sur ΔP.
- **Objectif 2.** On masque les indicateurs d'un sous-ensemble d'appareils et on mesure :
  - la pureté et le rappel des candidats par rapport aux appareils réels ;
  - la part de l'énergie inexpliquée.
- On compare avec les algorithmes de référence de NILMTK (Hart85, CO) sur les mêmes fenêtres.
- On teste aussi la sensibilité à la fréquence d'échantillonnage (1 s, 10 s, 30 s, 60 s), qui varie beaucoup selon les compteurs : Linky TIC, Shelly EM, pince Zigbee…

## 7. Jalons proposés

| Jalon | Contenu | Critère de sortie |
|---|---|---|
| **M0** | Squelette `core/` + CI (ruff, pytest), types, générateur de signaux synthétiques | CI verte |
| **M1** | `preprocess`, `edges`, `pairing`, `signatures` (on/off) | F1 on/off ≥ cible sur appareils on/off d'UK-DALE |
| **M2** | `discovery` + évaluation par masquage | Candidats pertinents pour les gros consommateurs |
| **M3** | Intégration HA minimale : config flow, import historique, apprentissage, entités, tracker | Fonctionne sur une instance réelle |
| **M4** | Découverte → config flow, appareils sans indicateur | Boucle complète objectif 2 → objectif 1 |
| **M5** | Appareils `multi_state` et `cycle` (DTW), multi-phase, puissance réactive | Lave-linge et four reconnus |

## 8. Décisions

| Sujet | Décision | Conséquence |
|---|---|---|
| Capteur général | **Linky via TIC** et **Shelly EM** | Le noyau doit accepter de la puissance apparente (TIC) comme de la puissance active (Shelly), ainsi que des fréquences de mise à jour d'environ 1 à 10 s. L'évaluation compare les deux sources sur les mêmes périodes. |
| Puissance réactive | **Non disponible** | Le MVP travaille sur la puissance active ou apparente seule. Le modèle de données garde un canal optionnel pour plus tard. |
| Distribution du noyau | **PyPI** | `watt_detective_core` est publié sur PyPI et figé en version dans `manifest.json`. Il faut une CI de publication. |
| Multi-phase | **Plus tard** (jalon M5) | MVP mono-capteur. Les types portent quand même un identifiant de capteur pour pouvoir étendre. |
| Nom | **`watt_detective`** | Domaine HA `watt_detective`, package PyPI `watt_detective_core`. |
| Périmètre des capteurs | Linky et Shelly EM mesurent **tous deux le logement entier** | Ce sont deux mesures redondantes du même signal. |
| Source principale | **Les deux, à comparer** | Le MVP accepte l'un ou l'autre comme capteur général. Avec des enregistrements simultanés, l'évaluation compare la qualité de détection obtenue avec chacun avant de recommander un choix par défaut. |
