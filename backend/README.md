# Backend

Django REST Framework exposes `GET /api/health/` in `config/urls.py`. A successful request returns HTTP 200 with `{"status":"ok"}`. This checks the API process only.

## Run without Docker

From this directory with Python 3.14 installed, run

```sh
python3.14 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python manage.py migrate
python manage.py runserver
```

Open http://127.0.0.1:8000/api/health/. Native and Docker development share the ignored `db.sqlite3` file. Run one stack at a time.

## Checks and schema changes

```sh
python manage.py check
python manage.py test
ruff check .
ruff format --check .
```

After editing models, run `python manage.py makemigrations`, review the generated migrations and apply them with `python manage.py migrate`. Commit migrations alongside model changes.
