#!/bin/bash
set -e

# Start wormhole in the background
echo "Starting wormhole tunnel..."
wormhole http 8080 --inspect 0.0.0.0:4040 --headless &
WORMHOLE_PID=$!

# Give wormhole a moment to start
sleep 2

# Start the Flask application
echo "Starting Flask application..."
python app.py &
FLASK_PID=$!

# Function to handle shutdown
shutdown() {
    echo "Shutting down services..."
    kill $WORMHOLE_PID 2>/dev/null || true
    kill $FLASK_PID 2>/dev/null || true
    exit 0
}

# Trap signals
trap shutdown SIGTERM SIGINT

# Wait for both processes
wait $FLASK_PID $WORMHOLE_PID
