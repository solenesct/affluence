#!/usr/bin/env python3
"""Analyse de l'affluence du métro les soirs de match au Parc des Princes.

Question du projet : un soir de match, la pluie modifie-t-elle l'affluence
dans les stations voisines ?

Entrée  : data/processed/dataset_affluence_parc_journalier.csv
          (produit par src/nettoyage.py, une ligne par jour)
Sorties : outputs/resume_analyse.md      rapport chiffré, lisible tel quel
          outputs/figures/*.png          graphiques
          outputs/tables/*.csv           tableaux détaillés

Usage :
    python src/analyse.py
    python src/analyse.py --data autre_fichier.csv --out autre_dossier

Dépendances : pandas, numpy, scipy, matplotlib (cf. requirements.txt).
La régression est faite à la main avec numpy (pas besoin de statsmodels).

Choix méthodologiques (voir aussi docs/AVANT_APRES.md) :
- La variable étudiée est `ratio` : validations du jour / médiane des jours
  comparables sans événement. 1,30 signifie +30 %.
- « Échantillon ordinaire » : on retire les jours où le ratio n'est pas
  comparable (jours fériés, août, fermetures de stations, événement
  concurrent). Les résultats sur tous les jours sont donnés à côté.
- Avec très peu de matchs pluvieux, on utilise des tests exacts ou par
  rééchantillonnage plutôt que des approximations asymptotiques.
"""

from __future__ import annotations

import argparse
import itertools
import math
from pathlib import Path

import matplotlib

matplotlib.use("Agg")  # pas d'écran nécessaire
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from scipy import stats

RACINE = Path(__file__).resolve().parents[1]
DATA_PAR_DEFAUT = RACINE / "data" / "processed" / "dataset_affluence_parc_journalier.csv"
SORTIE_PAR_DEFAUT = RACINE / "outputs"

GRAINE = 42
JOURS_FR = ["lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche"]

# Jours dont le ratio n'est pas interprétable (point C de docs/AVANT_APRES.md)
JOURS_ANORMAUX = [pd.Timestamp("2025-09-18")]
# Match à vérifier sur psg.fr (point A de docs/AVANT_APRES.md)
MATCH_DOUTEUX = pd.Timestamp("2026-04-20")
# Le fichier d'événements concurrents s'arrête à cette date (point B)
FIN_FICHIER_EVENEMENTS = pd.Timestamp("2025-12-31")
# Un jour hors match avec un ratio au-dessus de ce seuil est signalé
SEUIL_PIC = 1.35

ORDRE_GROUPES = [
    "Hors match, soir sec",
    "Hors match, soir pluvieux",
    "Match, soir sec",
    "Match, soir pluvieux",
]


# --------------------------------------------------------------------------
# Mise en forme
# --------------------------------------------------------------------------
def fr(x: float, nd: int = 2) -> str:
    """Nombre au format français (virgule décimale)."""
    if x is None or (isinstance(x, float) and np.isnan(x)):
        return "—"
    if round(x, nd) == 0:  # évite « -0,00 »
        x = 0.0
    return f"{x:.{nd}f}".replace(".", ",")


def pct(ratio: float) -> str:
    """1,32 -> '+32 %'."""
    return f"{(ratio - 1) * 100:+.0f} %".replace("+", "+").replace("-", "−")


def pts(delta: float) -> str:
    """Écart de ratio en points de pourcentage : -0,07 -> '−7 points'."""
    return f"{delta * 100:+.0f} points".replace("-", "−")


def fmt_p(p: float) -> str:
    if p < 0.001:
        return "< 0,001"
    return fr(p, 3)


def verdict(p: float, seuil: float = 0.05) -> str:
    return "significatif" if p < seuil else "non significatif"


def md_table(df: pd.DataFrame, nd: int = 2) -> str:
    colonnes = list(df.columns)
    lignes = [
        "| " + " | ".join(map(str, colonnes)) + " |",
        "|" + "|".join("---" for _ in colonnes) + "|",
    ]
    for _, ligne in df.iterrows():
        cellules = []
        for v in ligne:
            if isinstance(v, (float, np.floating)):
                cellules.append(fr(float(v), nd))
            elif isinstance(v, pd.Timestamp):
                cellules.append(v.strftime("%d/%m/%Y"))
            else:
                cellules.append(str(v))
        lignes.append("| " + " | ".join(cellules) + " |")
    return "\n".join(lignes)


class Rapport:
    """Accumule les lignes du rapport markdown et les affiche au fil de l'eau."""

    def __init__(self) -> None:
        self.lignes: list[str] = []

    def ajouter(self, texte: str = "") -> None:
        self.lignes.append(texte)
        print(texte)

    def titre(self, texte: str, niveau: int = 2) -> None:
        self.ajouter()
        self.ajouter("#" * niveau + " " + texte)
        self.ajouter()

    def ecrire(self, chemin: Path) -> None:
        chemin.write_text("\n".join(self.lignes) + "\n", encoding="utf-8")


