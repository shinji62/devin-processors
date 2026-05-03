"""Flask application for Devin Auto-Remediation Processor.

This module provides the web interface and webhook endpoints for
GitHub issue remediation using Devin AI.
"""

import threading

from flask import Flask, Response, jsonify, request

from processor import DevinProcessor

# ----------------------------------------
# FLASK APP
# ----------------------------------------

app = Flask(__name__)
processor = DevinProcessor()


@app.route("/webhook", methods=["POST"])
def webhook() -> tuple[str, int]:
    """Handle GitHub webhook events.

    Returns:
        tuple: Empty response with 202 status code.
    """
    processor.metrics["events_received"] += 1

    payload = request.json
    event = request.headers.get("X-GitHub-Event")

    if event == "issues" and payload.get("action") == "opened":
        threading.Thread(target=processor.handle_issue_event, args=(payload,)).start()

    elif event == "pull_request" and payload.get("action") == "opened":
        threading.Thread(target=processor.handle_pr_review_event, args=(payload,)).start()

    return "", 202


@app.route("/metrics")
def metrics() -> Response:
    """Get processing metrics.

    Returns:
        Response: JSON with metrics data.
    """
    return jsonify(processor.metrics)


@app.route("/failures")
def failures() -> Response:
    """Get recent failure details.

    Returns:
        Response: JSON with recent failures.
    """
    return jsonify(processor.recent_failures)


@app.route("/")
def dashboard() -> Response:
    """Display dashboard page.

    Returns:
        Response: HTML dashboard page.
    """
    return Response("<h1>Dashboard running</h1>", mimetype="text/html")


# ----------------------------------------

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=8080)
