# MongoDB Schema and Configuration

## Database Overview

**Database Name**: `flyers_db`

This MongoDB database stores all extracted flyer data from OCR processing.

## Collections

### products

Main collection for storing extracted product information from flyers.

#### Schema

```javascript
{
  "_id": ObjectId,                 // MongoDB auto-generated ID
  "retailer": String,              // Store name (e.g., "maxi", "iga", "metro")
  "date": String,                  // Flyer date in YYYYMMDD format
  "page": Number,                  // Page number in PDF
  "name": String,                  // Extracted product name using dictionary matching
  "raw_text": String,              // Raw text extracted by OCR/PDF
  "prices": [Number],              // Array of extracted prices (e.g., [2.99, 3.49])
  "origin": String,                // Product origin if detected (e.g., "Canada", "Quebec")
  "brand": String,                 // Product brand if detected (e.g., "Natrel", "Tropicana")
  "size": String,                  // Product size if detected (e.g., "1L", "500g", "2kg")
  "extracted_at": ISODate          // Timestamp when data was extracted
}
```

#### Example Document

```javascript
{
  "_id": ObjectId("65a7f3e2d1c8f4a1b2c3d4e5"),
  "retailer": "maxi",
  "date": "20251217",
  "page": 3,
  "name": "Lait",
  "raw_text": "Lait 2% 1L Natrel Reg.3.99 2.99",
  "prices": [2.99],
  "origin": "Canada",
  "brand": "Natrel",
  "size": "1L",
  "extracted_at": ISODate("2025-12-17T15:47:30.078Z")
}
```

## Indexes

Recommended indexes for optimal query performance:

```javascript
// Compound index for most common queries
db.products.createIndex({ retailer: 1, date: 1 });

// Text index for full-text search
db.products.createIndex({ raw_text: "text" });

// Index for date-based queries
db.products.createIndex({ date: 1 });

// Index for pagination
db.products.createIndex({ _id: 1, retailer: 1 });
```

Create these indexes from MongoDB shell:

```bash
docker-compose exec mongodb mongosh --username root --password rootpassword flyers_db
```

Then:

```javascript
use flyers_db;
db.products.createIndex({ "retailer": 1, "date": 1 });
db.products.createIndex({ "raw_text": "text" });
db.products.createIndex({ "date": 1 });
```

## Retailers

Current retailers in the system:

| Code    | Name    | First Flyer | Status   |
| ------- | ------- | ----------- | -------- |
| adonis  | Adonis  | 2025-12-11  | ✓ Active |
| maxi    | Maxi    | 2025-12-17  | ✓ Active |
| iga     | IGA     | 2025-12-17  | ✓ Active |
| metro   | Metro   | 2025-12-17  | ✓ Active |
| superc  | Super C | 2025-12-17  | ✓ Active |
| provigo | Provigo | 2025-12-17  | ✓ Active |

## Useful Queries

### Basic Queries

```javascript
// Find all products
db.products.find();

// Find products from a specific retailer
db.products.find({ retailer: "maxi" });

// Find products from a specific date
db.products.find({ date: "20251217" });

// Find products with a specific price range
db.products.find({ prices: { $gte: 2.0, $lte: 5.0 } });
```

### Aggregation Queries

```javascript
// Count products by retailer
db.products.aggregate([{ $group: { _id: "$retailer", count: { $sum: 1 } } }]);

// Average price by retailer
db.products.aggregate([
  {
    $group: {
      _id: "$retailer",
      avg_price: { $avg: { $arrayElemAt: ["$prices", 0] } },
    },
  },
]);

// Products per date
db.products.aggregate([
  { $group: { _id: "$date", count: { $sum: 1 } } },
  { $sort: { _id: -1 } },
]);

// Most common price points
db.products.aggregate([
  { $unwind: "$prices" },
  { $group: { _id: "$prices", count: { $sum: 1 } } },
  { $sort: { count: -1 } },
  { $limit: 20 },
]);

// Pages per flyer
db.products.aggregate([
  {
    $group: {
      _id: { retailer: "$retailer", date: "$date" },
      max_page: { $max: "$page" },
    },
  },
]);

// Products with multiple prices
db.products.aggregate([
  { $match: { prices: { $size: { $gt: 1 } } } },
  { $limit: 10 },
]);
```

### Full-Text Search

```javascript
// Search for milk products
db.products.find({ $text: { $search: "lait" } });

// Search with multiple terms
db.products.find({ $text: { $search: "fromage oka" } });

// Exclude terms
db.products.find({ $text: { $search: "lait -skim" } });
```