# --------------------------------------------------------------------------
# Chargement et préparation
# --------------------------------------------------------------------------
def _en_bool(serie: pd.Series) -> pd.Series:
    if serie.dtype == bool:
        return serie
    return serie.astype(str).str.strip().str.lower().map({"true": True, "false": False}).astype(bool)


def charger(chemin: Path) -> pd.DataFrame:
    if not chemin.exists():
        raise SystemExit(
            f"Fichier introuvable : {chemin}\n"
            "Lancez d'abord : python src/nettoyage.py"
        )
    df = pd.read_csv(chemin, parse_dates=["JOUR"])
    for col in ["ferie", "vacances", "soir_pluvieux", "match_parc", "ligue_champions", "autre_evenement_proche"]:
        df[col] = _en_bool(df[col])
    df = df.sort_values("JOUR").reset_index(drop=True)

    df["jour_nom"] = df["jour_semaine"].map(lambda i: JOURS_FR[int(i)])
    df["groupe"] = np.select(
        [
            df.match_parc & df.soir_pluvieux,
            df.match_parc & ~df.soir_pluvieux,
            ~df.match_parc & df.soir_pluvieux,
        ],
        ["Match, soir pluvieux", "Match, soir sec", "Hors match, soir pluvieux"],
        default="Hors match, soir sec",
    )
    return df


def marquer_echantillon(df: pd.DataFrame) -> pd.DataFrame:
    """Ajoute `exclu_motif` (vide si le jour est dans l'échantillon ordinaire)."""
    df = df.copy()
    df["exclu_motif"] = ""
    motifs = [
        (df.ferie, "jour férié"),
        (df.mois == 8, "août (creux estival)"),
        (df.JOUR.isin(JOURS_ANORMAUX), "fermeture de stations"),
        (df.autre_evenement_proche, "événement concurrent"),
    ]
    for condition, libelle in motifs:
        df.loc[condition & (df.exclu_motif == ""), "exclu_motif"] = libelle
    df["ordinaire"] = df.exclu_motif == ""
    return df


# --------------------------------------------------------------------------
# Outils statistiques
# --------------------------------------------------------------------------
def ic_bootstrap_diff_mediane(a, b, n_rep: int = 10_000, graine: int = GRAINE) -> tuple[float, float]:
    """IC à 95 % (percentiles) de médiane(a) − médiane(b)."""
    rng = np.random.default_rng(graine)
    a, b = np.asarray(a, float), np.asarray(b, float)
    med_a = np.median(rng.choice(a, size=(n_rep, a.size)), axis=1)
    med_b = np.median(rng.choice(b, size=(n_rep, b.size)), axis=1)
    bas, haut = np.percentile(med_a - med_b, [2.5, 97.5])
    return float(bas), float(haut)


def test_permutation(a, b, max_comb: int = 300_000, graine: int = GRAINE) -> tuple[float, float]:
    """Test de permutation bilatéral sur la différence de moyennes mean(a) − mean(b).

    Exact (toutes les combinaisons) si C(n, k) <= max_comb, sinon Monte-Carlo.
    Retourne (différence observée, p-valeur).
    """
    a, b = np.asarray(a, float), np.asarray(b, float)
    x = np.concatenate([a, b])
    n, k = x.size, a.size
    obs = a.mean() - b.mean()
    total = x.sum()
    n_comb = math.comb(n, k)

    if n_comb <= max_comb:
        extremes = 0
        for idx in itertools.combinations(range(n), k):
            s = x[list(idx)].sum()
            d = s / k - (total - s) / (n - k)
            if abs(d) >= abs(obs) - 1e-12:
                extremes += 1
        return float(obs), extremes / n_comb

    rng = np.random.default_rng(graine)
    n_rep = 100_000
    extremes = 0
    for _ in range(n_rep):
        perm = rng.permutation(x)
        d = perm[:k].mean() - perm[k:].mean()
        if abs(d) >= abs(obs) - 1e-12:
            extremes += 1
    return float(obs), (extremes + 1) / (n_rep + 1)


