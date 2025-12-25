# 🛒 Flyer Collection & Analysis System

Système complet de collecte, extraction OCR et visualisation de circulaires de supermarchés québécois.

## 🎯 Objectifs

- **Télécharger** les circulaires de 6 magasins (Adonis, Maxi, IGA, Metro, Super C, Provigo)
- **Extraire** les données des produits avec OCR (Tesseract)
- **Stocker** les données dans MongoDB
- **Visualiser** les données via une interface web
- **Automatiser** le processus avec Airflow (à venir)

## 🏗️ Architecture

```
┌─────────────────────────────────────────────────────────────┐
│                    DOCKER ENVIRONMENT                       │
├─────────────────────────────────────────────────────────────┤
│                                                              │
│  ┌──────────────────┐  ┌──────────────────┐                │
│  │  flyer-downloader│  │  ocr-service     │                │
│  │  (Python)        │  │  (Tesseract OCR) │                │
│  └────────┬─────────┘  └────────┬─────────┘                │
│           │                     │                          │
│           ▼─────────────────────▼                          │
│      ┌─────────────────┐                                  │
│      │   flyers_data   │◄─────── Volume (PDFs)           │
│      │   (Volume)      │                                  │
│      └────────┬────────┘                                  │
│              │                                            │
│              ▼                                            │
│      ┌────────────────────┐                             │
│      │    MongoDB         │                             │
│      │   flyers_db        │                             │
│      │   (Port 27017)     │                             │
│      └────────┬───────────┘                             │
│              │                                          │
│              ▼                                          │
│      ┌────────────────────┐                           │
│      │   viz-service      │  ◄─────── Flask Web      │
│      │   (Port 5000)      │         Dashboard         │
│      └────────────────────┘                           │
│                                                       │
└─────────────────────────────────────────────────────┘
```

## 📋 Prérequis

- Docker
- Docker Compose
- Au moins 4 GB RAM disponible
- ~500 MB d'espace disque (pour les PDFs et MongoDB)

## 🚀 Démarrage Rapide

### 1. Cloner et préparer

```bash
cd /chemin/vers/projetfinal-migd
```

### 2. Démarrer les services

```bash
# Méthode 1: Utiliser le script quickstart (recommandé)
./docker_quickstart.sh start

# OU Méthode 2: Utiliser docker-compose directement
docker-compose build
docker-compose up -d
```

### 3. Accéder au tableau de bord

Ouvrir le navigateur: **http://localhost:5000**

### 4. Télécharger les circulaires

```bash
./docker_quickstart.sh download
# OU
docker-compose exec flyer-downloader python download_flyers.py
```

### 5. Extraire les données avec OCR

```bash
./docker_quickstart.sh ocr
# OU
docker-compose exec ocr-service python ocr_service.py
```

## 📊 Interface Web (Dashboard)

L'interface accessible à http://localhost:5000 offre:

### Statistiques

- Total des produits extraits
- Nombre de magasins
- Nombre de circulaires
- Dernière mise à jour

### Filtrage et Recherche

- Filtrer par magasin
- Filtrer par date de circulaire
- Recherche textuelle dans les produits
- Pagination (50 produits par page)

### Données Affichées

| Colonne    | Description                      |
| ---------- | -------------------------------- |
| Magasin    | Nom du détaillant                |
| Circulaire | Date de la circulaire (YYYYMMDD) |
| Page       | Numéro de la page dans le PDF    |
| Produit    | Texte brut extrait par OCR       |
| Prix       | Valeurs extraites (en $)         |

## 🔧 Commandes Utiles

### Gestion des Services

```bash
# Démarrer les services
./docker_quickstart.sh start

# Arrêter les services
./docker_quickstart.sh stop

# Redémarrer les services
./docker_quickstart.sh restart

# Voir l'état des services
./docker_quickstart.sh ps
```

### Opérations

```bash
# Télécharger les circulaires
./docker_quickstart.sh download

# Extraire OCR
./docker_quickstart.sh ocr

# Voir les logs
./docker_quickstart.sh logs              # tous les logs
./docker_quickstart.sh logs viz-service  # logs du dashboard
./docker_quickstart.sh logs ocr-service  # logs OCR
./docker_quickstart.sh logs mongodb      # logs MongoDB
```

### Base de Données

```bash
# Se connecter à MongoDB
./docker_quickstart.sh mongodb

# Voir les statistiques
./docker_quickstart.sh stats

# Nettoyer tout (attention!)
./docker_quickstart.sh clean
```

## 📂 Structure des Fichiers

```
projetfinal-migd/
├── download_flyers.py              # Script de téléchargement
├── ocr_service.py                  # Service extraction OCR
├── viz_service.py                  # Service web dashboard
├── Dockerfile                      # Image pour downloader
├── Dockerfile.ocr                  # Image pour OCR
├── Dockerfile.viz                  # Image pour dashboard
├── docker-compose.yml              # Orchestration services
├── docker_quickstart.sh            # Script d'aide rapide
├── requirements.txt                # Dépendances Python
├── DOCKER_SETUP.md                 # Documentation Docker détaillée
├── flyers/                         # Dossier des PDFs (volume)
└── templates/
    └── dashboard.html              # Interface web
```

## 📡 API REST

Le service de visualisation expose une API REST:

### Endpoints

```
GET  /api/stats                      # Statistiques globales
GET  /api/products                   # Liste des produits (pagination)
GET  /api/products?retailer=maxi     # Filtrer par magasin
GET  /api/products?date=20251217     # Filtrer par date
GET  /api/products?page=2&limit=50   # Pagination
GET  /api/retailers                  # Liste des magasins
GET  /api/dates/<retailer>           # Dates disponibles pour un magasin
GET  /api/search?q=lait              # Recherche textuelle
GET  /api/health                     # Health check
```

