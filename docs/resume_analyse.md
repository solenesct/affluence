# Analyse : affluence du métro les soirs de match au Parc des Princes

## 1. Les données

- Période : 01/07/2025 → 30/06/2026 (365 jours).
- Matchs au Parc des Princes : 26, dont 4 avec un soir pluvieux (≥ 1 mm entre 17 h et 23 h).
- Échantillon ordinaire : 315 jours, dont 24 matchs (4 pluvieux).

Jours retirés de l'échantillon ordinaire (un seul motif par jour, dans cet ordre de priorité) :

| motif d'exclusion | jours |
|---|---|
| août (creux estival) | 30 |
| fermeture de stations | 1 |
| jour férié | 11 |
| événement concurrent | 8 |

## 2. Effet du match sur l'affluence

| base | jours de match | ratio médian match | ratio médian hors match | écart (IC 95 % bootstrap) | p (Mann-Whitney) |
|---|---|---|---|---|---|
| Tous les jours | 26 | 1,32 | 1,00 | 0,32 [0,28 ; 0,40] | < 0,001 |
| Échantillon ordinaire | 24 | 1,32 | 1,01 | 0,31 [0,27 ; 0,41] | < 0,001 |

**Lecture.** Un jour de match, l'affluence est en médiane +32 % par rapport à un jour comparable (ratio 1,32), contre +1 % hors match. L'écart est significatif.

## 3. Effet de la pluie du soir

| jours | n sec | n pluvieux | ratio médian sec | ratio médian pluvieux | écart de médianes | p (permutation) | p (Mann-Whitney) |
|---|---|---|---|---|---|---|---|
| Hors match | 238 | 53 | 1,01 | 1,01 | 0,00 | 0,473 | 0,774 |
| Soirs de match | 20 | 4 | 1,37 | 1,28 | -0,09 | 0,251 | 0,097 |

