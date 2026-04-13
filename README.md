# solver-cricsheet

Local Cricsheet mirror with every published match JSON file, a generated search index, and a small browser/API server.

## Setup

```bash
python3 scripts/setup_dataset.py
```

That command downloads:

- `https://cricsheet.org/downloads/all_json.zip`
- `https://cricsheet.org/register/people.csv`

It then extracts every match into `data/json/` and writes a searchable `data/index.json`.

## Run the local server

```bash
python3 server.py
```

Open `http://127.0.0.1:8000`.

## Endpoints

- `/` - browser UI
- `/api/summary` - dataset summary and counts
- `/api/matches` - paginated match index
- `/api/matches/<match_id>` - metadata for one match
- `/matches/<match_id>.json` - raw Cricsheet JSON

## Useful examples

```bash
curl 'http://127.0.0.1:8000/api/matches?page=1&page_size=5'
curl 'http://127.0.0.1:8000/api/matches?team=India&match_type=ODI'
curl 'http://127.0.0.1:8000/api/matches/1529794'
```
