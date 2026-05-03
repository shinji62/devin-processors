# Devin Auto-Remediation Processor

Automated GitHub issue remediation and PR review using Devin AI.
This appllication is a simple web server that listens for GitHub webhooks and triggers Devin AI to process issues and pull requests.

Currently supports two types of GitHub webhooks:

1. Issues labeled `auto-fix` or containing `[auto-fix]` in the title
2. Pull Requests opened (except those created by Devin itself)

The web application different endpoint with different functionaitty

- `POST /webhook` - GitHub webhook handler
- `GET /metrics` - View processing metrics
- `GET /failures` - View recent failures
- `GET /` - Dashboard

## Metrics

The application provides detailed observability through:
- Metrics endpoint at `/metrics`, including:

  - `events_received`: total webhook events received
  - `issues_processed`: issues that matched the auto-fix trigger and were processed
  - `prs_reviewed`: pull requests sent to Devin for review
  - `sessions_started`: Devin sessions successfully started
  - `success`: sessions that finished successfully
  - `failure`: sessions that failed, timed out, or ended with a non-finished status
  - `total_duration_secs`: total processing time across completed sessions
  - `avg_duration_secs`: average processing time per started session

## Loggings

### Logging and Debugging

The application uses structured logging with configurable log levels. Set `LOG_LEVEL=DEBUG` in your `.env` file to enable detailed debugging output.

**Log Levels:**

- `DEBUG` - Detailed information for diagnosing problems, includes full API responses
- `INFO` - General informational messages (default)

**Viewing Logs:**

Docker Compose:
```bash
# View all logs
docker-compose logs -f

# View specific service logs
docker-compose logs -f devin-processor
docker-compose logs -f wormhole
```

## Webhooks

### 1. Issues Webhook

**Behavior:**
- Devin analyzes the issue and works on a solution
- Posts a comment when Devin starts handling the issue
- Includes session ID for tracking progress
- Only posts additional comments if the session fails

**Example:**
```
Issue title: "[auto-fix] Fix login bug"
or
Issue with label: "auto-fix"
```

### 2. Pull Request Webhook
**Trigger:** New pull requests opened (except those created by Devin itself)

**Behavior:**
- Devin reviews the PR code changes
- Checks for code quality, bugs, security, performance, and test coverage
- Provides constructive feedback as PR comments
- Skips PRs created by `devin-ai-integration[bot]` to avoid self-review

**Example:**
```
Any new PR opened in the repository will trigger an automated review
```

## Requirements

### For Docker (Recommended)

- **Docker**: [Docker Engine 20.10+](https://docs.docker.com/engine/install/) or [Docker Desktop](https://www.docker.com/products/docker-desktop/)
- **Docker Compose**: [v2.0+](https://docs.docker.com/compose/install/) (included with Docker Desktop)

### For Local Development

- Python 3.11 or higher
- pip (Python package manager)
- Virtual environment support

### API Credentials

- **GitHub Personal Access Token**: [Create a token](https://github.com/settings/tokens/new) with the following permissions:
  - Read access to metadata
  - Read and Write access to issues
  - [GitHub PAT Documentation](https://docs.github.com/en/authentication/keeping-your-account-and-data-secure/managing-your-personal-access-tokens)
- **Devin AI API Key**: [Get your API key](https://devin.ai/) from your Devin account settings
  - Sign up at [devin.ai](https://devin.ai/) if you don't have an account
  - Navigate to Settings → API Keys to generate a new key

## Quick Start

### Using Docker Compose

```bash
# Copy environment template
cp .env.example .env

# Edit .env with your credentials
vi .env

# Start the service (includes Wormhole tunnel)
docker-compose up -d

# View logs
docker-compose logs -f

# Get your public webhook URL from Wormhole logs
docker-compose logs wormhole

```bash
docker-compose logs -f wormhole
wormhole  | Inspector: http://[::]:4040
wormhole  | 9:13AM INF inspector started addr=[::]:4040
wormhole  | 9:13AM INF status changed status=connecting
wormhole  | 9:13AM INF status changed status=online
wormhole  | 9:13AM INF tunnel established url=https://hw0egm.wormhole.bar
wormhole  |
wormhole  | Forwarding: https://hw0egm.wormhole.bar -> http://localhost:8080
wormhole  |
```

In this case the url is `https://hw0egm.wormhole.bar/webhook` and you can use this in your GitHub webhook settings.

The docker-compose setup includes **Wormhole**, a tunneling software that automatically provides a public URL for GitHub webhooks. Look for the public URL in the Wormhole logs, or visit `http://localhost:4040` for the inspection interface.

### Local Development

```bash
# Create virtual environment
python3 -m venv venv
source venv/bin/activate

# Install dependencies
pip install -r requirements.txt

# Set environment variables
export GITHUB_TOKEN="your_github_token"
export DEVIN_API_KEY="your_devin_api_key"

# Run application
python app.py
```

Server runs on `http://localhost:8080`

## Testing

```bash
source venv/bin/activate
pytest test_processor.py -v
```

## GitHub Webhook Setup

1. Go to your repository settings → Webhooks → Add webhook
2. **Payload URL**: Get your public URL from Wormhole
   - Run `docker-compose logs wormhole` to find your public URL
   - Or visit `http://localhost:4040` for the inspection interface
   - The URL will look like: `https://xxxxx.wormhole.bar/webhook`
   - **Important:** Ensure `/webhook` is at the end of the URL
3. **Content type**: `application/json`
4. **Events**: Select "Issues" and "Pull requests"
5. **Active**: ✓ Checked

## Environment Variables

Required in `.env` file:

- `GITHUB_TOKEN` - GitHub Personal Access Token with repo access
- `DEVIN_API_KEY` - Devin AI API key
- `DEVIN_ORG_ID` - Devin Organization ID
- `LOG_LEVEL` - (Optional) Logging level: `DEBUG`, `INFO`, `WARNING`, `ERROR`, `CRITICAL` (default: `INFO`)


## Troubleshooting

**Webhook not triggering:**
- Check GitHub webhook delivery status in repository settings
- Verify URL includes `/webhook` path
- Get Wormhole URL: `docker-compose logs wormhole` or visit `http://localhost:4040`
- Check app logs: `docker-compose logs -f devin-processor`

**Port conflicts:**
- Flask app uses port 8080
- Wormhole inspection interface uses port 4040
- If ports are in use, modify docker-compose.yml or stop conflicting services

**Devin session failures:**
- Check `/failures` endpoint for recent error details
- Verify DEVIN_API_KEY is valid
- Check Devin API status and rate limits
- Review session logs in Devin dashboard

**Wormhole tunnel issues:**
- Check Wormhole logs: `docker-compose logs wormhole`
- Verify Wormhole container is running: `docker-compose ps`
- Restart if needed: `docker-compose restart wormhole`

## Future Feature Ideas

Additional webhook integrations that could be implemented:

- [ ] **Issue Comments** - Respond to commands
- [ ] **PR Review Comments** - Answer questions about code changes
- [ ] **Push** - Automated code quality checks on commits
- [ ] **Deployment Status** - Post-deployment monitoring and rollback assistance
- [ ] **Check Run/Check Suite** - CI/CD failure analysis
- [ ] **Release** - Automated release notes and documentation
- [ ] **Repository Dispatch** - Custom workflow triggers
- [ ] **Discussion** - Community support and Q&A
- [ ] **Security Advisory** - Automated security patching
- [ ] **Workflow Run** - GitHub Actions integration

**Contributing:** If you'd like to implement any of these features, please open an issue or submit a PR!