def mco_robuste(X: np.ndarray, y: np.ndarray, noms: list[str]) -> pd.DataFrame:
    """Moindres carrés ordinaires avec écarts-types robustes HC3.

    HC3 corrige les observations à fort levier (ici les 4 matchs pluvieux) ;
    HC1, plus courant, est trop optimiste quand un groupe compte très peu
    d'observations.
    """
    X, y = np.asarray(X, float), np.asarray(y, float)
    n, k = X.shape
    xtx_inv = np.linalg.inv(X.T @ X)
    beta = xtx_inv @ X.T @ y
    resid = y - X @ beta
    levier = np.einsum("ij,jk,ik->i", X, xtx_inv, X)
    xe = X * (resid / (1 - levier))[:, None]
    cov = xtx_inv @ (xe.T @ xe) @ xtx_inv
    se = np.sqrt(np.diag(cov))
    t = beta / se
    p = 2 * stats.t.sf(np.abs(t), df=n - k)
    crit = stats.t.ppf(0.975, df=n - k)
    return pd.DataFrame(
        {
            "coef": beta,
            "ecart_type": se,
            "t": t,
            "p": p,
            "ic95_bas": beta - crit * se,
            "ic95_haut": beta + crit * se,
        },
        index=noms,
    )


def _z(alpha: float = 0.05, puissance: float = 0.8) -> float:
    return stats.norm.ppf(1 - alpha / 2) + stats.norm.ppf(puissance)


def effet_minimal_detectable(sd: float, n1: int, n2: int) -> float:
    """Plus petit écart de moyennes détectable (test bilatéral 5 %, puissance 80 %)."""
    return _z() * sd * math.sqrt(1 / n1 + 1 / n2)


def matchs_necessaires(sd: float, delta: float, part_pluie: float) -> float:
    """Nombre total de matchs pour détecter `delta`, à part de matchs pluvieux constante."""
    return (_z() * sd / abs(delta)) ** 2 / (part_pluie * (1 - part_pluie))


# --------------------------------------------------------------------------
# Analyses
# --------------------------------------------------------------------------
def comparer_pluie(sec: np.ndarray, pluie: np.ndarray) -> dict:
    """Compare les ratios sec / pluvieux (médianes, test exact, Mann-Whitney)."""
    res = {
        "n_sec": int(sec.size),
        "n_pluie": int(pluie.size),
        "med_sec": float(np.median(sec)) if sec.size else np.nan,
        "med_pluie": float(np.median(pluie)) if pluie.size else np.nan,
        "moy_sec": float(np.mean(sec)) if sec.size else np.nan,
        "moy_pluie": float(np.mean(pluie)) if pluie.size else np.nan,
        "diff_med": np.nan,
        "diff_moy": np.nan,
        "p_perm": np.nan,
        "p_mw": np.nan,
        "ic_bas": np.nan,
        "ic_haut": np.nan,
    }
    if sec.size < 2 or pluie.size < 2:
        return res
    res["diff_med"] = res["med_pluie"] - res["med_sec"]
    res["diff_moy"], res["p_perm"] = test_permutation(pluie, sec)
    res["p_mw"] = float(stats.mannwhitneyu(pluie, sec, alternative="two-sided").pvalue)
    res["ic_bas"], res["ic_haut"] = ic_bootstrap_diff_mediane(pluie, sec)
    return res


def detail_matchs(df: pd.DataFrame) -> pd.DataFrame:
    m = df[df.match_parc].copy()
    m["competition"] = np.where(m.ligue_champions, "Ligue des champions", "Autre")
    m["pluie"] = np.where(m.soir_pluvieux, "oui", "non")
    m["dans_echantillon"] = np.where(m.ordinaire, "oui", "non (" + m.exclu_motif + ")")
    return m[
        ["JOUR", "jour_nom", "heure", "competition", "pluie_soir_mm", "pluie", "validations", "ratio", "dans_echantillon"]
    ].rename(columns={"jour_nom": "jour"})


def analyse_sensibilite(df: pd.DataFrame) -> pd.DataFrame:
    """Refait la comparaison pluie / sec sur les soirs de match dans plusieurs scénarios."""
    scenarios = {
        "Tous les matchs": df[df.match_parc],
        "Échantillon ordinaire (référence)": df[df.match_parc & df.ordinaire],
        "Ordinaire, sans le match du 20/04 (douteux)": df[df.match_parc & df.ordinaire & (df.JOUR != MATCH_DOUTEUX)],
        "Ordinaire, matchs à 20 h ou plus tard": df[df.match_parc & df.ordinaire & (df.heure >= 20)],
        "Ordinaire, hors Ligue des champions": df[df.match_parc & df.ordinaire & ~df.ligue_champions],
    }
    lignes = []
    for nom, sous in scenarios.items():
        r = comparer_pluie(
            sous.loc[~sous.soir_pluvieux, "ratio"].to_numpy(),
            sous.loc[sous.soir_pluvieux, "ratio"].to_numpy(),
        )
        lignes.append(
            {
                "scénario": nom,
                "matchs secs": r["n_sec"],
                "matchs pluvieux": r["n_pluie"],
                "ratio médian sec": r["med_sec"],
                "ratio médian pluie": r["med_pluie"],
                "écart de médianes": r["diff_med"],
                "p (permutation)": fmt_p(r["p_perm"]) if not np.isnan(r["p_perm"]) else "—",
            }
        )
    return pd.DataFrame(lignes)