- Hors match : écart de médianes +0 points entre soir pluvieux et soir sec, non significatif (permutation exacte p = 0,473).
- Soirs de match : écart de médianes −9 points (IC 95 % bootstrap sur l'écart de médianes : [-0,18 ; 0,00]), non significatif (permutation exacte p = 0,251, 4 matchs pluvieux seulement).

Avec la quantité de pluie (mm) plutôt que le seuil de 1 mm, corrélation de rang de Spearman avec le ratio :

- hors match : ρ = -0,03 (p = 0,608, n = 291) ;
- soirs de match : ρ = -0,20 (p = 0,354, n = 24).

## 4. Détail des soirs de match

| JOUR | jour | heure | competition | pluie soir (mm) | pluie | validations | ratio | dans l'échantillon |
|---|---|---|---|---|---|---|---|---|
| 22/08/2025 | vendredi | 20 | Autre | 0,00 | non | 34404 | 1,10 | non (août (creux estival)) |
| 14/09/2025 | dimanche | 17 | Autre | 0,00 | non | 33995 | 1,45 | oui |
| 17/09/2025 | mercredi | 21 | Ligue des champions | 0,00 | non | 53539 | 1,20 | oui |
| 27/09/2025 | samedi | 21 | Autre | 0,00 | non | 45830 | 1,40 | oui |
| 17/10/2025 | vendredi | 20 | Autre | 0,00 | non | 56776 | 1,27 | oui |
| 01/11/2025 | samedi | 17 | Autre | 0,10 | non | 36568 | 1,34 | non (jour férié) |
| 04/11/2025 | mardi | 21 | Ligue des champions | 0,00 | non | 57480 | 1,28 | oui |
| 22/11/2025 | samedi | 21 | Autre | 0,10 | non | 44610 | 1,36 | oui |
| 26/11/2025 | mercredi | 21 | Ligue des champions | 0,00 | non | 59150 | 1,33 | oui |
| 06/12/2025 | samedi | 21 | Autre | 0,30 | non | 48189 | 1,47 | oui |
| 04/01/2026 | dimanche | 20 | Autre | 0,00 | non | 28268 | 1,54 | oui |
| 12/01/2026 | lundi | 21 | Autre | 4,80 | oui | 52778 | 1,26 | oui |
| 16/01/2026 | vendredi | 21 | Autre | 1,30 | oui | 55687 | 1,24 | oui |
| 28/01/2026 | mercredi | 21 | Ligue des champions | 0,00 | non | 58522 | 1,31 | oui |
| 08/02/2026 | dimanche | 20 | Autre | 0,00 | non | 32326 | 1,38 | oui |
| 21/02/2026 | samedi | 21 | Autre | 0,10 | non | 41981 | 1,54 | oui |
| 25/02/2026 | mercredi | 21 | Ligue des champions | 0,00 | non | 48047 | 1,47 | oui |
| 06/03/2026 | vendredi | 20 | Autre | 0,00 | non | 46557 | 1,49 | oui |
| 11/03/2026 | mercredi | 21 | Ligue des champions | 0,00 | non | 49765 | 1,12 | oui |
| 03/04/2026 | vendredi | 20 | Autre | 0,50 | non | 56613 | 1,26 | oui |
| 08/04/2026 | mercredi | 21 | Ligue des champions | 0,00 | non | 58562 | 1,31 | oui |
| 19/04/2026 | dimanche | 20 | Autre | 0,00 | non | 31136 | 1,70 | oui |
| 20/04/2026 | lundi | 21 | Autre | 0,00 | non | 37573 | 1,08 | oui |
| 28/04/2026 | mardi | 21 | Ligue des champions | 0,00 | non | 50036 | 1,41 | oui |
| 02/05/2026 | samedi | 17 | Autre | 1,50 | oui | 35673 | 1,31 | oui |
| 10/05/2026 | dimanche | 21 | Autre | 7,50 | oui | 30468 | 1,30 | oui |

Ligue des champions (8 matchs) : ratio médian 1,31 ; autres compétitions (16 matchs) : 1,37 ; écart non significatif (Mann-Whitney p = 0,383).
Match à 20 h ou plus tard (22) : ratio médian 1,32 ; avant 20 h (2) : 1,38 ; écart non significatif (p = 0,797).

## 5. Robustesse : l'effet de la pluie change-t-il selon les choix ?

| scénario | matchs secs | matchs pluvieux | ratio médian sec | ratio médian pluie | écart de médianes | p (permutation) |
|---|---|---|---|---|---|---|
| Tous les matchs | 22 | 4 | 1,35 | 1,28 | -0,07 | 0,334 |
| Échantillon ordinaire (référence) | 20 | 4 | 1,37 | 1,28 | -0,09 | 0,251 |
| Ordinaire, sans le match du 20/04 (douteux) | 19 | 4 | 1,38 | 1,28 | -0,10 | 0,149 |
| Ordinaire, matchs à 20 h ou plus tard | 19 | 3 | 1,36 | 1,26 | -0,10 | 0,294 |
| Ordinaire, hors Ligue des champions | 12 | 4 | 1,43 | 1,28 | -0,15 | 0,128 |

## 6. Régression avec interaction match × pluie

Modèle (échantillon ordinaire, écarts-types robustes HC3) : `ratio ~ match + pluie + match×pluie + température du soir + vacances`.

| variable | coef | écart-type | t | p | IC 95 % bas | IC 95 % haut |
|---|---|---|---|---|---|---|
| constante | 1,007 | 0,010 | 95,972 | < 0,001 | 0,986 | 1,028 |
| match | 0,352 | 0,034 | 10,322 | < 0,001 | 0,285 | 0,419 |
| pluie (hors match) | -0,012 | 0,016 | -0,749 | 0,454 | -0,043 | 0,019 |
| match × pluie | -0,077 | 0,039 | -1,984 | 0,048 | -0,154 | -0,001 |
| température du soir (centrée) | 0,002 | 0,001 | 1,501 | 0,134 | -0,001 | 0,005 |
| vacances | 0,040 | 0,018 | 2,186 | 0,030 | 0,004 | 0,076 |

Le coefficient d'interaction mesure l'effet de la pluie *en plus* de celui observé hors match : −8 points (IC 95 % [-0,15 ; 0,00], p = 0,048). Il repose sur 4 matchs pluvieux, donc la p-valeur dépend beaucoup du test choisi : 0,251 en permutation exacte et 0,097 en Mann-Whitney (section 3), contre 0,048 ici. Ces valeurs sont de part et d'autre du seuil de 5 % : l'indice d'un effet négatif de la pluie existe, mais il n'est pas établi.

## 7. Taille d'échantillon : peut-on conclure ?

- Dispersion du ratio les soirs de match secs : écart-type 0,149.
- Avec 4 matchs pluvieux contre 20 secs, l'écart minimal détectable (test à 5 %, puissance 80 %) est de **23 points** de ratio.
- Pour détecter l'écart observé (−9 points) en gardant la même part de soirs pluvieux (17 %), il faudrait environ **149 matchs** (contre 24 ici).
- Un écart non significatif avec si peu de matchs pluvieux ne prouve donc pas l'absence d'effet : l'échantillon ne permet pas de trancher.

## 8. Jours à vérifier

Jours **hors match** avec un ratio ≥ 1,35 : événements non référencés possibles.

| JOUR | jour | ratio | pluie soir (mm) | après la fin du fichier d'événements |
|---|---|---|---|---|
| 18/07/2025 | vendredi | 1,39 | 0,00 | non |
| 12/04/2026 | dimanche | 1,46 | 0,00 | oui |
| 22/04/2026 | mercredi | 1,56 | 0,00 | oui |
| 24/05/2026 | dimanche | 1,70 | 0,00 | oui |
| 30/05/2026 | samedi | 1,82 | 0,30 | oui |
| 31/05/2026 | dimanche | 1,77 | 0,00 | oui |

5 de ces jours tombent après le 31/12/2025, date de fin de `evenements_2025.csv` (point B de `docs/AVANT_APRES.md`) : compléter ce fichier pour le premier semestre 2026 permettra de les écarter de la référence.

Match du 20/04/2026 : ratio 1,08, sans pic d'affluence, le lendemain d'un autre match (point A). La ligne « sans le match du 20/04 » du tableau de robustesse en tient compte.

## Graphiques

- `figures/01_ratio_par_groupe.png` : ratio selon match / pluie
- `figures/02_chronologie.png` : ratio jour par jour, matchs et événements
- `figures/03_pluie_vs_ratio.png` : quantité de pluie et ratio
- `figures/04_matchs_competition_horaire.png` : matchs selon compétition et horaire
