"""
Voetbal-voorspellingsdashboard (Streamlit).

Start met:  streamlit run dashboard.py

Kies twee landen, stel de parameters/sliders in en klik op "Voorspel" om de
winst-/gelijk-/verlieskansen, verwachte doelpunten en onderlinge historie te
zien. De rekenlogica zit in prediction_engine.py.
"""

import pandas as pd
import streamlit as st

from prediction_engine import (
    PredictionSettings,
    available_teams,
    predict,
)

st.set_page_config(page_title="Voetbal Voorspeller", page_icon="⚽", layout="wide")

st.title("⚽ Voetbal Voorspeller")
st.caption(
    "Voorspelt de uitslag van een interland op basis van recente vorm, "
    "FIFA-ranking en onderlinge historie."
)

teams = available_teams()


# --------------------------------------------------------------------------- #
# Zijbalk: landen kiezen + parameters instellen
# --------------------------------------------------------------------------- #
with st.sidebar:
    st.header("Wedstrijd")

    default_a = teams.index("Netherlands") if "Netherlands" in teams else 0
    default_b = teams.index("Argentina") if "Argentina" in teams else 1
    team_a = st.selectbox("Team A", teams, index=default_a)
    team_b = st.selectbox("Team B", teams, index=default_b)

    venue_label = st.radio(
        "Locatie",
        ["Neutraal terrein", f"Thuis voor {team_a}", f"Thuis voor {team_b}"],
        index=0,
    )
    venue = {
        "Neutraal terrein": "neutral",
        f"Thuis voor {team_a}": "team_a",
        f"Thuis voor {team_b}": "team_b",
    }[venue_label]

    st.header("Parameters")
    recent_n = st.slider(
        "Recente duels voor vorm", min_value=5, max_value=50, value=20,
        help="Hoeveel recente wedstrijden meetellen voor de vorm-berekening.",
    )
    home_advantage = st.slider(
        "Thuisvoordeel (extra xG)", min_value=0.0, max_value=1.0,
        value=0.25, step=0.05,
        help="Extra verwachte doelpunten voor het thuisspelende team.",
    )
    ranking_weight = st.slider(
        "Gewicht FIFA-ranking", min_value=0.0, max_value=1.0,
        value=0.5, step=0.05,
        help="Hoe sterk het FIFA-rankingverschil meeweegt.",
    )
    h2h_weight = st.slider(
        "Gewicht onderlinge historie", min_value=0.0, max_value=1.0,
        value=0.3, step=0.05,
        help="Hoe sterk eerdere onderlinge duels meewegen.",
    )
    competitive_only = st.checkbox(
        "Alleen officiële duels (geen vriendschappelijke)", value=False
    )

    run = st.button("Voorspel", type="primary", use_container_width=True)


# --------------------------------------------------------------------------- #
# Resultaten
# --------------------------------------------------------------------------- #
if team_a == team_b:
    st.warning("Kies twee verschillende teams.")
    st.stop()

if not run:
    st.info("Stel links de wedstrijd en parameters in en klik op **Voorspel**.")
    st.stop()

settings = PredictionSettings(
    team_a=team_a,
    team_b=team_b,
    recent_n=recent_n,
    home_advantage=home_advantage,
    ranking_weight=ranking_weight,
    h2h_weight=h2h_weight,
    venue=venue,
    competitive_only=competitive_only,
)
result = predict(settings)

st.subheader(f"{team_a}  vs  {team_b}")

# Kerncijfers
c1, c2, c3, c4 = st.columns(4)
c1.metric(f"FIFA-ranking {team_a}", result.rank_a if result.rank_a else "—")
c2.metric(f"FIFA-ranking {team_b}", result.rank_b if result.rank_b else "—")
c3.metric("Verwachte doelpunten", f"{result.xg_a:.2f} - {result.xg_b:.2f}")
c4.metric(
    "Meest waarschijnlijke uitslag",
    f"{result.likely_score[0]} - {result.likely_score[1]}",
)

# Uitslagkansen
st.markdown("### Uitslagkansen")
pc1, pc2, pc3 = st.columns(3)
pc1.metric(f"Winst {team_a}", f"{result.prob_a:.1%}")
pc2.metric("Gelijkspel", f"{result.prob_draw:.1%}")
pc3.metric(f"Winst {team_b}", f"{result.prob_b:.1%}")

prob_df = pd.DataFrame(
    {
        "Uitslag": [f"Winst {team_a}", "Gelijkspel", f"Winst {team_b}"],
        "Kans": [result.prob_a, result.prob_draw, result.prob_b],
    }
).set_index("Uitslag")
st.bar_chart(prob_df, horizontal=True)

# Favoriet
favoriet = (
    team_a if result.prob_a > result.prob_b else team_b
) if abs(result.prob_a - result.prob_b) > 0.05 else None
if favoriet:
    st.success(f"**{favoriet}** is de favoriet voor deze wedstrijd.")
else:
    st.info("Deze wedstrijd is nagenoeg in evenwicht.")

# Onderlinge historie
st.markdown("### Onderlinge historie")
if result.h2h_total == 0:
    st.write("Geen eerdere onderlinge duels gevonden.")
else:
    h1, h2, h3, h4 = st.columns(4)
    h1.metric("Totaal duels", result.h2h_total)
    h2.metric(f"Winst {team_a}", result.h2h_wins_a)
    h3.metric(f"Winst {team_b}", result.h2h_wins_b)
    h4.metric("Gelijkspel", result.h2h_draws)
    st.caption(
        f"Gemiddeld doelpunten in onderlinge duels — "
        f"{team_a}: {result.h2h_avg_a:.2f} | {team_b}: {result.h2h_avg_b:.2f}"
    )

    if result.h2h_recent is not None and not result.h2h_recent.empty:
        st.markdown("**Laatste ontmoetingen**")
        show = result.h2h_recent[
            ["date", "home_team", "home_score", "away_score", "away_team", "tournament"]
        ].copy()
        show["date"] = show["date"].dt.date
        show.columns = ["Datum", "Thuis", "T", "U", "Uit", "Toernooi"]
        st.dataframe(show, hide_index=True, use_container_width=True)

st.caption(
    "Model: Poisson-verdeling op basis van vorm, FIFA-ranking en onderlinge "
    "historie. Bedoeld als indicatie, geen garantie."
)