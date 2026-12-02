# Plan d'implémentation

> Voir aussi [l'architecture](architecture.md) et [l'état de l'art](etat-de-l-art.md).
> Chaque PR part d'une branche `feature/<sujet>` et doit passer la CI avant d'être mergée.

## Prérequis (côté utilisateur)

1. Merger la PR de documentation (docs, `.gitignore`).
2. **Commencer à collecter les données dès maintenant.** Le recorder HA ne garde que 10 jours par défaut, alors qu'il faut plusieurs semaines de Linky + Shelly + indicateurs pour le M3. Deux options :
   - augmenter `purge_keep_days` ;
   - plus léger : un export régulier de ces seules entités.
3. Lister 5 à 10 appareils avec un indicateur d'activation fiable (prise connectée, `switch`, état d'un appareil connecté). Ce sera la vérité terrain.
4. Plus tard (M5) : créer un compte PyPI, puis configurer le *trusted publishing* pour publier sans token stocké.

## M0 · Socle (2 PR)

**`feature/core-skeleton`**
- `core/` avec uv et hatchling, `src/watt_detective_core/`, licence Apache-2.0.
- Python aligné sur la version de HA (3.13+), numpy comme seule dépendance.
- Ruff, pytest et pyright (ou mypy) en mode strict.
- GitHub Actions lance le lint et les tests sur chaque PR.

**`feature/core-model-synthetic`**
- `model.py` : `PowerSeries`, `StateEvent`, `Edge`, `Activation`, `Signature`, `Candidate`, sous forme de dataclasses figées.
- `synthetic.py` : un générateur de maison virtuelle avec charge de base, bruit, appareils on/off aux horaires aléatoires, collisions, trous de mesure, fréquences de 1 à 60 s, et indicateurs d'activation retardés ou bruités.
- C'est le cœur de la stratégie de test : vérité terrain parfaite et volume illimité.

## M1 · Objectif 1 sur des appareils on/off (3 PR)

**`feature/core-edges`**
- `preprocess.py` : maintien de la dernière valeur sur une grille régulière, détection des trous, normalisation des unités (W, kW, VA).
- `edges.py` : estimation automatique du bruit (MAD des différences), détection des états stables et des fronts.
- Tests : précision et rappel des fronts sur données synthétiques, selon la fréquence et le niveau de bruit.

**`feature/core-pairing`**
- `pairing.py` : appariement des fronts montants et descendants en activations, avec une tolérance sur ΔP et une durée maximale. Inspiré de Hart85, mais réécrit.

**`feature/core-signatures`**
- `signatures.py` : alignement des indicateurs avec les fronts (délai appris), agrégation robuste (médiane et MAD), rejet des collisions, calcul de la confiance.
- `serialization.py` : export et import JSON versionnés.
- **Critère de sortie** : sur données synthétiques, ΔP retrouvé à ±5 % et F1 on/off ≥ 0,9 pour les appareils on/off isolés.

## M2 · Évaluation sur données réelles (2 PR)

**`feature/eval-nilmtk`**
- `evaluation/` est un projet uv à part (nilmtk, pandas…).
- Il convertit UK-DALE ou REFIT et fournit un adaptateur `DataSet → PowerSeries`.
- Il simule les indicateurs à partir des sous-compteurs.
- Il calcule les métriques (F1 on/off, erreur d'énergie, erreur sur ΔP) et produit un rapport.
- Il compare les résultats avec Hart85 et CO de NILMTK.

**`feature/eval-home-data`**
- Un adaptateur pour les exports HA, anonymisés et **jamais committés**.
- La comparaison **Linky TIC vs Shelly EM** sur les mêmes périodes.
- Un rapport de sensibilité à la fréquence (1, 10, 30 et 60 s).
- On ajuste les paramètres par défaut et **on tranche la source principale**.

## M3 · Découverte et suivi en ligne (2 PR)

**`feature/core-discovery`**
- `discovery.py` : on retire les activations déjà expliquées, puis on décrit les autres par `log ΔP` et `log durée`.
- Elles sont regroupées par DBSCAN, implémenté en numpy.
- Seuls les groupes récurrents sont gardés et deviennent des `Candidate`.
- La charge de base est estimée à part.
- Évaluation : on masque les indicateurs de certains appareils et on mesure la pureté et le rappel des candidats.

**`feature/core-tracker`**
- `tracker.py` : traitement en flux avec un état borné ; il rapproche les fronts des signatures connues et produit, par appareil, l'état, les watts, les Wh et la confiance, plus la puissance non expliquée.
- Tests : rejouer une série échantillon par échantillon doit donner le même résultat que le traitement par lots.

## M4 · Intégration Home Assistant (4 PR)

**`feature/ha-skeleton`**
- `custom_components/watt_detective/` avec le manifest, un config flow pour choisir le capteur général, les traductions FR et EN, `hacs.json`.
- Le noyau est installé en mode éditable pendant le développement.
- CI : `hassfest`, la validation HACS et `pytest-homeassistant-custom-component`.

**`feature/ha-appliances`**
- Une sous-entrée de configuration par appareil : entité d'activation, règle de conversion en on/off, prise de validation optionnelle.

**`feature/ha-coordinator`**
- Import de l'historique depuis le recorder, dans l'executor.
- Apprentissage, puis stockage via `Store`, avec accumulation des activations pour dépasser la rétention du recorder.
- Suivi en direct par `async_track_state_change_event`, et réapprentissage quotidien.
- Entités : puissance, énergie, en marche, confiance, puissance non expliquée, charge de base.

**`feature/ha-discovery-flow`**
- Chaque candidat déclenche un flow de découverte ; l'utilisateur peut le nommer, le rattacher à un appareil ou l'ignorer.
- **Critère de sortie du MVP** : ça tourne une semaine sur une instance réelle, et le tableau Énergie affiche les appareils estimés.

## M5 · Publication

- Publication de `watt_detective_core` sur PyPI quand un tag est poussé (trusted publishing). L'intégration fixe alors cette version.
- Première release HACS.

## Après le MVP

Appareils à plusieurs niveaux de puissance et à programme (DTW : lave-linge, four), multi-phase.

## Principes transverses

- **Tests d'abord sur données synthétiques.** Chaque module du noyau arrive avec ses tests et un critère chiffré.
- **Pas de données réelles dans le dépôt.** Les fixtures sont synthétiques ou anonymisées, et chaque diff est relu avant commit (aucun secret, aucune donnée personnelle).
- **Le noyau n'importe jamais `homeassistant`.** Un test de CI le vérifie.
