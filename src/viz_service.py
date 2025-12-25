#!/usr/bin/env python3
"""
Data Visualization Service - Flask web interface to view MongoDB data
Provides REST API and web dashboard for flyer data
"""

from flask import Flask, render_template, jsonify, request
from pymongo import MongoClient, DESCENDING
from pymongo.errors import ConnectionFailure
from datetime import datetime
import os
import logging

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

app = Flask(__name__)

# Configuration
MONGO_URL = os.getenv("MONGO_URL", "mongodb://root:rootpassword@mongodb:27017/")
MONGO_DB = "flyers_db"

# MongoDB connection
def get_db():
    """Get MongoDB database connection"""
    try:
        client = MongoClient(MONGO_URL, serverSelectionTimeoutMS=5000)
        client.admin.command('ping')
        return client[MONGO_DB]
    except ConnectionFailure as e:
        logger.error(f"MongoDB connection failed: {e}")
        return None


@app.route('/')
def dashboard():
    """Main dashboard"""
    return render_template('dashboard.html')


@app.route('/api/stats')
def get_stats():
    """Get overall statistics"""
    db = get_db()
    if db is None:
        return jsonify({'error': 'Database connection failed'}), 500
    
    try:
        products_collection = db['products']
        
        stats = {
            'total_products': products_collection.count_documents({}),
            'retailers': list(products_collection.distinct('retailer')),
            'dates': list(products_collection.distinct('date')),
            'last_updated': products_collection.find_one(
                sort=[('extracted_at', DESCENDING)]
            )
        }
        
        if stats['last_updated']:
            stats['last_updated'] = str(stats['last_updated'].get('extracted_at', ''))
        
        return jsonify(stats)
    except Exception as e:
        return jsonify({'error': str(e)}), 500


@app.route('/api/products')
def get_products():
    """Get products with optional filtering"""
    db = get_db()
    if db is None:
        return jsonify({'error': 'Database connection failed'}), 500
    
    try:
        products_collection = db['products']
        
        # Get query parameters for filtering
        retailer = request.args.get('retailer')
        date = request.args.get('date')
        page = int(request.args.get('page', 1))
        limit = int(request.args.get('limit', 50))
        
        # Build filter
        filter_query = {}
        if retailer:
            filter_query['retailer'] = retailer
        if date:
            filter_query['date'] = date
        
        # Execute query with pagination
        skip = (page - 1) * limit
        products = list(
            products_collection.find(filter_query)
            .sort('_id', DESCENDING)
            .skip(skip)
            .limit(limit)
        )
        
        # Convert ObjectId to string for JSON serialization
        for product in products:
            product['_id'] = str(product['_id'])
            if 'extracted_at' in product:
                product['extracted_at'] = str(product['extracted_at'])
        
        total = products_collection.count_documents(filter_query)
        
        return jsonify({
            'products': products,
            'total': total,
            'page': page,
            'limit': limit,
            'pages': (total + limit - 1) // limit
        })
    except Exception as e:
        return jsonify({'error': str(e)}), 500


@app.route('/api/retailers')
def get_retailers():
    """Get list of retailers in database"""
    db = get_db()
    if db is None:
        return jsonify({'error': 'Database connection failed'}), 500
    
    try:
        products_collection = db['products']
        retailers = products_collection.distinct('retailer')
        return jsonify({'retailers': retailers})
    except Exception as e:
        return jsonify({'error': str(e)}), 500


@app.route('/api/dates/<retailer>')
def get_dates_for_retailer(retailer):
    """Get available dates for a specific retailer"""
    db = get_db()
    if db is None:
        return jsonify({'error': 'Database connection failed'}), 500
    
    try:
        products_collection = db['products']
        dates = products_collection.find(
            {'retailer': retailer}
        ).distinct('date')
        return jsonify({'dates': sorted(dates, reverse=True)})
    except Exception as e:
        return jsonify({'error': str(e)}), 500


@app.route('/api/search')
def search_products():
    """Search products by text"""
    db = get_db()
    if db is None:
        return jsonify({'error': 'Database connection failed'}), 500
    
    try:
        query = request.args.get('q', '')
        if len(query) < 2:
            return jsonify({'error': 'Query too short'}), 400
        
        products_collection = db['products']
        
        # Search in raw_text field
        results = list(
            products_collection.find(
                {'raw_text': {'$regex': query, '$options': 'i'}}
            ).limit(100)
        )
        
        for product in results:
            product['_id'] = str(product['_id'])
            if 'extracted_at' in product:
                product['extracted_at'] = str(product['extracted_at'])
        
        return jsonify({'results': results})
    except Exception as e:
        return jsonify({'error': str(e)}), 500


@app.route('/api/health')
def health_check():
    """Health check endpoint"""
    db = get_db()
    if db is not None:
        return jsonify({'status': 'healthy', 'database': 'connected'}), 200
    else:
        return jsonify({'status': 'unhealthy', 'database': 'disconnected'}), 503


if __name__ == '__main__':
    logger.info("Starting Data Visualization Service...")
    app.run(host='0.0.0.0', port=5000, debug=False)
