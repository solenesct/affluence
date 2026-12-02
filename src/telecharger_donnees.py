"""
Télécharge les données brutes du projet
« Affluence du métro parisien les soirs de match » (période : 01/07/2025 -> 30/06/2026).

Les fichiers sont enregistrés dans data/raw/ avec les noms attendus par nettoyage.py.

Usage (depuis le dossier projet/) :
    python src/telecharger_donnees.py

Corrections par rapport à la version initiale :
- dossier de destination : data/raw/ (et non le dossier courant) ;
- météo : coordonnées du Parc des Princes (48.84, 2.25) au lieu de (48.89, 2.29),
  et nom de fichier explicite indiquant la période couverte ;
- profil horaire T4 : nom harmonisé avec les trois autres trimestres ;
- le script échoue clairement si un fichier obligatoire n'a pas pu être obtenu.
"""
from pathlib import Path

import pandas as pd
import requests

# Chemins calculés depuis l'emplacement du script : indépendants du dossier de lancement.
RACINE = Path(__file__).resolve().parents[1]
DOSSIER = RACINE / "data" / "raw"

DEBUT, FIN = "2025-07-01", "2026-06-30"
PARC_DES_PRINCES = (48.84, 2.25)   # latitude, longitude du stade (point de mesure météo)

# API du portail Open Data d'Île-de-France Mobilités
PORTAIL = "https://data.iledefrance-mobilites.fr/api/explore/v2.1/catalog/datasets"
TRIMESTRES = ["1er", "2eme", "3eme", "4eme"]

# Noms de fichiers fixes : nettoyage.py les retrouve par motif ("*nombre-validations-par-jour*").
# Un nom ne doit jamais commencer par "-" (interprété comme une option en terminal).
NOMS_VALIDATIONS = {
    "1er": "1er-trimestre-validations-reseau-ferre-nombre-validations-par-jour.csv",
    "2eme": "2eme-trimestre-validations-reseau-ferre-nombre-validations-par-jour-2eme-trimestre.csv",
    "3eme": "3eme-trimestre-validations-reseau-ferre-nombre-validations-par-jour.csv",
    "4eme": "4eme-trimestre-validations-reseau-ferre-nombre-validations-par-jour.csv",
}
NOM_PROFIL = "validations-reseau-ferre-profils-horaires-par-jour-type-{t}-trimestre.csv"
NOM_METEO = "meteo_parc_des_princes_2025-07_2026-06.csv"

# Liste des fichiers non obtenus : le script s'arrête en erreur à la fin s'il n'est pas vide,
# plutôt que de laisser croire que tout s'est bien passé.
echecs = []


def telecharger(url, destination):
    """Télécharge une URL dans un fichier. Renvoie True en cas de succès."""
    try:
        r = requests.get(url, timeout=600)   # délai long : certains fichiers IDFM dépassent 30 Mo
        r.raise_for_status()                 # lève une erreur si le serveur répond 404, 500...
    except requests.RequestException as erreur:
        print(f"   échec : {erreur}")
        echecs.append(destination.name)
        return False
    destination.write_bytes(r.content)
    print(f"   OK ({len(r.content) / 1e6:.1f} Mo)")
    return True


def telecharger_idfm(jeu, destination):
    # use_labels=true : mêmes noms de colonnes que l'export manuel (JOUR, NB_VALD...)
    url = f"{PORTAIL}/{jeu}/exports/csv?delimiter=%3B&use_labels=true"
    print(f" - {destination.name}  [{jeu}]")
    return telecharger(url, destination)


def main():
    DOSSIER.mkdir(parents=True, exist_ok=True)

    # 1. Validations par jour (un fichier par trimestre). Le nom du jeu IDFM peut
    #    contenir l'année : on essaie plusieurs noms et on garde celui dont les dates
    #    tombent dans la période étudiée.
    print("1. Validations par jour")
    for t in TRIMESTRES:
        base = f"validations-reseau-ferre-nombre-validations-par-jour-{t}-trimestre"
        fichier = DOSSIER / NOMS_VALIDATIONS[t]
        trouve = False
        for jeu in [base, base + "-2025", base + "-2026"]:
            if not telecharger_idfm(jeu, fichier):
                continue
            # Vérification du contenu : un fichier peut se télécharger sans erreur
            # mais correspondre à une autre année.
            jours = pd.to_datetime(pd.read_csv(fichier, sep=";", encoding="utf-8-sig", usecols=["JOUR"])["JOUR"])
            print(f"   période : {jours.min().date()} -> {jours.max().date()}")
            if jours.min() >= pd.Timestamp(DEBUT) and jours.max() <= pd.Timestamp(FIN):
                trouve = True
                break
        if not trouve:
            echecs.append(fichier.name)
            print(f"   aucun fichier valide pour le {t} trimestre : téléchargement manuel nécessaire")

    # 2. Profils horaires par jour type (pas de colonne de date : année à vérifier sur le portail)
    print("2. Profils horaires")
    for t in TRIMESTRES:
        telecharger_idfm(f"validations-reseau-ferre-profils-horaires-par-jour-type-{t}-trimestre",
                         DOSSIER / NOM_PROFIL.format(t=t))

    # 3. Météo horaire au Parc des Princes, sur la période étudiée
    print("3. Météo")
    lat, lon = PARC_DES_PRINCES
    print(f" - {NOM_METEO}")
    telecharger("https://archive-api.open-meteo.com/v1/archive"
                f"?latitude={lat}&longitude={lon}&start_date={DEBUT}&end_date={FIN}"
                "&hourly=temperature_2m,precipitation,rain,weather_code"
                "&timezone=Europe%2FParis&format=csv",
                DOSSIER / NOM_METEO)

    # 4. Jours fériés de métropole
    print("4. Jours fériés")
    try:
        r = requests.get("https://calendrier.api.gouv.fr/jours-feries/metropole.json", timeout=60)
        r.raise_for_status()
        feries = pd.DataFrame(list(r.json().items()), columns=["date", "nom_jour_ferie"])
        feries["annee"] = feries["date"].str[:4].astype(int)
        feries["zone"] = "Métropole"
        feries[["date", "annee", "zone", "nom_jour_ferie"]].sort_values("date") \
            .to_csv(DOSSIER / "jours_feries_metropole.csv", index=False)
        print(f"   OK ({len(feries)} jours fériés)")
    except requests.RequestException as erreur:
        print(f"   échec : {erreur}")
        echecs.append("jours_feries_metropole.csv")

    # 5. Calendrier scolaire (le filtre zone C est appliqué dans nettoyage.py)
    print("5. Calendrier scolaire")
    telecharger("https://data.education.gouv.fr/api/explore/v2.1/catalog/datasets/"
                "fr-en-calendrier-scolaire/exports/csv?delimiter=%3B&use_labels=true",
                DOSSIER / "fr-en-calendrier-scolaire.csv")

    # 6. Fichiers saisis à la main (pas de source téléchargeable)
    print("6. Fichiers saisis manuellement")
    for nom in ["matchs_paris_2025_2026.csv", "evenements_2025.csv"]:
        present = (DOSSIER / nom).exists()
        print(f" - {nom} : {'présent' if present else 'ABSENT, à placer dans data/raw/'}")
        if not present:
            echecs.append(nom)

    if echecs:
        raise SystemExit(f"\nFichiers manquants ou en échec : {echecs}")
    print("\nTerminé. Étape suivante : python src/nettoyage.py")


if __name__ == "__main__":
    main()