def regression_interaction(ordinaire: pd.DataFrame) -> pd.DataFrame:
    """ratio ~ match + pluie + match×pluie + température du soir + vacances."""
    d = ordinaire
    match = d.match_parc.astype(float).to_numpy()
    pluie = d.soir_pluvieux.astype(float).to_numpy()
    temp_c = (d.temp_soir - d.temp_soir.mean()).to_numpy()
    X = np.column_stack([np.ones(len(d)), match, pluie, match * pluie, temp_c, d.vacances.astype(float).to_numpy()])
    noms = ["constante", "match", "pluie (hors match)", "match × pluie", "température du soir (centrée)", "vacances"]
    return mco_robuste(X, d.ratio.to_numpy(), noms)


# --------------------------------------------------------------------------
# Graphiques
# --------------------------------------------------------------------------
COULEURS = {
    "Hors match, soir sec": "#9aa5b1",
    "Hors match, soir pluvieux": "#4a6fa5",
    "Match, soir sec": "#e08a1e",
    "Match, soir pluvieux": "#1f4e9e",
}


def _style() -> None:
    plt.rcParams.update(
        {
            "figure.dpi": 110,
            "savefig.dpi": 150,
            "axes.spines.top": False,
            "axes.spines.right": False,
            "axes.grid": True,
            "grid.alpha": 0.25,
            "font.size": 10,
        }
    )


def fig_ratio_par_groupe(ordinaire: pd.DataFrame, chemin: Path) -> None:
    rng = np.random.default_rng(GRAINE)
    fig, ax = plt.subplots(figsize=(8, 4.8))
    donnees = [ordinaire.loc[ordinaire.groupe == g, "ratio"].to_numpy() for g in ORDRE_GROUPES]
    bp = ax.boxplot(donnees, positions=range(len(ORDRE_GROUPES)), widths=0.5, showfliers=False, patch_artist=True)
    for boite, g in zip(bp["boxes"], ORDRE_GROUPES):
        boite.set(facecolor=COULEURS[g], alpha=0.25, edgecolor=COULEURS[g])
    for med in bp["medians"]:
        med.set(color="black", linewidth=1.5)
    for i, (g, v) in enumerate(zip(ORDRE_GROUPES, donnees)):
        ax.scatter(i + rng.uniform(-0.15, 0.15, v.size), v, s=14, color=COULEURS[g], alpha=0.8, zorder=3)
    ax.axhline(1, color="black", lw=0.8, ls="--")
    ax.set_xticks(range(len(ORDRE_GROUPES)))
    ax.set_xticklabels([f"{g}\n(n = {len(v)})" for g, v in zip(ORDRE_GROUPES, donnees)])
    ax.set_ylabel("Ratio d'affluence (1 = jour comparable)")
    ax.set_title("Affluence selon le match et la pluie du soir (échantillon ordinaire)")
    fig.tight_layout()
    fig.savefig(chemin)
    plt.close(fig)


def fig_chronologie(df: pd.DataFrame, chemin: Path) -> None:
    fig, ax = plt.subplots(figsize=(11, 4.6))
    ax.plot(df.JOUR, df.ratio, color="#b8bec6", lw=0.8, zorder=1)
    aout = df[df.mois == 8]
    if len(aout):
        ax.axvspan(aout.JOUR.min(), aout.JOUR.max(), color="#f1e7c8", alpha=0.5, lw=0, label="août")
    sec = df[df.match_parc & ~df.soir_pluvieux]
    pluie = df[df.match_parc & df.soir_pluvieux]
    autre = df[df.autre_evenement_proche]
    ax.scatter(sec.JOUR, sec.ratio, marker="^", s=45, color=COULEURS["Match, soir sec"], label="match, soir sec", zorder=3)
    ax.scatter(pluie.JOUR, pluie.ratio, marker="^", s=70, color=COULEURS["Match, soir pluvieux"], label="match, soir pluvieux", zorder=4)
    ax.scatter(autre.JOUR, autre.ratio, marker="x", s=40, color="#b03a3a", label="autre événement proche", zorder=3)
    ax.axhline(1, color="black", lw=0.8, ls="--")
    if df.JOUR.max() > FIN_FICHIER_EVENEMENTS:
        ax.axvline(FIN_FICHIER_EVENEMENTS, color="#b03a3a", lw=0.8, ls=":")
        ax.text(FIN_FICHIER_EVENEMENTS, ax.get_ylim()[1] * 0.97, " fin du fichier d'événements", color="#b03a3a", fontsize=8, va="top")
    ax.set_ylabel("Ratio d'affluence")
    ax.set_title("Affluence quotidienne dans les 5 stations proches du Parc des Princes")
    ax.legend(loc="lower left", ncol=4, fontsize=8, frameon=False)
    fig.tight_layout()
    fig.savefig(chemin)
    plt.close(fig)


