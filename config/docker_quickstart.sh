#!/bin/bash
# Docker Quick Start Script for Flyer Collection System

set -e

RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m' # No Color

echo -e "${GREEN}================================${NC}"
echo -e "${GREEN}Flyer Collection System - Docker${NC}"
echo -e "${GREEN}================================${NC}\n"

# Check if docker and docker-compose are installed
if ! command -v docker &> /dev/null; then
    echo -e "${RED}Docker is not installed${NC}"
    exit 1
fi

if ! command -v docker-compose &> /dev/null; then
    echo -e "${RED}Docker Compose is not installed${NC}"
    exit 1
fi

echo -e "${GREEN}✓ Docker and Docker Compose are installed${NC}\n"

# Parse command line arguments
COMMAND=${1:-help}

case $COMMAND in
    start)
        echo -e "${YELLOW}Building and starting services...${NC}"
        docker-compose build
        echo ""
        docker-compose up -d
        echo ""
        echo -e "${GREEN}✓ Services started!${NC}"
        echo ""
        echo -e "${YELLOW}Service Status:${NC}"
        docker-compose ps
        echo ""
        echo -e "${GREEN}Access Dashboard:${NC} http://localhost:5000"
        echo ""
        ;;
    
    stop)
        echo -e "${YELLOW}Stopping services...${NC}"
        docker-compose stop
        echo -e "${GREEN}✓ Services stopped${NC}"
        ;;
    
    restart)
        echo -e "${YELLOW}Restarting services...${NC}"
        docker-compose restart
        echo -e "${GREEN}✓ Services restarted${NC}"
        ;;
    
    download)
        echo -e "${YELLOW}Running flyer downloader...${NC}"
        docker-compose exec -T flyer-downloader python src/download_flyers.py
        ;;
    
    ocr)
        echo -e "${YELLOW}Running OCR service...${NC}"
        docker-compose exec -T ocr-service python src/document_ai_service.py
        ;;
    
    logs)
        SERVICE=${2:-all}
        if [ "$SERVICE" = "all" ]; then
            docker-compose logs -f
        else
            docker-compose logs -f "$SERVICE"
        fi
        ;;
    
    ps)
        echo -e "${YELLOW}Service Status:${NC}"
        docker-compose ps
        ;;
    
    clean)
        echo -e "${RED}WARNING: This will delete all volumes and data!${NC}"
        read -p "Are you sure? (yes/no): " -r
        echo
        if [[ $REPLY =~ ^[Yy][Ee][Ss]$ ]]; then
            echo -e "${YELLOW}Cleaning up...${NC}"
            docker-compose down -v
            echo -e "${GREEN}✓ Cleanup complete${NC}"
        else
            echo "Cancelled"
        fi
        ;;
    
    mongodb)
        echo -e "${YELLOW}Connecting to MongoDB...${NC}"
        docker-compose exec mongodb mongosh --username root --password rootpassword admin
        ;;
    
    stats)
        echo -e "${YELLOW}Database Statistics:${NC}"
        docker-compose exec -T mongodb mongosh --username root --password rootpassword flyers_db --quiet --eval "
            db.products.aggregate([
              { \$group: { _id: '\$retailer', count: { \$sum: 1 }, avg_price: { \$avg: { \$arrayElemAt: ['\$prices', 0] } } } }
            ]).forEach(x => print(x._id + ': ' + x.count + ' products, avg price: \$' + x.avg_price.toFixed(2)))
        "
        ;;
    
    help)
        echo -e "${YELLOW}Usage: ./docker_quickstart.sh [COMMAND]${NC}\n"
        echo "Commands:"
        echo "  start          - Build and start all services"
        echo "  stop           - Stop all services (keep data)"
        echo "  restart        - Restart all services"
        echo "  download       - Run the flyer downloader script"
        echo "  ocr            - Run the OCR extraction service"
        echo "  logs [service] - View logs (service optional: mongodb, ocr-service, viz-service, flyer-downloader)"
        echo "  ps             - Show service status"
        echo "  mongodb        - Connect to MongoDB shell"
        echo "  stats          - Show database statistics"
        echo "  clean          - Delete all volumes and data (WARNING)"
        echo "  help           - Show this help message"
        echo ""
        echo -e "${YELLOW}Examples:${NC}"
        echo "  ./docker_quickstart.sh start           # Start all services"
        echo "  ./docker_quickstart.sh logs viz-service # View Flask logs"
        echo "  ./docker_quickstart.sh download        # Download flyers"
        echo "  ./docker_quickstart.sh ocr             # Extract OCR data"
        echo ""
        ;;
    
    *)
        echo -e "${RED}Unknown command: $COMMAND${NC}"
        echo "Use './docker_quickstart.sh help' for usage information"
        exit 1
        ;;
esac
