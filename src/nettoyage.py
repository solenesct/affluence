"""
Construit le jeu de données journalier de la zone du Parc des Princes
à partir des fichiers bruts de data/raw/.

Sortie : data/processed/dataset_affluence_parc_journalier.csv
         (une ligne par jour, cible + variables explicatives)

Usage (depuis le dossier projet/) :
    python src/nettoyage.py

La démarche détaillée et commentée se trouve dans notebooks/01_traitement_donnees.ipynb.
"""
from pathlib import Path

import pandas as pd

# --- Chemins -----------------------------------------------------------------
# Les chemins sont calculés à partir de l'emplacement du script : il fonctionne
# quel que soit le dossier depuis lequel on le lance.
RACINE = Path(__file__).resolve().parents[1]
RAW = RACINE / "data" / "raw"
SORTIE = RACINE / "data" / "processed" / "dataset_affluence_parc_journalier.csv"

# --- Paramètres de l'étude ---------------------------------------------------
DEBUT, FIN = "2025-07-01", "2026-06-30"

# Libellés tels qu'ils apparaissent dans les fichiers IDFM (abrégés).
# Une recherche sur "Porte de Saint-Cloud" ne trouverait rien.
STATIONS_PARC = ["PTE ST-CLOUD", "PTE D'AUTEUIL", "EXELMANS", "M.ANGE-AUTEUIL", "BOULOGNE-J.J."]

# Lieux desservis par les mêmes stations : leurs événements gonflent l'affluence
# et doivent être exclus des jours "normaux" servant de référence.
LIEUX_PROCHES = ["Parc des Princes", "Stade Jean-Bouin", "Stade Roland-Garros"]

SEUIL_PLUIE_MM = 1.0           # au-delà, la pluie est perceptible : soir dit "pluvieux"
HEURES_SOIR_METEO = (17, 23)   # pluie qui peut influencer un match du soir
HEURES_SOIR_PROFIL = (19, 23)  # tranche où se concentre l'affluence d'un match


def charger_validations():
    """Concatène les 4 trimestres après harmonisation des types et des modalités."""
    # Lecture en texte (dtype=str) : selon le trimestre, un même code est écrit
    # "100" ou "100.0". On contrôle d'abord, on convertit ensuite.
    morceaux = [pd.read_csv(f, sep=";", encoding="utf-8-sig", dtype=str)
                for f in sorted(RAW.glob("*nombre-validations-par-jour*.csv"))]
    v = pd.concat(morceaux, ignore_index=True)

    # Conversion explicite. Int64 (avec majuscule) accepte les valeurs manquantes,
    # contrairement à int64.
    v["JOUR"] = pd.to_datetime(v["JOUR"])
    for col in ["CODE_STIF_TRNS", "CODE_STIF_RES", "CODE_STIF_ARRET", "ID_ZDC", "NB_VALD"]:
        v[col] = pd.to_numeric(v[col], errors="coerce").astype("Int64")

    # Même catégorie écrite sans accent dans le fichier du T4.
    v["CATEGORIE_TITRE"] = v["CATEGORIE_TITRE"].replace(
        {"Contrat Solidarite Transport": "Contrat Solidarité Transport"})

    # Contrôle qualité : chaque jour de la période doit être présent.
    manquants = pd.date_range(DEBUT, FIN).difference(v.JOUR.unique())
    if len(manquants):
        raise ValueError(f"{len(manquants)} jours sans validations : {list(manquants[:5])}...")
    return v


def ajouter_calendrier(zone):
    """Ajoute jour de semaine, mois, jours fériés et vacances scolaires (zone C)."""
    feries = pd.read_csv(RAW / "jours_feries_metropole.csv", parse_dates=["date"])

    # Paris est en zone C. Les lignes "Enseignants" ont des dates légèrement
    # différentes de celles des élèves : on ne garde que ces dernières.
    cal = pd.read_csv(RAW / "fr-en-calendrier-scolaire.csv", sep=";")
    cal = cal[(cal["Zones"] == "Zone C") & (cal["Population"] != "Enseignants")].copy()

    # Les dates sont en UTC ("2025-10-17T22:00:00+00:00" = 18 octobre à Paris).
    # Sans conversion, chaque période de vacances serait décalée d'un jour.
    for c in ["Date de début", "Date de fin"]:
        cal[c] = (pd.to_datetime(cal[c], utc=True).dt.tz_convert("Europe/Paris")
                  .dt.tz_localize(None).dt.normalize())
    cal = cal.drop_duplicates(["Description", "Date de début"])

    # Transformation des périodes (début, fin) en liste de jours.
    jours_vacances = set()
    for _, r in cal.iterrows():
        jours_vacances.update(pd.date_range(r["Date de début"], r["Date de fin"]))

    zone["jour_semaine"] = zone.index.dayofweek   # 0 = lundi, 6 = dimanche
    zone["mois"] = zone.index.month
    zone["ferie"] = zone.index.isin(feries.date)
    zone["vacances"] = zone.index.isin(list(jours_vacances))
    return zone


