# Groupe 2 : travail initial et déblocages

Ce document compare l'état du dépôt rendu par le groupe (`version_etudiants/affluence/`) à la version corrigée (`projet/`).

## 1. Travail réalisé par le groupe

| Élément | Appréciation |
|---|---|
| Question de recherche (pluie × match × affluence) | Pertinente, mesurable avec des données ouvertes |
| Collecte des sources (IDFM, Open-Meteo, calendrier scolaire, fériés, matchs, événements) | Complète et bien choisie |
| `README.md` documentant chaque source | Bonne pratique, à conserver |
| `telecharger_donnees.py` (contrôle de la période des fichiers IDFM) | Bonne initiative : rend les données reproductibles |
| Fichier d'événements concurrents | Bonne intuition : c'est un facteur de confusion majeur |

**Ce qui bloquait :** les données n'avaient jamais été assemblées. Le script `nettoyage.py`, annoncé par le script de téléchargement, n'existait pas. Aucune analyse n'avait donc été produite.

## 2. Problèmes identifiés et corrections

### Bloquants (empêchaient de répondre à la question)

| # | Constat dans la version initiale | Impact | Correction |
|---|---|---|---|
| 1 | Météo couvrant 01/01 – 31/12/2025 au lieu de 07/2025 – 06/2026 | 17 matchs sur 27 sans météo ; aucun match pluvieux parmi les 10 restants | Retéléchargée sur la bonne période |
| 2 | Coordonnées météo (48.89, 2.29) : nord-ouest de Paris | Pluie mesurée loin du stade | Coordonnées du Parc des Princes (48.84, 2.25) |
| 3 | `nettoyage.py` absent | Aucun jeu de données exploitable | `src/nettoyage.py` créé + notebook commenté |

### Qualité des données

| # | Constat | Impact | Correction |
|---|---|---|---|
| 4 | Fichier T2 nommé `-2eme-...` | Non reconnu par le script ; nom interprété comme une option en terminal | Renommé `2eme-...` |
| 5 | Profil T4 nommé différemment des 3 autres | Incohérence de nommage | Harmonisé |
| 6 | Codes en entiers (`100`) ou flottants (`100.0`) selon le trimestre | Jointures et filtres faux après concaténation | Lecture en texte puis conversion explicite |
| 7 | `Contrat Solidarite Transport` / `Contrat Solidarité Transport` | Une catégorie comptée deux fois | Modalités harmonisées |
| 8 | Plusieurs libellés pour un même arrêt | Agrégations incomplètes | Analyse sur l'identifiant `ID_ZDC` |
| 9 | Dates des vacances en UTC | Vacances décalées d'un jour | Conversion en heure de Paris |

### Méthodologie

| # | Constat | Impact | Correction |
|---|---|---|---|
| 10 | Comparaison brute jour de match / autres jours | Effet du calendrier (dimanche -50 %, août -55 %) supérieur à l'effet match | Référence : médiane des jours comparables, puis ratio |
| 11 | Jean-Bouin et Roland-Garros desservis par les mêmes stations | Référence surestimée | Ces jours sont exclus de la référence |
| 12 | Pluie journalière | Une pluie matinale n'affecte pas un match à 21h | Pluie du soir (17h–23h), seuil 1 mm |
| 13 | Données journalières seulement | Pic du soir noyé dans le trafic de la journée | Estimation du soir par les profils horaires (limite documentée) |

### Organisation du dépôt

| # | Constat | Correction |
|---|---|---|
| 14 | Environ 130 Mo de CSV versionnés dans Git | `.gitignore` sur `data/` ; données reconstruites par script |
| 15 | Données, scripts et documentation au même niveau | Arborescence `data/raw`, `data/processed`, `src`, `notebooks`, `docs` |

## 3. Points restant à traiter par le groupe

| # | Point | Action attendue |
|---|---|---|
| A | Matchs du 19/04 et du 20/04 à un jour d'intervalle | Vérifier sur psg.fr ; le 20/04 (aucun pic d'affluence) est probablement erroné |
| B | `evenements_2025.csv` s'arrête au 31/12/2025 | Compléter le premier semestre 2026 (Paris FC, Roland-Garros 2026) |
| C | Jours anormaux (fermetures Exelmans et Porte d'Auteuil, 18/09/2025) | Identifier la cause ; exclure ou ajouter une variable dédiée |
| D | Seulement 4 matchs sous la pluie | Étendre aux saisons précédentes et à d'autres stades |

## 4. Résultats obtenus après déblocage

- **Effet match** : +32 % de validations journalières dans la zone (ratio médian 1,32), stable quelle que soit la compétition ou l'heure.
- **Effet pluie** : -7 points les soirs de match pluvieux, **non significatif** (p = 0,13, 4 matchs). Hors match, aucun effet mesurable.
- **Conclusion** : la question est désormais traitable, mais l'échantillon actuel est insuffisant pour conclure sur la pluie. La priorité est d'augmenter le nombre d'observations (point D).
