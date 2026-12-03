# API Voltcare — FastAPI + PostgreSQL

Backend branché sur la base PostgreSQL **`voltcare`** (dump `volteo.sql`, format pg_dump custom).
Le schéma existant est utilisé tel quel : l'API ne crée ni ne modifie aucune table.

Stack : FastAPI · SQLAlchemy 2 · psycopg 3 · Pydantic 2 · JWT (PyJWT) · bcrypt.

## Démarrage (Windows)

```powershell
cd backend
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env            # puis renseigner PGPASSWORD et JWT_SECRET

python -m scripts.check_db        # connexion + nombre de lignes par table
python -m scripts.restore_db      # seulement si la base est vide : importe volteo.sql
fastapi dev app/main.py           # http://localhost:8000  (rechargement automatique)
```

Documentation interactive : **http://localhost:8000/api/docs** (Swagger) · `/api/redoc`.
Production : `fastapi run app/main.py --port 8000` avec `ENVIRONMENT=production` et un vrai `JWT_SECRET`.

`python -m scripts.restore_db --clean` écrase les tables existantes : uniquement pour repartir du dump.

Frontend : dans le `.env` racine, `VITE_API_URL=http://localhost:8000` active l'envoi réel des formulaires.

## Organisation

```
app/
  main.py          application, CORS, gestion d'erreurs ({ "error", "details" })
  config.py        variables d'environnement (.env)
  database.py      moteur SQLAlchemy, session par requête
  models.py        les 22 tables de la base, à l'identique
  schemas.py       schémas Pydantic (lecture / écriture générés depuis models.py)
  security.py      bcrypt, JWT, garde admin, limiteur de débit
  crud.py          fabrique de routes CRUD (liste filtrée/paginée, détail, création, modification, suppression)
  services/leads.py  rattachement des demandes aux leads + journal lead_events
  routers/         catalog.py · forms.py · auth.py · admin.py
scripts/           check_db.py · restore_db.py
```

## Multi-site

Les tables métier ont `site_id` (`hybride-center`, `ionifix`, `bsd-power`) et `site` (`voltcare`).
L'API lit et écrit uniquement pour `SITE_ID` / `SITE` (`.env`). Les tables de référence
(brands, vehicle_models, symptoms, fault_codes, guides, users) sont communes.

## Routes publiques

| Méthode | Route | Description |
|---|---|---|
| GET | `/api/health` | État + base connectée |
| GET | `/api/brands`, `/api/brands/{slug}` | Marques (+ modèles) |
| GET | `/api/vehicle-models?brand=&year=&powertrain=` | Modèles |
| GET | `/api/vehicle-models/{slug}` | Modèle + produits compatibles |
| GET | `/api/categories` | Catégories de produits |
| GET | `/api/products?category=&q=&vehicle=&brand=&in_stock=&sort=` | Produits (`sort` : pertinence, prix, -prix, nom, recent) |
| GET | `/api/products/{slug}` | Produit + véhicules compatibles |
| GET | `/api/symptoms`, `/api/fault-codes`, `/api/fault-codes/{code}` | Aide au diagnostic |
| GET | `/api/guides`, `/api/guides/{slug}` | Guides |
| POST | `/api/leads` | Formulaire contact / devis → `contact_requests` + `leads` + `lead_events` |
| POST | `/api/orders` | Commande → `orders` + `order_items`, stock décrémenté, lead « boutique » |

Envois publics limités à 10 par IP et par route sur 15 min. Un lead existant (même e-mail ou
téléphone) est enrichi au lieu d'être dupliqué.

## Back-office (`/api/admin/*`, jeton requis)

`POST /api/auth/login { email, password }` → `{ token }` (table `users`, `is_admin = true`, hashes bcrypt existants).
Ensuite : en-tête `Authorization: Bearer <token>` (bouton **Authorize** dans Swagger).

CRUD avec `?q=`, filtres par colonne, `?sort=col` / `?sort=-col`, `?from=&to=`, `?limit=&offset=` :
`leads`, `appointments`, `documents`, `expenses`, `products`, `brands`, `vehicle-models`, `symptoms`, `fault-codes`, `guides`.
Lecture + statut seulement : `contact-requests`, `diagnostic-requests`, `orders`, `mail-messages`.
Lecture seule : `lead-events`, `calls`, `call-reports`.

Extras : `GET /leads/{id}/timeline`, `POST /leads/{id}/events`, `GET /calls/{id}/full` (transcription + rapport),
`GET /orders/{id}/items`, `GET|PUT /products/{id}/compatibility`, `GET /settings`, `PUT /settings/{key}`,
`GET /stats?date_from=&date_to=`, `POST /api/auth/change-password`.

Un changement de statut d'un lead ajoute automatiquement un événement `status` dans `lead_events`.
