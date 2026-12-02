# Affluence du métro les soirs de match au Parc des Princes

**Question :** un soir de match au Parc des Princes, la pluie modifie-t-elle l'affluence dans les stations voisines ?

Période : 01/07/2025 – 30/06/2026. Stations : Porte de Saint-Cloud, Porte d'Auteuil, Exelmans, Michel-Ange–Auteuil, Boulogne Jean-Jaurès.

## Arborescence

```
projet/
├── data/
│   ├── raw/          données brutes (versionnées, régénérables par script)
│   └── processed/    jeu de données final, une ligne par jour
├── src/
│   ├── telecharger_donnees.py   téléchargement des sources dans data/raw/
│   └── nettoyage.py             construction du jeu de données final
├── notebooks/
│   └── 01_traitement_donnees.ipynb   démarche détaillée, graphiques et interprétations
├── docs/
│   └── AVANT_APRES.md           travail initial, problèmes identifiés et corrections
├── requirements.txt
└── .gitignore
```

## Exécution

Toutes les données (brutes et finales) sont versionnées : un `git clone` suffit pour travailler directement sur le notebook. Les scripts permettent de les régénérer si besoin.

```bash
pip install -r requirements.txt
python src/telecharger_donnees.py   # data/raw/ (optionnel, données déjà présentes)
python src/nettoyage.py             # data/processed/dataset_affluence_parc_journalier.csv
```

Les fichiers `matchs_paris_2025_2026.csv` et `evenements_2025.csv` sont saisis à la main et doivent être présents dans `data/raw/`.

## Sources

| Fichier (`data/raw/`) | Contenu | Source |
|---|---|---|
| `*-nombre-validations-par-jour*.csv` | Validations quotidiennes par arrêt, 4 trimestres | IDFM Open Data |
| `validations-reseau-ferre-profils-horaires-*.csv` | Part horaire des validations par type de jour | IDFM Open Data |
| `meteo_parc_des_princes_2025-07_2026-06.csv` | Météo horaire au stade (48.84, 2.25) | Open-Meteo (archive) |
| `fr-en-calendrier-scolaire.csv` | Vacances scolaires (zone C retenue) | data.education.gouv.fr |
| `jours_feries_metropole.csv` | Jours fériés | calendrier.api.gouv.fr |
| `matchs_paris_2025_2026.csv` | Matchs à domicile du PSG | psg.fr (saisie manuelle) |
| `evenements_2025.csv` | Événements concurrents (Jean-Bouin, Roland-Garros...) | saisie manuelle |

## Jeu de données final

`data/processed/dataset_affluence_parc_journalier.csv` : 365 lignes, 16 colonnes.

| Colonne | Description |
|---|---|
| `validations` | Validations journalières cumulées des 5 stations |
| `ratio` | Validations / médiane des jours comparables sans événement (1,30 = +30 %) |
| `validations_soir_estimees` | Estimation 19h–0h via les profils horaires |
| `jour_semaine`, `mois`, `ferie`, `vacances`, `cat_jour` | Calendrier |
| `pluie_jour_mm`, `pluie_soir_mm`, `temp_soir`, `soir_pluvieux` | Météo (soir = 17h–23h, pluvieux si ≥ 1 mm) |
| `match_parc`, `ligue_champions`, `heure` | Match au Parc des Princes (`heure` = 0 hors match) |
| `autre_evenement_proche` | Événement concurrent desservi par les mêmes stations |

Pour la modélisation, `validations` et `validations_soir_estimees` ne doivent pas servir de variables explicatives lorsque la cible est `ratio` : elles sont calculées à partir d'elle (fuite de données).

## Résultats principaux

- Effet match : ratio médian 1,32 (+32 %).
- Effet pluie les soirs de match : -7 points, non significatif (4 matchs pluvieux, p = 0,13).
- Prochaine étape : élargir l'échantillon (saisons précédentes, autres stades), puis régression avec interaction pluie × match.
