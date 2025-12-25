# Docker Setup Guide

## Current Architecture

### Services Configured (Ready to Use)

- **flyer-downloader**: Python container for downloading flyers from circulaires.com
- **mongodb**: NoSQL database (MongoDB 7.0) for storing extracted product data
- **ocr-service**: Python service using Tesseract OCR to extract text and data from PDFs
- **viz-service**: Flask web dashboard for visualizing MongoDB data (Port 5000)

### Services Commented Out (For Future Implementation)

- **airflow**: Orchestration and scheduling
- **minio**: S3-compatible object storage for flyer PDFs

## Building and Running

### Build all Docker images

```bash
docker-compose build
```

### Start all services

```bash
docker-compose up -d
```

### View logs

```bash
docker-compose logs -f
# or specific service
docker-compose logs -f viz-service
docker-compose logs -f ocr-service
docker-compose logs -f mongodb
```

### Stop all services

```bash
docker-compose down
```

### Stop services but keep data

```bash
docker-compose stop
docker-compose start
```

## Services Overview

### 1. MongoDB Database
- **Container**: flyer-mongodb
- **Port**: 27017 (internal), exposed on host for debugging
- **Credentials**: root / rootpassword
- **Data**: Persists in `mongodb_data` volume
- **Health Check**: Automatically verifies connection

**Access from containers**:
```
mongodb://root:rootpassword@mongodb:27017/
```

**Access from host (for database tools)**:
```
mongodb://root:rootpassword@localhost:27017/
```

### 2. Data Visualization Dashboard
- **Container**: flyer-viz
- **Port**: 5000
- **URL**: http://localhost:5000
- **Framework**: Flask + MongoDB
- **Features**:
  - View all extracted products
  - Filter by retailer and date
  - Search products
  - Statistics dashboard
  - Pagination

**Accessing the Dashboard**:
1. Start the services: `docker-compose up -d`
2. Wait for MongoDB to be ready (check health: `docker-compose logs mongodb`)
3. Open browser: http://localhost:5000

**API Endpoints**:
```
GET /api/stats                      # Overall statistics
GET /api/products                   # Get products (with pagination)
GET /api/retailers                  # List retailers
GET /api/dates/<retailer>          # Get dates for retailer
GET /api/search?q=<query>          # Search products
GET /api/health                     # Health check
```

### 3. OCR Service
- **Container**: flyer-ocr
- **Purpose**: Extract text and data from PDF flyers
- **Technologies**: 
  - Tesseract OCR (with French language support)
  - pdf2image (converts PDFs to images)
  - PyMongo (stores data in MongoDB)

**Features**:
- Reads all PDFs from `/app/flyers` volume
- Extracts text using Tesseract OCR
- Parses product information (names, prices)
- Saves to MongoDB with deduplication
- Logs all operations

**Database Collection**:
```
Database: flyers_db
Collection: products
Fields:
  - retailer: Store name (e.g., "maxi")
  - date: Flyer date in YYYYMMDD format
  - page: Page number in PDF
  - raw_text: Extracted text from OCR
  - prices: Extracted prices (array of floats)
  - extracted_at: Timestamp of extraction
```

**Running OCR manually**:
```bash
# Inside the container
docker-compose exec ocr-service python ocr_service.py

# Or run from host
docker-compose exec ocr-service python -c "from ocr_service import main; main()"
```

### 4. Flyer Downloader
- **Container**: flyer-downloader
- **Purpose**: Download circulaires from circulaires.com
- **Retailers**: Adonis, Maxi, IGA, Metro, Super C, Provigo
- **Storage**: `/app/flyers` volume (shared with ocr-service)

**Running downloads manually**:
```bash
docker-compose exec flyer-downloader python download_flyers.py
```

## Workflow

### Complete Data Pipeline:
```
1. flyer-downloader
   └─> Downloads PDFs from circulaires.com
   └─> Saves to flyers_data volume

2. ocr-service
   └─> Reads PDFs from flyers_data volume
   └─> Extracts text using Tesseract OCR
   └─> Parses products and prices
   └─> Stores in MongoDB

3. viz-service
   └─> Connects to MongoDB
   └─> Provides REST API
   └─> Serves web dashboard
   └─> Accessible at http://localhost:5000
```

## Storage

### Volumes
- **flyers_data**: PDF files downloaded from circulaires.com
- **mongodb_data**: MongoDB database files (persistent)
- **mongodb_config**: MongoDB configuration (persistent)

**View volume information**:
```bash
docker volume inspect flyers_data
docker volume inspect mongodb_data
```

**Delete all volumes** (WARNING - loses data):
```bash
docker volume prune
```

## Networking

All services communicate through the `flyer-network` bridge network.

**Service hostnames** (accessible within containers):
- `mongodb:27017`
- `flyer-downloader`
- `ocr-service`
- `viz-service:5000`

## Troubleshooting

### MongoDB Connection Issues
```bash
# Check if MongoDB is running
docker-compose ps

# View MongoDB logs
docker-compose logs mongodb

# Test connection
docker-compose exec mongodb mongosh --username root --password rootpassword admin
```

### OCR Service Not Processing
```bash
# Check if PDFs exist
docker-compose exec ocr-service ls -la flyers/

# Check logs
docker-compose logs ocr-service

# Run OCR manually to see errors
docker-compose exec ocr-service python ocr_service.py
```

### Dashboard Not Loading
```bash
# Check if Flask service is running
docker-compose logs viz-service

# Test API endpoint
curl http://localhost:5000/api/health

# Check database connection
docker-compose exec viz-service curl http://mongodb:27017
```

## Next Steps (When Ready)

### 1. Add Airflow for Orchestration
Uncomment the `airflow` service in `docker-compose.yml`:
- Schedule OCR extraction and downloads
- Monitor execution history
- Retry failed operations

### 2. Add MinIO for Object Storage
Uncomment the `minio` service:
- S3-compatible storage for PDFs
- Better scalability than local volumes
- Tableau integration

### 3. Connect Tableau
Once all services are ready:
- Connect Tableau to MongoDB for data visualization
- Create dashboards for price trends, product analysis
- Schedule automatic report generation

## Development Tips

### Access MongoDB directly from host
```bash
# Install MongoDB client tools if needed
mongosh mongodb://root:rootpassword@localhost:27017/

# View all databases
show databases

# Switch to flyers database
use flyers_db

# View products
db.products.find().limit(5)

# Count products by retailer
db.products.aggregate([
  { $group: { _id: "$retailer", count: { $sum: 1 } } }
])
```

### View extracted data structure
```bash
# Connect to MongoDB
docker-compose exec mongodb mongosh --username root --password rootpassword flyers_db

# Find one product
db.products.findOne()

# Get sample by retailer
db.products.findOne({ retailer: "maxi" })
```

### Scale OCR Processing
To process multiple flyers in parallel, you can run multiple OCR service instances:
```bash
docker-compose up -d --scale ocr-service=3
```

## Performance Notes

- **OCR Processing**: Slower operation, depends on PDF complexity
  - ~1-2 minutes per 10-page PDF on standard hardware
  - French language support included
  - Higher DPI (150) for better accuracy

- **MongoDB**: Fast queries with indexing
  - Automatic health checks every 10 seconds
  - Data persists across container restarts

- **Flask Dashboard**: Responsive with pagination
  - Loads 50 products per page
  - Search limited to 100 results to avoid slowness
  - Real-time stats from MongoDB
