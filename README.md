# Pulse90 Data API

Backend FastAPI privé utilisant EasySoccerData/Sofascore comme source complémentaire.

## Lancer localement

```powershell
$env:PULSE90_API_KEY = "une-cle-secrete-longue"
python -m pip install -r requirements.txt
uvicorn main:app --host 0.0.0.0 --port 10000
```

Endpoints protégés par `x-api-key` : `/api/live`, `/api/matches`, `/api/matches/{id}`, `/stats`, `/lineups`, `/events`, `/shots`.
`/health` reste public pour le contrôle de disponibilité Render.

Ne jamais placer `PULSE90_API_KEY` dans le code frontend ou dans un dépôt public.
