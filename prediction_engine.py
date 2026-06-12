
"""
Voetbal-voorspellingsengine.

Bevat alle reken-logica los van de interface, zodat de Streamlit-dashboard
(dashboard.py) er een dunne schil omheen kan zijn. Het model schat het
verwachte aantal doelpunten per team (xG) op basis van:

  * recente vorm (gemiddeld gescoord/tegengekregen in de laatste N duels)
  * het FIFA-ranking-verschil
  * de onderlinge historie (head-to-head)
  * thuisvoordeel

en vertaalt die xG via een Poisson-model naar winst/gelijk/verlies-kansen
en de meest waarschijnlijke uitslag.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from functools import lru_cache
from math import exp, factorial

import pandas as pd

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
RESULTS_CSV = os.path.join(BASE_DIR, "results.csv")
RANKING_CSV = os.path.join(BASE_DIR, "fifa_ranking-2024-06-20.csv")

# Globaal gemiddelde aantal doelpunten dat een team per wedstrijd maakt.
# Dient als basislijn voor de aanvals-/verdedigingssterktes.
LEAGUE_AVG_GOALS = 1.35
MAX_GOALS = 10  # bovengrens voor de Poisson-scorematrix


# --------------------------------------------------------------------------- #
# Data laden (met caching zodat de CSV's maar één keer ingelezen worden)
# --------------------------------------------------------------------------- #
@lru_cache(maxsize=1)
def load_results() -> pd.DataFrame:
    df = pd.read_csv(RESULTS_CSV, parse_dates=["date"])
    df = df.dropna(subset=["home_score", "away_score"])
    df["home_score"] = df["home_score"].astype(int)
    df["away_score"] = df["away_score"].astype(int)
    return df.sort_values("date").reset_index(drop=True)


@lru_cache(maxsize=1)
def load_ranking() -> pd.DataFrame:
    df = pd.read_csv(RANKING_CSV, parse_dates=["rank_date"])
    return df.sort_values("rank_date").reset_index(drop=True)


@lru_cache(maxsize=1)
def available_teams() -> tuple[str, ...]:
    """Teams die zowel in de resultaten als in de FIFA-ranking voorkomen."""
    res = load_results()
    rank = load_ranking()
    teams_in_results = set(res["home_team"]) | set(res["away_team"])
    teams_in_ranking = set(rank["country_full"])
    return tuple(sorted(teams_in_results & teams_in_ranking))


# --------------------------------------------------------------------------- #
# Instellingen & resultaat-objecten
# --------------------------------------------------------------------------- #
@dataclass
class PredictionSettings:
    team_a: str
    team_b: str
    recent_n: int = 20            # aantal recente duels voor vorm-berekening
    home_advantage: float = 0.25  # extra xG voor het thuisspelende team
    ranking_weight: float = 0.5   # invloed van het FIFA-ranking-verschil (0-1)
    h2h_weight: float = 0.3       # invloed van de onderlinge historie (0-1)
    venue: str = "neutral"        # "neutral" | "team_a" | "team_b"
    competitive_only: bool = False  # vriendschappelijke duels uitsluiten


@dataclass
class PredictionResult:
    settings: PredictionSettings
    rank_a: int | None
    rank_b: int | None
    xg_a: float
    xg_b: float
    prob_a: float
    prob_draw: float
    prob_b: float
    likely_score: tuple[int, int]
    h2h_total: int
    h2h_wins_a: int
    h2h_wins_b: int
    h2h_draws: int
    h2h_avg_a: float
    h2h_avg_b: float
    score_matrix: list[list[float]] = field(default_factory=list)
    h2h_recent: pd.DataFrame | None = None


# --------------------------------------------------------------------------- #
# Hulpfuncties
# --------------------------------------------------------------------------- #
def _latest_rank(team: str) -> int | None:
    rank = load_ranking()
    rows = rank[rank["country_full"] == team]
    if rows.empty:
        return None
    return int(rows["rank"].iloc[-1])


def _team_matches(df: pd.DataFrame, team: str) -> pd.DataFrame:
    return df[(df["home_team"] == team) | (df["away_team"] == team)]


def _form_strengths(df: pd.DataFrame, team: str, n: int) -> tuple[float, float]:
    """
    Aanvals- en verdedigingssterkte op basis van de laatste n duels.

    Retourneert (attack, defense) als verhouding t.o.v. het competitie-
    gemiddelde. attack > 1 betekent bovengemiddeld scorend; defense < 1
    betekent dat er minder dan gemiddeld wordt tegengekregen (sterk).
    """
    matches = _team_matches(df, team).tail(n)
    if matches.empty:
        return 1.0, 1.0

    scored, conceded = [], []
    for _, m in matches.iterrows():
        if m["home_team"] == team:
            scored.append(m["home_score"])
            conceded.append(m["away_score"])
        else:
            scored.append(m["away_score"])
            conceded.append(m["home_score"])

    avg_scored = sum(scored) / len(scored)
    avg_conceded = sum(conceded) / len(conceded)
    attack = avg_scored / LEAGUE_AVG_GOALS
    defense = avg_conceded / LEAGUE_AVG_GOALS
    return attack, defense


def _poisson(k: int, lam: float) -> float:
    return exp(-lam) * lam**k / factorial(k)


def _outcome_probabilities(xg_a: float, xg_b: float):
    """Bouw de scorematrix en bereken winst/gelijk/verlies + topscore."""
    matrix = [[0.0] * (MAX_GOALS + 1) for _ in range(MAX_GOALS + 1)]
    p_a = p_draw = p_b = 0.0
    best_p, best_score = -1.0, (0, 0)

    for i in range(MAX_GOALS + 1):       # doelpunten team A
        for j in range(MAX_GOALS + 1):   # doelpunten team B
            p = _poisson(i, xg_a) * _poisson(j, xg_b)
            matrix[i][j] = p
            if p > best_p:
                best_p, best_score = p, (i, j)
            if i > j:
                p_a += p
            elif i == j:
                p_draw += p
            else:
                p_b += p

    total = p_a + p_draw + p_b
    if total > 0:  # normaliseer voor de afgekapte staart
        p_a, p_draw, p_b = p_a / total, p_draw / total, p_b / total
    return matrix, p_a, p_draw, p_b, best_score


# --------------------------------------------------------------------------- #
# Hoofd-functie
# --------------------------------------------------------------------------- #
def predict(settings: PredictionSettings) -> PredictionResult:
    df = load_results()
    if settings.competitive_only:
        df = df[df["tournament"] != "Friendly"]

    a, b = settings.team_a, settings.team_b

    # 1. Vorm-gebaseerde aanvals-/verdedigingssterktes
    atk_a, def_a = _form_strengths(df, a, settings.recent_n)
    atk_b, def_b = _form_strengths(df, b, settings.recent_n)

    xg_a = LEAGUE_AVG_GOALS * atk_a * def_b
    xg_b = LEAGUE_AVG_GOALS * atk_b * def_a

    # 2. FIFA-ranking-correctie
    rank_a = _latest_rank(a)
    rank_b = _latest_rank(b)
    if rank_a is not None and rank_b is not None and settings.ranking_weight > 0:
        # Schaal het rangverschil naar een multiplicatieve factor rond 1.
        diff = rank_b - rank_a  # positief => A staat hoger (beter)
        factor = 1.0 + settings.ranking_weight * (diff / 100.0)
        factor = max(0.4, min(2.5, factor))
        xg_a *= factor
        xg_b /= factor

    # 3. Head-to-head historie
    h2h = df[
        ((df["home_team"] == a) & (df["away_team"] == b))
        | ((df["home_team"] == b) & (df["away_team"] == a))
    ].copy()
    h2h_total = len(h2h)
    wins_a = wins_b = draws = 0
    avg_a = avg_b = 0.0

    if h2h_total > 0:
        goals_a = goals_b = 0
        for _, m in h2h.iterrows():
            ga = m["home_score"] if m["home_team"] == a else m["away_score"]
            gb = m["home_score"] if m["home_team"] == b else m["away_score"]
            goals_a += ga
            goals_b += gb
            if ga > gb:
                wins_a += 1
            elif gb > ga:
                wins_b += 1
            else:
                draws += 1
        avg_a = goals_a / h2h_total
        avg_b = goals_b / h2h_total

        if settings.h2h_weight > 0:
            w = settings.h2h_weight
            xg_a = (1 - w) * xg_a + w * avg_a
            xg_b = (1 - w) * xg_b + w * avg_b

    # 4. Thuisvoordeel
    if settings.venue == "team_a":
        xg_a += settings.home_advantage
    elif settings.venue == "team_b":
        xg_b += settings.home_advantage

    # Houd xG binnen redelijke grenzen
    xg_a = max(0.05, min(float(MAX_GOALS), xg_a))
    xg_b = max(0.05, min(float(MAX_GOALS), xg_b))

    matrix, p_a, p_draw, p_b, likely = _outcome_probabilities(xg_a, xg_b)

    return PredictionResult(
        settings=settings,
        rank_a=rank_a,
        rank_b=rank_b,
        xg_a=xg_a,
        xg_b=xg_b,
        prob_a=p_a,
        prob_draw=p_draw,
        prob_b=p_b,
        likely_score=likely,
        h2h_total=h2h_total,
        h2h_wins_a=wins_a,
        h2h_wins_b=wins_b,
        h2h_draws=draws,
        h2h_avg_a=avg_a,
        h2h_avg_b=avg_b,
        score_matrix=matrix,
        h2h_recent=h2h.tail(10).sort_values("date", ascending=False),
    )


if __name__ == "__main__":
    # Snelle sanity-check vanaf de command line.
    s = PredictionSettings(team_a="Netherlands", team_b="Argentina", venue="neutral")
    r = predict(s)
    print(f"{s.team_a} (FIFA {r.rank_a}) vs {s.team_b} (FIFA {r.rank_b})")
    print(f"xG: {r.xg_a:.2f} - {r.xg_b:.2f}")
    print(f"Win {s.team_a}: {r.prob_a:.1%} | Gelijk: {r.prob_draw:.1%} | "
          f"Win {s.team_b}: {r.prob_b:.1%}")
    print(f"Meest waarschijnlijke uitslag: {r.likely_score[0]}-{r.likely_score[1]}")
    print(f"Onderlinge duels: {r.h2h_total}")