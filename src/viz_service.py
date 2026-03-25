#!/usr/bin/env python3
"""
Data Visualization Service - Flask web interface for flyer price analysis.
Reads from PostgreSQL (loaded by src/load_db.py).

This is the app factory. Routes are split into:
  - src/api/routes.py          (22 JSON API endpoints)
  - src/api/normalization.py   (normalization metrics endpoint)
  - src/frontend/routes.py     (HTML page routes)
  - src/helpers.py             (shared DB connection & utility functions)
"""

from flask import Flask
import logging
import os

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

app = Flask(__name__)
app.secret_key = os.environ.get('FLASK_SECRET_KEY') or os.urandom(32)

# Register blueprints
from src.api.routes import api_bp
from src.api.normalization import normalization_bp
from src.api.chat import chat_bp
from src.frontend.routes import frontend_bp

app.register_blueprint(api_bp)
app.register_blueprint(normalization_bp)
app.register_blueprint(chat_bp)
app.register_blueprint(frontend_bp)

@app.after_request
def set_security_headers(response):
    response.headers['X-Content-Type-Options'] = 'nosniff'
    response.headers['X-Frame-Options'] = 'SAMEORIGIN'
    response.headers['Referrer-Policy'] = 'strict-origin-when-cross-origin'
    return response

if __name__ == '__main__':
    logger.info("Starting Data Visualization Service...")
    app.run(host='0.0.0.0', port=5000, debug=False)