def fig_pluie_vs_ratio(ordinaire: pd.DataFrame, chemin: Path) -> None:
    fig, ax = plt.subplots(figsize=(8, 4.8))
    hors = ordinaire[~ordinaire.match_parc]
    mt = ordinaire[ordinaire.match_parc]
    ax.scatter(hors.pluie_soir_mm, hors.ratio, s=12, color=COULEURS["Hors match, soir sec"], alpha=0.5, label="hors match")
    sec = mt[~mt.soir_pluvieux]
    pluie = mt[mt.soir_pluvieux]
    ax.scatter(sec.pluie_soir_mm, sec.ratio, s=60, color=COULEURS["Match, soir sec"], edgecolor="black", lw=0.6, label="match, soir sec", zorder=3)
    ax.scatter(pluie.pluie_soir_mm, pluie.ratio, s=70, color=COULEURS["Match, soir pluvieux"], edgecolor="black", lw=0.6, label="match, soir pluvieux", zorder=4)
    # Étiquettes : matchs pluvieux et match douteux seulement (sinon elles se chevauchent à 0 mm)
    for _, r in pd.concat([pluie, mt[mt.JOUR == MATCH_DOUTEUX]]).iterrows():
        ax.annotate(r.JOUR.strftime("%d/%m"), (r.pluie_soir_mm, r.ratio), textcoords="offset points", xytext=(7, 4), fontsize=8)
    ax.axvline(1, color="#4a6fa5", lw=0.8, ls=":")
    ax.text(1, ax.get_ylim()[0], " seuil « pluvieux » (1 mm)", color="#4a6fa5", fontsize=8, va="bottom")
    ax.axhline(1, color="black", lw=0.8, ls="--")
    ax.set_xlabel("Pluie entre 17 h et 23 h (mm)")
    ax.set_ylabel("Ratio d'affluence")
    ax.set_title("Pluie du soir et affluence")
    ax.legend(frameon=False)
    fig.tight_layout()
    fig.savefig(chemin)
    plt.close(fig)


def fig_matchs_detail(ordinaire: pd.DataFrame, chemin: Path) -> None:
    mt = ordinaire[ordinaire.match_parc].copy()
    mt["competition"] = np.where(mt.ligue_champions, "Ligue des\nchampions", "Autres\ncompétitions")
    mt["tranche"] = np.where(mt.heure >= 20, "20 h ou plus", "avant 20 h (17 h)")
    rng = np.random.default_rng(GRAINE)
    fig, axes = plt.subplots(1, 2, figsize=(9, 4.4), sharey=True)
    for ax, col in zip(axes, ["competition", "tranche"]):
        modalites = sorted(mt[col].unique())
        for i, mod in enumerate(modalites):
            sous = mt[mt[col] == mod]
            x = i + rng.uniform(-0.12, 0.12, len(sous))
            couleurs = np.where(sous.soir_pluvieux, COULEURS["Match, soir pluvieux"], COULEURS["Match, soir sec"])
            ax.scatter(x, sous.ratio, c=couleurs, s=50, edgecolor="black", lw=0.5, zorder=3)
            ax.hlines(sous.ratio.median(), i - 0.25, i + 0.25, color="black", lw=1.5)
        ax.set_xticks(range(len(modalites)))
        ax.set_xticklabels([f"{m}\n(n = {(mt[col] == m).sum()})" for m in modalites])
        ax.axhline(1, color="black", lw=0.8, ls="--")
        ax.set_xlim(-0.6, len(modalites) - 0.4)
    axes[0].set_ylabel("Ratio d'affluence")
    fig.suptitle("Soirs de match : compétition et horaire (bleu = soir pluvieux, trait = médiane)")
    fig.tight_layout()
    fig.savefig(chemin)
    plt.close(fig)