### Exemple avec curl

```bash
# Voir les statistiques
curl http://localhost:5000/api/stats

# Obtenir les produits Maxi
curl "http://localhost:5000/api/products?retailer=maxi"

# Rechercher "lait"
curl "http://localhost:5000/api/search?q=lait"

# Vérifier la santé du service
curl http://localhost:5000/api/health
```

## 🗄️ MongoDB

### Accès à la Base de Données

```bash
# Via script quickstart
./docker_quickstart.sh mongodb

# Via docker-compose
docker-compose exec mongodb mongosh --username root --password rootpassword flyers_db
```

### Structure des Données

**Base de Données**: `flyers_db`
**Collection**: `products`

**Schéma d'un produit**:

```json
{
  "_id": ObjectId("..."),
  "retailer": "maxi",
  "date": "20251217",
  "page": 1,
  "raw_text": "Lait 2% 1L - 2.99",
  "prices": [2.99],
  "extracted_at": ISODate("2025-12-17T15:47:30.078Z")
}
```

### Requêtes Utiles

```javascript
// Voir tous les produits
db.products.find().limit(10);

// Compter les produits par magasin
db.products.aggregate([{ $group: { _id: "$retailer", count: { $sum: 1 } } }]);

// Produits les plus chers
db.products.find().sort({ "prices.0": -1 }).limit(10);

// Produits d'une date spécifique
db.products.find({ date: "20251217" });

// Statistiques par magasin
db.products.aggregate([
  {
    $group: {
      _id: "$retailer",
      total: { $sum: 1 },
      avg_price: { $avg: { $arrayElemAt: ["$prices", 0] } },
    },
  },
]);
```

## 🔐 Authentification

Les services utilisent les identifiants par défaut:

| Service | Utilisateur | Mot de passe |
| ------- | ----------- | ------------ |
| MongoDB | root        | rootpassword |

⚠️ **Important**: Changer les identifiants en production!

## ⚠️ Troubleshooting

### Le dashboard ne se charge pas

```bash
# Vérifier si Flask est actif
docker-compose logs viz-service

# Vérifier la connexion MongoDB
docker-compose exec viz-service curl http://mongodb:27017
```

### OCR ne trouve pas les PDFs

```bash
# Vérifier les fichiers
docker-compose exec ocr-service ls -la flyers/

# Télécharger d'abord les circulaires
./docker_quickstart.sh download
```

### MongoDB ne démarre pas

```bash
# Voir les logs détaillés
docker-compose logs mongodb

# Supprimer et recommencer
docker-compose down -v
docker-compose up -d
```

### Utilisation élevée de la mémoire

```bash
# Limiter les ressources dans docker-compose.yml
services:
  mongodb:
    deploy:
      resources:
        limits:
          memory: 1G
```

## 📈 Performances

| Opération                   | Temps Estimé | Notes                  |
| --------------------------- | ------------ | ---------------------- |
| Télécharger 6 circulaires   | 1-2 min      | Dépend de la connexion |
| OCR 1 circulaire (10 pages) | 2-3 min      | Tesseract est intensif |
| OCR toutes les circulaires  | 10-15 min    | 72 pages total         |
| Dashboard - charger stats   | <1 sec       | Requête rapide         |
| Recherche textuelle         | 1-5 sec      | Dépend de la taille    |

## 🔄 Workflow Complet

### Cycle Automatique (À Faire)

```
1. Chaque lundi 8h (Airflow)
   └─> download_flyers.py
   └─> ocr_service.py
   └─> Données → MongoDB
   └─> Visualisation mise à jour
```

### Cycle Manuel

```bash
# Semaine 1
./docker_quickstart.sh start     # Démarrer les services
./docker_quickstart.sh download  # Télécharger
./docker_quickstart.sh ocr       # Extraire OCR
# → Consulter http://localhost:5000

# Semaine 2
./docker_quickstart.sh download  # Nouveaux PDFs
./docker_quickstart.sh ocr       # Extraire (dedup automatique)
# → Consulter http://localhost:5000 (données cumulées)
```

## 🚀 Prochaines Étapes

### Court Terme

- [ ] Améliorer le parsing OCR pour mieux extraire les prix
- [ ] Ajouter des indices MongoDB pour les requêtes rapides
- [ ] Créer des exports CSV/Excel

### Moyen Terme

- [ ] Intégrer Airflow pour l'automatisation
- [ ] Ajouter MinIO pour le stockage en production
- [ ] Implémenter des alertes de prix

### Long Terme

- [ ] Connecter Tableau pour la BI
- [ ] Analyser les tendances de prix
- [ ] Comparer les prix entre magasins
- [ ] API pour applications externes

## 📚 Documentation Complète

Pour plus de détails, voir [DOCKER_SETUP.md](DOCKER_SETUP.md)

## 📞 Support

### Logs

```bash
./docker_quickstart.sh logs        # Tous les services
./docker_quickstart.sh logs mongodb # Service spécifique
```

### État des Services

```bash
./docker_quickstart.sh ps
docker ps
docker volume ls
```

### Diagnostics

```bash
# Vérifier la connectivité des services
docker-compose exec viz-service ping mongodb

# Tester l'API
curl http://localhost:5000/api/health
```

## 📄 Licence

Projet académique - MIGD Session 7

---

**Dernière mise à jour**: Décembre 2025
