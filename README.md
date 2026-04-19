# orders-scrapper-ui

Subscription API for [meity-scrapper](../meity-scrapper) and [cci-scrapper](../cci-scrapper). Stores subscriber data in a local SQLite database; a cron job reads from it to run the scrapers and notify subscribers.

## Setup

```bash
poetry install
poetry run uvicorn app.main:app --reload
```

The database (`subscriptions.db`) is created automatically on first startup.

## API

### MEITY — Orders & Notices

**Subscribe**
```
POST /v1/subscribe/meity
{"email": "you@example.com"}
```

**Unsubscribe**
```
DELETE /v1/subscribe/meity
{"email": "you@example.com"}
```

---

### CCI — Antitrust Orders

**Subscribe**
```
POST /v1/subscribe/cci
{"email": "you@example.com", "case_number": "15", "case_year": "2024"}
```

**Unsubscribe**
```
DELETE /v1/subscribe/cci
{"email": "you@example.com", "case_number": "15", "case_year": "2024"}
```

---

### Response codes

| Code | Meaning |
|------|---------|
| 201  | Subscribed |
| 200  | Unsubscribed |
| 409  | Already subscribed |
| 404  | Subscription not found |
| 422  | Validation error (e.g. invalid email) |

## Interactive docs

Available at `http://localhost:8000/docs` when the server is running.