# --------------------------------------------------------------------------
# Programme principal
# --------------------------------------------------------------------------
def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--data", type=Path, default=DATA_PAR_DEFAUT, help="CSV journalier final")
    parser.add_argument("--out", type=Path, default=SORTIE_PAR_DEFAUT, help="dossier de sortie")
    args = parser.parse_args()

    dossier_fig = args.out / "figures"
    dossier_tab = args.out / "tables"
    dossier_fig.mkdir(parents=True, exist_ok=True)
    dossier_tab.mkdir(parents=True, exist_ok=True)
    _style()

    df = marquer_echantillon(charger(args.data))
    ordinaire = df[df.ordinaire]
    rap = Rapport()

    rap.ajouter("# Analyse : affluence du métro les soirs de match au Parc des Princes")

    # ---- 1. Aperçu -------------------------------------------------------
    rap.titre("1. Les données")
    n_match = int(df.match_parc.sum())
    n_match_pluie = int((df.match_parc & df.soir_pluvieux).sum())
    n_match_ord = int(ordinaire.match_parc.sum())
    n_match_pluie_ord = int((ordinaire.match_parc & ordinaire.soir_pluvieux).sum())
    rap.ajouter(
        f"- Période : {df.JOUR.min():%d/%m/%Y} → {df.JOUR.max():%d/%m/%Y} ({len(df)} jours).\n"
        f"- Matchs au Parc des Princes : {n_match}, dont {n_match_pluie} avec un soir pluvieux (≥ 1 mm entre 17 h et 23 h).\n"
        f"- Échantillon ordinaire : {len(ordinaire)} jours, dont {n_match_ord} matchs ({n_match_pluie_ord} pluvieux)."
    )
    exclus = df[~df.ordinaire].groupby("exclu_motif").size().rename("jours").reset_index().rename(columns={"exclu_motif": "motif d'exclusion"})
    rap.ajouter()
    rap.ajouter("Jours retirés de l'échantillon ordinaire (un seul motif par jour, dans cet ordre de priorité) :")
    rap.ajouter()
    rap.ajouter(md_table(exclus, nd=0))

    # ---- 2. Effet du match ----------------------------------------------
    rap.titre("2. Effet du match sur l'affluence")
    lignes = []
    resultats_match = {}
    for nom, base in [("Tous les jours", df), ("Échantillon ordinaire", ordinaire)]:
        m = base.loc[base.match_parc, "ratio"].to_numpy()
        h = base.loc[~base.match_parc, "ratio"].to_numpy()
        p_mw = float(stats.mannwhitneyu(m, h, alternative="two-sided").pvalue)
        bas, haut = ic_bootstrap_diff_mediane(m, h)
        resultats_match[nom] = {"med_m": float(np.median(m)), "med_h": float(np.median(h)), "p": p_mw, "ic": (bas, haut)}
        lignes.append(
            {
                "base": nom,
                "jours de match": len(m),
                "ratio médian match": float(np.median(m)),
                "ratio médian hors match": float(np.median(h)),
                "écart (IC 95 % bootstrap)": f"{fr(np.median(m) - np.median(h))} [{fr(bas)} ; {fr(haut)}]",
                "p (Mann-Whitney)": fmt_p(p_mw),
            }
        )
    rap.ajouter(md_table(pd.DataFrame(lignes)))
    ref = resultats_match["Échantillon ordinaire"]
    rap.ajouter()
    rap.ajouter(
        f"**Lecture.** Un jour de match, l'affluence est en médiane {pct(ref['med_m'])} par rapport à un jour comparable "
        f"(ratio {fr(ref['med_m'])}), contre {pct(ref['med_h'])} hors match. L'écart est {verdict(ref['p'])}."
    )

    # ---- 3. Effet de la pluie --------------------------------------------
    rap.titre("3. Effet de la pluie du soir")
    hors = ordinaire[~ordinaire.match_parc]
    mt = ordinaire[ordinaire.match_parc]
    r_hors = comparer_pluie(hors.loc[~hors.soir_pluvieux, "ratio"].to_numpy(), hors.loc[hors.soir_pluvieux, "ratio"].to_numpy())
    r_match = comparer_pluie(mt.loc[~mt.soir_pluvieux, "ratio"].to_numpy(), mt.loc[mt.soir_pluvieux, "ratio"].to_numpy())

    tab = pd.DataFrame(
        [
            {
                "jours": "Hors match",
                "n sec": r_hors["n_sec"],
                "n pluvieux": r_hors["n_pluie"],
                "ratio médian sec": r_hors["med_sec"],
                "ratio médian pluvieux": r_hors["med_pluie"],
                "écart de médianes": r_hors["diff_med"],
                "p (permutation)": fmt_p(r_hors["p_perm"]),
                "p (Mann-Whitney)": fmt_p(r_hors["p_mw"]),
            },
            {
                "jours": "Soirs de match",
                "n sec": r_match["n_sec"],
                "n pluvieux": r_match["n_pluie"],
                "ratio médian sec": r_match["med_sec"],
                "ratio médian pluvieux": r_match["med_pluie"],
                "écart de médianes": r_match["diff_med"],
                "p (permutation)": fmt_p(r_match["p_perm"]),
                "p (Mann-Whitney)": fmt_p(r_match["p_mw"]),
            },
        ]
    )
    rap.ajouter(md_table(tab))
    rap.ajouter()
    rap.ajouter(
        f"- Hors match : écart de médianes {pts(r_hors['diff_med'])} entre soir pluvieux et soir sec, "
        f"{verdict(r_hors['p_perm'])} (permutation exacte p = {fmt_p(r_hors['p_perm'])})."
    )
    rap.ajouter(
        f"- Soirs de match : écart de médianes {pts(r_match['diff_med'])} "
        f"(IC 95 % bootstrap sur l'écart de médianes : [{fr(r_match['ic_bas'])} ; {fr(r_match['ic_haut'])}]), "
        f"{verdict(r_match['p_perm'])} (permutation exacte p = {fmt_p(r_match['p_perm'])}, {r_match['n_pluie']} matchs pluvieux seulement)."
    )

    # Pluie continue (mm) : corrélation de rang
    rho_h, p_h = stats.spearmanr(hors.pluie_soir_mm, hors.ratio)
    rho_m, p_m = stats.spearmanr(mt.pluie_soir_mm, mt.ratio)
    rap.ajouter()
    rap.ajouter("Avec la quantité de pluie (mm) plutôt que le seuil de 1 mm, corrélation de rang de Spearman avec le ratio :")
    rap.ajouter()
    rap.ajouter(f"- hors match : ρ = {fr(rho_h)} (p = {fmt_p(p_h)}, n = {len(hors)}) ;")
    rap.ajouter(f"- soirs de match : ρ = {fr(rho_m)} (p = {fmt_p(p_m)}, n = {len(mt)}).")

    # ---- 4. Détail des matchs --------------------------------------------
    rap.titre("4. Détail des soirs de match")
    detail = detail_matchs(df)
    detail.to_csv(dossier_tab / "matchs_detail.csv", index=False)
    rap.ajouter(md_table(detail.rename(columns={"pluie_soir_mm": "pluie soir (mm)", "dans_echantillon": "dans l'échantillon"}), nd=2))

    lc = mt.loc[mt.ligue_champions, "ratio"].to_numpy()
    autres = mt.loc[~mt.ligue_champions, "ratio"].to_numpy()
    tard = mt.loc[mt.heure >= 20, "ratio"].to_numpy()
    tot = mt.loc[mt.heure < 20, "ratio"].to_numpy()
    p_lc = float(stats.mannwhitneyu(lc, autres, alternative="two-sided").pvalue)
    rap.ajouter()
    rap.ajouter(
        f"Ligue des champions ({len(lc)} matchs) : ratio médian {fr(np.median(lc))} ; autres compétitions ({len(autres)} matchs) : "
        f"{fr(np.median(autres))} ; écart {verdict(p_lc)} (Mann-Whitney p = {fmt_p(p_lc)})."
    )
    if tot.size >= 2 and tard.size >= 2:
        p_h2 = float(stats.mannwhitneyu(tard, tot, alternative="two-sided").pvalue)
        rap.ajouter(
            f"Match à 20 h ou plus tard ({tard.size}) : ratio médian {fr(np.median(tard))} ; avant 20 h ({tot.size}) : "
            f"{fr(np.median(tot))} ; écart {verdict(p_h2)} (p = {fmt_p(p_h2)})."
        )

    # ---- 5. Sensibilité -----------------------------------------------
    rap.titre("5. Robustesse : l'effet de la pluie change-t-il selon les choix ?")
    sens = analyse_sensibilite(df)
    sens.to_csv(dossier_tab / "sensibilite.csv", index=False)
    rap.ajouter(md_table(sens))

    # ---- 6. Régression -------------------------------------------------
    rap.titre("6. Régression avec interaction match × pluie")
    rap.ajouter("Modèle (échantillon ordinaire, écarts-types robustes HC3) : `ratio ~ match + pluie + match×pluie + température du soir + vacances`.")
    reg = regression_interaction(ordinaire)
    reg.to_csv(dossier_tab / "regression.csv")
    aff = reg.reset_index().rename(columns={"index": "variable"})
    aff["p"] = aff["p"].map(fmt_p)
    aff = aff.rename(columns={"ecart_type": "écart-type", "ic95_bas": "IC 95 % bas", "ic95_haut": "IC 95 % haut"})
    rap.ajouter()
    rap.ajouter(md_table(aff, nd=3))
    inter = reg.loc["match × pluie"]
    rap.ajouter()
    rap.ajouter(
        f"Le coefficient d'interaction mesure l'effet de la pluie *en plus* de celui observé hors match : "
        f"{pts(inter['coef'])} (IC 95 % [{fr(inter['ic95_bas'], 2)} ; {fr(inter['ic95_haut'], 2)}], p = {fmt_p(inter['p'])}). "
        f"Il repose sur {n_match_pluie_ord} matchs pluvieux, donc la p-valeur dépend beaucoup du test choisi : "
        f"{fmt_p(r_match['p_perm'])} en permutation exacte et {fmt_p(r_match['p_mw'])} en Mann-Whitney (section 3), contre {fmt_p(inter['p'])} ici. "
        "Ces valeurs sont de part et d'autre du seuil de 5 % : l'indice d'un effet négatif de la pluie existe, mais il n'est pas établi."
    )

    # ---- 7. Puissance ----------------------------------------------------
    rap.titre("7. Taille d'échantillon : peut-on conclure ?")
    secs = mt.loc[~mt.soir_pluvieux, "ratio"]
    n_sec, n_pl = int(secs.size), int(r_match["n_pluie"])
    sd = float(secs.std(ddof=1))
    mde = effet_minimal_detectable(sd, n_pl, n_sec)
    part = n_pl / (n_pl + n_sec) if (n_pl + n_sec) else float("nan")
    rap.ajouter(f"- Dispersion du ratio les soirs de match secs : écart-type {fr(sd, 3)}.")
    rap.ajouter(
        f"- Avec {n_pl} matchs pluvieux contre {n_sec} secs, l'écart minimal détectable (test à 5 %, puissance 80 %) est de "
        f"**{fr(mde * 100, 0)} points** de ratio."
    )
    if not np.isnan(r_match["diff_med"]) and r_match["diff_med"] != 0 and part == part:
        N = matchs_necessaires(sd, r_match["diff_med"], part)
        rap.ajouter(
            f"- Pour détecter l'écart observé ({pts(r_match['diff_med'])}) en gardant la même part de soirs pluvieux ({fr(part * 100, 0)} %), "
            f"il faudrait environ **{N:.0f} matchs** (contre {n_match_ord} ici)."
        )
    rap.ajouter("- Un écart non significatif avec si peu de matchs pluvieux ne prouve donc pas l'absence d'effet : l'échantillon ne permet pas de trancher.")

    # ---- 8. Jours à vérifier ---------------------------------------------
    rap.titre("8. Jours à vérifier")
    pics = ordinaire[(~ordinaire.match_parc) & (ordinaire.ratio >= SEUIL_PIC)][["JOUR", "jour_nom", "ratio", "pluie_soir_mm"]].copy()
    pics["après la fin du fichier d'événements"] = np.where(pics.JOUR > FIN_FICHIER_EVENEMENTS, "oui", "non")
    pics.rename(columns={"jour_nom": "jour"}).to_csv(dossier_tab / "jours_a_verifier.csv", index=False)
    rap.ajouter(f"Jours **hors match** avec un ratio ≥ {fr(SEUIL_PIC)} : événements non référencés possibles.")
    rap.ajouter()
    if len(pics):
        rap.ajouter(md_table(pics.rename(columns={"jour_nom": "jour", "pluie_soir_mm": "pluie soir (mm)"})))
        apres = int((pics.JOUR > FIN_FICHIER_EVENEMENTS).sum())
        if apres:
            rap.ajouter()
            rap.ajouter(
                f"{apres} de ces jours tombent après le {FIN_FICHIER_EVENEMENTS:%d/%m/%Y}, date de fin de `evenements_2025.csv` "
                "(point B de `docs/AVANT_APRES.md`) : compléter ce fichier pour le premier semestre 2026 permettra de les écarter de la référence."
            )
    else:
        rap.ajouter("Aucun.")
    if (df.JOUR == MATCH_DOUTEUX).any() and bool(df.loc[df.JOUR == MATCH_DOUTEUX, "match_parc"].iloc[0]):
        r20 = float(df.loc[df.JOUR == MATCH_DOUTEUX, "ratio"].iloc[0])
        rap.ajouter()
        rap.ajouter(
            f"Match du {MATCH_DOUTEUX:%d/%m/%Y} : ratio {fr(r20)}, sans pic d'affluence, le lendemain d'un autre match (point A). "
            "La ligne « sans le match du 20/04 » du tableau de robustesse en tient compte."
        )

    # ---- Graphiques ------------------------------------------------------
    fig_ratio_par_groupe(ordinaire, dossier_fig / "01_ratio_par_groupe.png")
    fig_chronologie(df, dossier_fig / "02_chronologie.png")
    fig_pluie_vs_ratio(ordinaire, dossier_fig / "03_pluie_vs_ratio.png")
    fig_matchs_detail(ordinaire, dossier_fig / "04_matchs_competition_horaire.png")
    rap.titre("Graphiques")
    rap.ajouter(
        "- `figures/01_ratio_par_groupe.png` : ratio selon match / pluie\n"
        "- `figures/02_chronologie.png` : ratio jour par jour, matchs et événements\n"
        "- `figures/03_pluie_vs_ratio.png` : quantité de pluie et ratio\n"
        "- `figures/04_matchs_competition_horaire.png` : matchs selon compétition et horaire"
    )

    rap.ecrire(args.out / "resume_analyse.md")
    print(f"\nRésultats écrits dans {args.out}")


if __name__ == "__main__":
    main()
