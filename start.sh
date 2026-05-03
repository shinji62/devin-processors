#!/bin/bash

# Start Flask app locally with environment variables from .env file

# Check if .env file exists
if [ ! -f .env ]; then
    echo "Error: .env file not found!"
    echo "Please create a .env file based on .env.example"
    echo ""
    echo "Example:"
    echo "  cp .env.example .env"
    echo "  # Then edit .env with your actual values"
    exit 1
fi

# Load environment variables from .env file
echo "Loading environment variables from .env..."
export $(grep -v '^#' .env | xargs)

# Check if required variables are set
if [ -z "$GITHUB_TOKEN" ]; then
    echo "Warning: GITHUB_TOKEN is not set in .env"
fi

if [ -z "$DEVIN_API_KEY" ]; then
    echo "Warning: DEVIN_API_KEY is not set in .env"
fi

if [ -z "$DEVIN_ORG_ID" ]; then
    echo "Warning: DEVIN_ORG_ID is not set in .env"
fi

echo ""
echo "Starting Flask application..."
echo "Server will be available at: http://localhost:8080"
echo ""
echo "Endpoints:"
echo "  - http://localhost:8080/          (Dashboard)"
echo "  - http://localhost:8080/webhook   (GitHub webhook)"
echo "  - http://localhost:8080/metrics   (Metrics)"
echo "  - http://localhost:8080/failures  (Recent failures)"
echo ""
echo "Press Ctrl+C to stop the server"
echo ""

# Start the Flask app
python app.py
