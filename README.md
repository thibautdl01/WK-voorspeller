# ⚽ Voetbal Voorspeller

Een dashboard dat de uitslag van een interland voorspelt op basis van recente
vorm, FIFA-ranking en onderlinge historie (head-to-head). Gebouwd met
[Streamlit](https://streamlit.io/).

## Lokaal draaien

```bash
pip install -r requirements.txt
streamlit run dashboard.py
```

De app opent in de browser op http://localhost:8501. Kies twee landen, stel de
sliders/parameters in en klik op **Voorspel**.

## Bestanden

| Bestand | Doel |
|---|---|
| `dashboard.py` | De Streamlit-interface (hoofdbestand voor Streamlit Cloud). |
| `prediction_engine.py` | De rekenlogica: Poisson-model voor de uitslagkansen. |
| `Voorspelling.py` | Het oorspronkelijke command-line analysescript. |
| `results.csv` | Historische interland-uitslagen. |
| `fifa_ranking-*.csv` | FIFA-ranglijsten. |
| `goalscorers.csv`, `shootouts.csv` | Aanvullende data. |

## Delen via Streamlit Cloud

1. Push deze map naar een GitHub-repository.
2. Ga naar [share.streamlit.io](https://share.streamlit.io/) en koppel de repo.
3. Stel als **Main file path** in: `dashboard.py`.

De CSV-databestanden zitten in de repo, dus de app werkt zonder extra
configuratie.