def ajouter_meteo(zone):
    """Ajoute la pluie (journée et soirée) et la température du soir."""
    # Le fichier Open-Meteo commence par 3 lignes de métadonnées (coordonnées, altitude).
    met = pd.read_csv(RAW / "meteo_parc_des_princes_2025-07_2026-06.csv",
                      skiprows=3, parse_dates=["time"])
    met.columns = ["time", "temperature", "precipitation", "pluie", "code_meteo"]

    # Garde-fou : c'était le problème bloquant de la version initiale
    # (fichier limité à 2025, donc 17 matchs sans météo).
    if met.time.min() > pd.Timestamp(DEBUT) or met.time.max() < pd.Timestamp(FIN):
        raise ValueError("Le fichier météo ne couvre pas toute la période étudiée")

    # Données horaires -> agrégation par jour. On distingue la pluie du soir :
    # une averse à 8h n'a pas d'effet sur un match à 21h.
    met["date"] = met.time.dt.normalize()
    soir = met[met.time.dt.hour.between(*HEURES_SOIR_METEO)]
    meteo_jour = pd.DataFrame({
        "pluie_jour_mm": met.groupby("date").precipitation.sum(),
        "pluie_soir_mm": soir.groupby("date").precipitation.sum(),
        "temp_soir": soir.groupby("date").temperature.mean(),
    })
    meteo_jour["soir_pluvieux"] = meteo_jour.pluie_soir_mm >= SEUIL_PLUIE_MM
    return zone.join(meteo_jour)


def ajouter_evenements(zone):
    """Ajoute les matchs au Parc des Princes et les événements concurrents."""
    matchs = pd.read_csv(RAW / "matchs_paris_2025_2026.csv", sep=";", parse_dates=["date"])
    matchs["heure"] = matchs.heure_coup_envoi.str[:2].astype(int)   # "21:00" -> 21
    matchs_parc = matchs[matchs.stade == "Parc des Princes"]

    # Événements des autres lieux proches (Jean-Bouin, Roland-Garros).
    evts = pd.read_csv(RAW / "evenements_2025.csv", sep=";", parse_dates=["date"])
    autres = evts[evts.lieu.isin(LIEUX_PROCHES) & (evts.lieu != "Parc des Princes")]

    zone["match_parc"] = zone.index.isin(matchs_parc.date)
    # Un match hors Parc des Princes (ex. Jean-Bouin) compte aussi comme événement concurrent.
    zone["autre_evenement_proche"] = (zone.index.isin(autres.date)
                                      | zone.index.isin(matchs[matchs.stade != "Parc des Princes"].date))

    # Jointure sur la date : les jours sans match reçoivent des valeurs manquantes.
    zone = zone.join(matchs_parc.set_index("date")[["competition", "heure"]])
    zone["ligue_champions"] = zone.competition.str.contains("champions", na=False)
    zone["heure"] = zone["heure"].fillna(0).astype(int)   # 0 = pas de match
    return zone


def ajouter_reference(zone):
    """Ratio = validations / médiane des jours comparables sans événement.

    Le calendrier pèse plus lourd que les matchs (un dimanche : -50 %, août : -55 %).
    Comparer chaque jour à des jours équivalents neutralise cet effet :
    un ratio de 1,30 signifie +30 % par rapport à un jour normal du même type.
    """
    # Jours "normaux" : sans match, sans événement concurrent, non fériés.
    normal = zone[~zone.match_parc & ~zone.autre_evenement_proche & ~zone.ferie]

    # Médiane plutôt que moyenne : moins sensible aux jours atypiques (grèves, fermetures).
    reference = normal.groupby(["jour_semaine", "vacances"]).validations.median().rename("reference")
    zone = zone.join(reference, on=["jour_semaine", "vacances"])
    zone["ratio"] = zone.validations / zone.reference
    return zone


