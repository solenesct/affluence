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

RACINE = Path(__file__).resolve().parents[1]
RAW = RACINE / "data" / "raw"
SORTIE = RACINE / "data" / "processed" / "dataset_affluence_parc_journalier.csv"
DEBUT, FIN = "2025-07-01", "2026-06-30"

STATIONS_PARC = ["PTE ST-CLOUD", "PTE D'AUTEUIL", "EXELMANS", "M.ANGE-AUTEUIL", "BOULOGNE-J.J."]
LIEUX_PROCHES = ["Parc des Princes", "Stade Jean-Bouin", "Stade Roland-Garros"]
SEUIL_PLUIE_MM = 1.0          # pluie perceptible sur la soirée
HEURES_SOIR_METEO = (17, 23)  # fenêtre de pluie considérée
HEURES_SOIR_PROFIL = (19, 23) # fenêtre d'affluence estimée


def charger_validations():
    """Concatène les 4 trimestres après harmonisation des types et des modalités."""
    morceaux = [pd.read_csv(f, sep=";", encoding="utf-8-sig", dtype=str)
                for f in sorted(RAW.glob("*nombre-validations-par-jour*.csv"))]
    v = pd.concat(morceaux, ignore_index=True)
    v["JOUR"] = pd.to_datetime(v["JOUR"])
    for col in ["CODE_STIF_TRNS", "CODE_STIF_RES", "CODE_STIF_ARRET", "ID_ZDC", "NB_VALD"]:
        v[col] = pd.to_numeric(v[col], errors="coerce").astype("Int64")
    v["CATEGORIE_TITRE"] = v["CATEGORIE_TITRE"].replace(
        {"Contrat Solidarite Transport": "Contrat Solidarité Transport"})

    manquants = pd.date_range(DEBUT, FIN).difference(v.JOUR.unique())
    if len(manquants):
        raise ValueError(f"{len(manquants)} jours sans validations : {list(manquants[:5])}...")
    return v


def ajouter_calendrier(zone):
    feries = pd.read_csv(RAW / "jours_feries_metropole.csv", parse_dates=["date"])

    cal = pd.read_csv(RAW / "fr-en-calendrier-scolaire.csv", sep=";")
    cal = cal[(cal["Zones"] == "Zone C") & (cal["Population"] != "Enseignants")].copy()
    for c in ["Date de début", "Date de fin"]:   # dates fournies en UTC
        cal[c] = (pd.to_datetime(cal[c], utc=True).dt.tz_convert("Europe/Paris")
                  .dt.tz_localize(None).dt.normalize())
    cal = cal.drop_duplicates(["Description", "Date de début"])
    jours_vacances = set()
    for _, r in cal.iterrows():
        jours_vacances.update(pd.date_range(r["Date de début"], r["Date de fin"]))

    zone["jour_semaine"] = zone.index.dayofweek
    zone["mois"] = zone.index.month
    zone["ferie"] = zone.index.isin(feries.date)
    zone["vacances"] = zone.index.isin(list(jours_vacances))
    return zone


def ajouter_meteo(zone):
    met = pd.read_csv(RAW / "meteo_parc_des_princes_2025-07_2026-06.csv", skiprows=3, parse_dates=["time"])
    met.columns = ["time", "temperature", "precipitation", "pluie", "code_meteo"]
    if met.time.min() > pd.Timestamp(DEBUT) or met.time.max() < pd.Timestamp(FIN):
        raise ValueError("Le fichier météo ne couvre pas toute la période étudiée")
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
    matchs = pd.read_csv(RAW / "matchs_paris_2025_2026.csv", sep=";", parse_dates=["date"])
    matchs["heure"] = matchs.heure_coup_envoi.str[:2].astype(int)
    matchs_parc = matchs[matchs.stade == "Parc des Princes"]

    evts = pd.read_csv(RAW / "evenements_2025.csv", sep=";", parse_dates=["date"])
    autres = evts[evts.lieu.isin(LIEUX_PROCHES) & (evts.lieu != "Parc des Princes")]

    zone["match_parc"] = zone.index.isin(matchs_parc.date)
    zone["autre_evenement_proche"] = (zone.index.isin(autres.date)
                                      | zone.index.isin(matchs[matchs.stade != "Parc des Princes"].date))
    zone = zone.join(matchs_parc.set_index("date")[["competition", "heure"]])
    zone["ligue_champions"] = zone.competition.str.contains("champions", na=False)
    zone["heure"] = zone["heure"].fillna(0).astype(int)   # 0 = pas de match
    return zone


def ajouter_reference(zone):
    """Ratio = validations / médiane des jours comparables sans événement."""
    normal = zone[~zone.match_parc & ~zone.autre_evenement_proche & ~zone.ferie]
    reference = normal.groupby(["jour_semaine", "vacances"]).validations.median().rename("reference")
    zone = zone.join(reference, on=["jour_semaine", "vacances"])
    zone["ratio"] = zone.validations / zone.reference
    return zone


def cat_jour(d, vac, fer):
    if fer or d.dayofweek == 6:
        return "DIJFP"
    if d.dayofweek == 5:
        return "SAVS" if vac else "SAHV"
    return "JOVS" if vac else "JOHV"


def ajouter_estimation_soir(zone):
    prof = pd.concat([pd.read_csv(f, sep=";", encoding="utf-8-sig")
                      .assign(trimestre=f.name.split("-trimestre")[0].split("-")[-1])
                      for f in RAW.glob("*profils-horaires*.csv")])
    prof = prof[prof.LIBELLE_ARRET.isin(STATIONS_PARC) & (prof.TRNC_HORR_60 != "ND")]
    prof["heure"] = prof.TRNC_HORR_60.str.split("H").str[0].astype(int)
    part_soir = (prof[prof.heure.between(*HEURES_SOIR_PROFIL)]
                 .groupby(["trimestre", "CAT_JOUR", "LIBELLE_ARRET"]).Pourcentage_validations.sum()
                 .groupby("CAT_JOUR").mean() / 100)
    zone["cat_jour"] = [cat_jour(d, vac, fer) for d, vac, fer in zip(zone.index, zone.vacances, zone.ferie)]
    zone["validations_soir_estimees"] = zone.validations * zone.cat_jour.map(part_soir)
    return zone


def main():
    v = charger_validations()
    zone = (v[v.LIBELLE_ARRET.isin(STATIONS_PARC)].groupby("JOUR").NB_VALD.sum()
            .rename("validations").to_frame())
    zone = ajouter_calendrier(zone)
    zone = ajouter_meteo(zone)
    zone = ajouter_evenements(zone)
    zone = ajouter_reference(zone)
    zone = ajouter_estimation_soir(zone)

    colonnes = ["validations", "ratio", "validations_soir_estimees", "jour_semaine", "mois", "ferie",
                "vacances", "cat_jour", "pluie_jour_mm", "pluie_soir_mm", "temp_soir", "soir_pluvieux",
                "match_parc", "ligue_champions", "heure", "autre_evenement_proche"]
    SORTIE.parent.mkdir(parents=True, exist_ok=True)
    zone[colonnes].to_csv(SORTIE)

    m = zone[zone.match_parc]
    print(f"Jeu de données : {len(zone)} jours -> {SORTIE.relative_to(RACINE)}")
    print(f"Matchs au Parc : {len(m)} dont {int(m.soir_pluvieux.sum())} sous la pluie")
    print(f"Ratio médian jours de match : {m.ratio.median():.2f}")


if __name__ == "__main__":
    main()