### Advanced Queries

```javascript
// Find all products and count them
db.products.countDocuments();

// Find products by retailer with count
db.products.aggregate([
  { $group: { _id: "$retailer", count: { $sum: 1 } } },
  { $sort: { count: -1 } },
]);

// Find latest flyers
db.products.aggregate([
  { $group: { _id: "$retailer", latest_date: { $max: "$date" } } },
]);

// Find duplicates (same text)
db.products.aggregate([
  {
    $group: {
      _id: "$raw_text",
      count: { $sum: 1 },
      retailers: { $push: "$retailer" },
    },
  },
  { $match: { count: { $gt: 1 } } },
]);

// Statistics summary
db.products.aggregate([
  {
    $facet: {
      by_retailer: [{ $group: { _id: "$retailer", count: { $sum: 1 } } }],
      by_date: [{ $group: { _id: "$date", count: { $sum: 1 } } }],
      total: [{ $count: "count" }],
    },
  },
]);
```

## Data Maintenance

### Backup

```bash
# Backup the entire database
docker-compose exec mongodb mongodump \
  --username root \
  --password rootpassword \
  --out /data/db/backup

# Backup specific collection
docker-compose exec mongodb mongodump \
  --username root \
  --password rootpassword \
  --db flyers_db \
  --collection products \
  --out /data/db/backup
```

### Restore

```bash
# Restore from backup
docker-compose exec mongodb mongorestore \
  --username root \
  --password rootpassword \
  /data/db/backup
```

### Delete Old Data

```javascript
// Delete products older than 3 months
db.products.deleteMany({
  extracted_at: {
    $lt: new Date(new Date().getTime() - 90 * 24 * 60 * 60 * 1000),
  },
});

// Delete specific retailer's data
db.products.deleteMany({ retailer: "maxi" });

// Delete documents with null prices
db.products.deleteMany({ prices: null });
```

## Monitoring

### Check Database Size

```bash
docker-compose exec mongodb mongosh --username root --password rootpassword flyers_db
```

Then in mongosh:

```javascript
// Database stats
db.stats();

// Collection stats
db.products.stats();

// Storage info
db.products.storageSize();
```

### Monitor Queries

```javascript
// Find slow queries
db.system.profile.find({ millis: { $gt: 1000 } }).pretty();

// Count operations by type
db.system.profile.aggregate([{ $group: { _id: "$op", count: { $sum: 1 } } }]);
```

## Connection Strings

### From Docker Containers

```
mongodb://root:rootpassword@mongodb:27017/flyers_db
```

### From Host Machine

```
mongodb://root:rootpassword@localhost:27017/flyers_db
```

### For Tools (Compass, Studio 3T)

```
mongodb://root:rootpassword@localhost:27017/
```

## Data Growth Estimation

| Flyers            | Products | Database Size |
| ----------------- | -------- | ------------- |
| 2 (11+16 pages)   | ~500     | ~5 MB         |
| 8 (all retailers) | ~2000    | ~20 MB        |
| 52 (1 year)       | ~26000   | ~260 MB       |

## Security Notes

**Current Setup (Development Only)**:

- Default credentials: root / rootpassword
- No network isolation
- No SSL/TLS encryption
- Port 27017 exposed

**For Production**:

- [ ] Change default credentials
- [ ] Enable authentication
- [ ] Use SSL/TLS
- [ ] Restrict network access
- [ ] Enable auditing
- [ ] Regular backups
- [ ] Replication setup

Example production setup:

```yaml
mongodb:
  environment:
    MONGO_INITDB_ROOT_USERNAME: ${MONGO_USER}
    MONGO_INITDB_ROOT_PASSWORD: ${MONGO_PASSWORD}
  ports: [] # Don't expose port
  networks:
    - internal-network # Separate from public network
```

## Performance Optimization

### Query Optimization

```javascript
// Explain query plan
db.products.find({ retailer: "maxi" }).explain("executionStats");

// Use indexes
db.products
  .find({ retailer: "maxi", date: "20251217" })
  .hint({ retailer: 1, date: 1 });

// Limit fields returned
db.products.find(
  { retailer: "maxi" },
  { raw_text: 1, prices: 1 } // Only these fields
);
```

### Aggregation Pipeline Optimization

```javascript
// Put $match early to reduce documents
db.products.aggregate([
  { $match: { retailer: "maxi" } }, // Filter early
  { $group: { _id: "$date", count: { $sum: 1 } } },
  { $sort: { count: -1 } },
]);
```

---

**Last Updated**: December 2025