def cat_jour(d, vac, fer):
    """Type de jour au format IDFM, pour l'associer aux profils horaires.

    DIJFP : dimanche ou férié | SAHV / SAVS : samedi hors / en vacances
    JOHV / JOVS : jour ouvré hors / en vacances
    """
    if fer or d.dayofweek == 6:
        return "DIJFP"
    if d.dayofweek == 5:
        return "SAVS" if vac else "SAHV"
    return "JOVS" if vac else "JOHV"


def ajouter_estimation_soir(zone):
    """Estime les validations du soir (19h-0h) à partir des profils horaires.

    Limite : les profils sont des moyennes trimestrielles par type de jour.
    L'estimation suit le volume journalier mais ne capte pas le pic propre à un match.
    """
    # Le trimestre est déduit du nom de fichier ("...-1er-trimestre.csv" -> "1er").
    prof = pd.concat([pd.read_csv(f, sep=";", encoding="utf-8-sig")
                      .assign(trimestre=f.name.split("-trimestre")[0].split("-")[-1])
                      for f in RAW.glob("*profils-horaires*.csv")])

    # "ND" = tranche horaire non définie : inutilisable.
    prof = prof[prof.LIBELLE_ARRET.isin(STATIONS_PARC) & (prof.TRNC_HORR_60 != "ND")]
    prof["heure"] = prof.TRNC_HORR_60.str.split("H").str[0].astype(int)   # "19H-20H" -> 19

    # Part du soir = somme des % de 19h à 0h, par trimestre et station,
    # puis moyenne par type de jour. Division par 100 : % -> proportion.
    part_soir = (prof[prof.heure.between(*HEURES_SOIR_PROFIL)]
                 .groupby(["trimestre", "CAT_JOUR", "LIBELLE_ARRET"]).Pourcentage_validations.sum()
                 .groupby("CAT_JOUR").mean() / 100)

    zone["cat_jour"] = [cat_jour(d, vac, fer)
                        for d, vac, fer in zip(zone.index, zone.vacances, zone.ferie)]
    zone["validations_soir_estimees"] = zone.validations * zone.cat_jour.map(part_soir)
    return zone


def main():
    # 1. Validations des 5 stations, sommées par jour (une ligne = un jour).
    v = charger_validations()
    zone = (v[v.LIBELLE_ARRET.isin(STATIONS_PARC)].groupby("JOUR").NB_VALD.sum()
            .rename("validations").to_frame())

    # 2. Enrichissement successif. L'ordre compte : la référence a besoin du
    #    calendrier et des événements, l'estimation du soir a besoin du calendrier.
    zone = ajouter_calendrier(zone)
    zone = ajouter_meteo(zone)
    zone = ajouter_evenements(zone)
    zone = ajouter_reference(zone)
    zone = ajouter_estimation_soir(zone)

    # 3. Export. Attention pour la modélisation : "validations" et
    #    "validations_soir_estimees" sont calculées à partir de la cible "ratio" ;
    #    les utiliser comme variables explicatives serait une fuite de données.
    colonnes = ["validations", "ratio", "validations_soir_estimees", "jour_semaine", "mois", "ferie",
                "vacances", "cat_jour", "pluie_jour_mm", "pluie_soir_mm", "temp_soir", "soir_pluvieux",
                "match_parc", "ligue_champions", "heure", "autre_evenement_proche"]
    SORTIE.parent.mkdir(parents=True, exist_ok=True)
    zone[colonnes].to_csv(SORTIE)

    # 4. Résumé de contrôle affiché à l'écran.
    m = zone[zone.match_parc]
    print(f"Jeu de données : {len(zone)} jours -> {SORTIE.relative_to(RACINE)}")
    print(f"Matchs au Parc : {len(m)} dont {int(m.soir_pluvieux.sum())} sous la pluie")
    print(f"Ratio médian jours de match : {m.ratio.median():.2f}")


if __name__ == "__main__":
    main()
