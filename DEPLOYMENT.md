# Deploiement en production — Railway

## Architecture

- **Local (Docker Compose)** : PostgreSQL + Flask viz-service + pipeline d'extraction
- **Production (Railway)** : PostgreSQL (add-on) + Flask viz-service (Dockerfile)
- Le pipeline d'extraction tourne **localement seulement** (GPU, VLM, normalization)
- `load_db.py` charge les donnees dans les **deux** BD simultanement

## URL de production

- https://nutriprix.ca (domaine custom)
- https://nutriprix-production.up.railway.app (domaine Railway)

## Projet Railway

- Projet : `dazzling-quietude` (ID: `695651b0-ccc3-4a9f-9590-220dc35f49ba`)
- Service web : `nutriprix`
- Base de donnees : PostgreSQL (add-on Railway)

---

## Mise a jour hebdomadaire (apres extraction)

Apres avoir extrait et normalise de nouvelles circulaires :

```bash
# 1. Exporter PRODUCTION_DATABASE_URL depuis .env
export $(grep PRODUCTION_DATABASE_URL .env | xargs)

# 2. Charger les donnees (local Docker + production Railway)
python src/load_db.py

# La sortie devrait montrer :
#   PRODUCTION DATABASE LOADER
#   -> X product rows loaded (N new files, M updated)
```

Le chargement est **incremental** (hashes SHA-256) — seuls les fichiers nouveaux/modifies sont charges.

## Deployer des changements de code

```bash
# 1. Se placer dans le dossier du projet
cd /Users/arnaudblanchet/Desktop/École/MIGD/Session\ 7/TravailFinal/projetfinal-migd

# 2. S'assurer d'etre connecte a Railway
railway status
# Si deconnecte : railway login

# 3. Deployer
railway up --detach

# 4. Verifier les logs
railway logs

# 5. Tester
curl -s -o /dev/null -w "%{http_code}" https://nutriprix-production.up.railway.app/deals
# Devrait retourner 200
```

Le deploiement utilise le `Dockerfile` a la racine (image slim ~50MB, pas de torch/sentence_transformers).

## Redemarrer le service (sans rebuild)

```bash
railway service restart
```

---

## Configuration initiale (deja faite, pour reference)

### 1. Creer le projet Railway

```bash
brew install railway
railway login
railway init  # Creer un nouveau projet
```

### 2. Ajouter PostgreSQL

```bash
railway add --database postgres
```

### 3. Creer le service web

```bash
railway service --name nutriprix
```

### 4. Variables d'environnement (dans Railway dashboard)

| Variable | Valeur | Notes |
|----------|--------|-------|
| `DATABASE_URL` | `${{Postgres.DATABASE_URL}}` | Reference interne Railway (auto) |
| `OPENAI_API_KEY` | `sk-proj-...` | Pour le chatbot |
| `PYTHONPATH` | `/app` | Pour les imports Python |

### 5. Generer un domaine

```bash
railway domain
# -> nutriprix-production.up.railway.app
```

### 6. Premier chargement de donnees

```bash
export $(grep PRODUCTION_DATABASE_URL .env | xargs)
python src/load_db.py
```

### 7. Deployer

```bash
railway up --detach
```

---

## Domaine custom (nutriprix.ca)

### Etape 1 : Ajouter le domaine dans Railway

Dans le dashboard Railway > service `nutriprix` > Settings > Domains > "Custom Domain" :
- Entrer `nutriprix.ca`

Railway affichera un **CNAME target** (ex: `nutriprix-production.up.railway.app`).

### Etape 2 : Configurer le DNS chez le registraire

Aller dans le panneau DNS du registraire (ex: Namecheap, GoDaddy, Google Domains) :

**Pour le domaine racine (`nutriprix.ca`)** :
- Type: `CNAME` (ou `ALIAS`/`ANAME` si le registraire le supporte)
- Host: `@`
- Value: le CNAME target de Railway (ex: `nutriprix-production.up.railway.app`)

**Si le registraire ne supporte pas CNAME sur la racine** :
- Utiliser `www.nutriprix.ca` comme CNAME
- Ajouter une redirection 301 de `nutriprix.ca` vers `www.nutriprix.ca`

**Alternative** : Utiliser Cloudflare comme DNS (gratuit) — supporte le CNAME flattening sur la racine.

### Etape 3 : Attendre la propagation DNS

- Propagation : 5 min a 48h (generalement < 1h)
- Verifier : `dig nutriprix.ca` ou https://dnschecker.org

### Etape 4 : SSL automatique

Railway genere automatiquement un certificat SSL (Let's Encrypt) une fois le DNS pointe.

---

## Fichiers de deploiement

| Fichier | Role |
|---------|------|
| `Dockerfile` | Image Docker pour Railway (slim, requirements-web.txt) |
| `railway.json` | Config Railway (builder: DOCKERFILE) |
| `.railwayignore` | Exclut data/, .venv/, docs/, scripts/, tests/ |
| `requirements-web.txt` | Deps web seulement (pas de torch) |
| `Procfile` | Fallback si Dockerfile n'est pas utilise |

## Variables d'environnement locales (.env)

```
PRODUCTION_DATABASE_URL=postgresql://postgres:xxx@shuttle.proxy.rlwy.net:38298/railway
```

Necessaire pour que `load_db.py` charge aussi dans la BD production.

---

## Depannage

### 502 Bad Gateway
- Verifier que le Dockerfile utilise `${PORT:-5000}` (Railway injecte son propre port)
- Verifier les logs : `railway logs`

### Donnees manquantes en production
```bash
export $(grep PRODUCTION_DATABASE_URL .env | xargs)
python src/load_db.py --reset  # Reset complet si necessaire
```

### Image trop grosse / build lent
- S'assurer que `.railwayignore` exclut `data/`, `.venv/`, etc.
- Le Dockerfile utilise `requirements-web.txt` (~6 deps) et non `requirements.txt` (~30 deps avec torch)

### Tester la connexion a la BD production
```bash
export $(grep PRODUCTION_DATABASE_URL .env | xargs)
psql "$PRODUCTION_DATABASE_URL" -c "SELECT COUNT(*) FROM fact_price;"
```
