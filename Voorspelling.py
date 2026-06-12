import os
import pandas as pd

# Pad van de map waarin dit script staat, zodat de CSV's ook op een andere
# computer gevonden worden (relatief i.p.v. een vast pad).
BASE_DIR = os.path.dirname(os.path.abspath(__file__))

# Bestanden inladen (relatief t.o.v. dit script)
df_results = pd.read_csv(os.path.join(BASE_DIR, "results.csv"))
df_ranking = pd.read_csv(os.path.join(BASE_DIR, "fifa_ranking-2024-06-20.csv"))

# Teams definiëren
team_a = "Netherlands"
team_b = "Argentina"

# 1. HEAD-TO-HEAD (Historie)
h2h = df_results[
    ((df_results['home_team'] == team_a) & (df_results['away_team'] == team_b)) |
    ((df_results['home_team'] == team_b) & (df_results['away_team'] == team_a))
    ].copy()

aantal_duels = len(h2h)

# 2. FIFA RANKING OPZOEKEN
# We pakken de laatste ranking van beide teams
rank_a = df_ranking[df_ranking['country_full'] == team_a]['rank'].iloc[-1]
rank_b = df_ranking[df_ranking['country_full'] == team_b]['rank'].iloc[-1]

print(f"--- Analyse: {team_a} vs {team_b} ---")
print(f"FIFA Ranking: {team_a}: {rank_a}e | {team_b}: {rank_b}e")
print(f"Totaal aantal ontmoetingen in historie: {aantal_duels}")

if aantal_duels > 0:
    # Doelpunten berekenen
    goals_a = h2h.apply(lambda x: x['home_score'] if x['home_team'] == team_a else x['away_score'], axis=1).sum()
    goals_b = h2h.apply(lambda x: x['home_score'] if x['home_team'] == team_b else x['away_score'], axis=1).sum()

    avg_a = goals_a / aantal_duels
    avg_b = goals_b / aantal_duels

    # Winst/Gelijk/Verlies tellen voor Team A
    winst_a = len(h2h[((h2h['home_team'] == team_a) & (h2h['home_score'] > h2h['away_score'])) |
                      ((h2h['away_team'] == team_a) & (h2h['away_score'] > h2h['home_score']))])
    winst_b = len(h2h[((h2h['home_team'] == team_b) & (h2h['home_score'] > h2h['away_score'])) |
                      ((h2h['away_team'] == team_b) & (h2h['away_score'] > h2h['home_score']))])
    gelijk = aantal_duels - winst_a - winst_b

    print(f"\nHistorische resultaten:")
    print(f"- Winst {team_a}: {winst_a}")
    print(f"- Winst {team_b}: {winst_b}")
    print(f"- Gelijkspel: {gelijk}")
    print(f"- Gem. doelpunten {team_a}: {avg_a:.2f}")
    print(f"- Gem. doelpunten {team_b}: {avg_b:.2f}")

    # Eenvoudige voorspelling logica
    print("\n--- Conclusie ---")
    if rank_a < rank_b:
        print(f"Op basis van FIFA ranking is {team_a} de favoriet.")
    else:
        print(f"Op basis van FIFA ranking is {team_b} de favoriet.")
else:
    print("Geen historische data gevonden voor deze twee teams.")