"""Devin Auto-Remediation Processor.

This module provides the core processing logic for GitHub issue remediation
using Devin AI.
"""

import json
import os
import re
import time
from typing import Any

import requests
from tenacity import (
    retry,
    retry_if_exception_type,
    stop_after_attempt,
    wait_exponential,
)

from logger import logger


class DevinProcessor:
    """Handles GitHub issue processing and Devin AI integration.

    This class manages the workflow of receiving GitHub issue events,
    creating Devin AI sessions, and tracking remediation progress.
    """

    class RetryableError(Exception):
        """Exception raised for retryable API errors."""

    def __init__(self) -> None:
        """Initialize the processor with API credentials and metrics."""
        self.github_token = os.getenv("GITHUB_TOKEN")
        self.devin_api_key = os.getenv("DEVIN_API_KEY")
        self.devin_org_id = os.getenv("DEVIN_ORG_ID")
        self.logger = logger

        # Log environment variable status for debugging
        env_status = {
            "GITHUB_TOKEN": "set" if self.github_token else "MISSING",
            "DEVIN_API_KEY": "set" if self.devin_api_key else "MISSING",
            "DEVIN_ORG_ID": "set" if self.devin_org_id else "MISSING",
            "LOG_LEVEL": os.getenv("LOG_LEVEL", "INFO"),
        }
        self.logger.info("Environment variables status", extra=env_status)

        # Warn about missing required variables
        missing_vars = [k for k, v in env_status.items() if v == "MISSING" and k != "LOG_LEVEL"]
        if missing_vars:
            self.logger.warning(
                "Missing required environment variables",
                extra={"missing": missing_vars}
            )

        self.metrics = {
            "events_received": 0,
            "issues_processed": 0,
            "prs_reviewed": 0,
            "sessions_started": 0,
            "success": 0,
            "failure": 0,
            "total_duration_secs": 0.0,
            "avg_duration_secs": 0.0,
        }

        self.recent_failures = []

        # Devin bot username to avoid reviewing its own PRs
        self.devin_bot_username = "devin-ai-integration[bot]"

    # ----------------------------------------
    # ENTRYPOINT
    # ----------------------------------------

    def handle_issue_event(self, payload: dict[str, Any]) -> None:
        """Process a GitHub issue event.

        Args:
            payload: GitHub webhook payload containing issue details.
        """
        issue = payload.get("issue", {})
        repo = payload.get("repository", {})

        title = issue.get("title", "")
        number = issue.get("number")
        repo_name = repo.get("full_name")
        issue_url = issue.get("html_url", "")

        if not self._should_trigger(issue, title):
            return

        self.metrics["issues_processed"] += 1

        start = time.time()
        session_id = None

        try:
            session_id = self._create_devin_session(issue_url, title)
            self.metrics["sessions_started"] += 1

            # Post message that Devin is now handling this
            msg = (
                f"**Devin is now handling this issue**\n\n"
                f"Session ID: {session_id}\n\n"
                f"Devin will analyze the issue and work on a solution.\n"
                f"You can track progress in the Devin dashboard."
            )
            self._comment_issue(repo_name, number, msg)

            result = self._wait_for_devin(session_id)
            status = result.get("status_enum")

            duration = time.time() - start
            self._update_duration(duration)

            if status == "finished":
                self.metrics["success"] += 1
            else:
                self.metrics["failure"] += 1

        except Exception as e:
            self.metrics["failure"] += 1
            session_info = f"**Session:** {session_id}\n\n" if session_id else ""
            msg = (
                f"**Session Failed**\n\n"
                f"Devin encountered an error while processing this issue.\n\n"
                f"**Error:** {e!s}\n"
                f"{session_info}"
                f"This may be due to API issues, timeouts, or other technical problems.\n"
                f"Please try again or check the logs for more details."
            )
            self._comment_issue(repo_name, number, msg)

    def handle_pr_review_event(self, payload: dict[str, Any]) -> None:
        """Process a GitHub pull request event for review.

        Args:
            payload: GitHub webhook payload containing PR details.
        """
        pr = payload.get("pull_request", {})
        repo = payload.get("repository", {})

        pr_number = pr.get("number")
        pr_title = pr.get("title", "")
        pr_url = pr.get("html_url", "")
        repo_name = repo.get("full_name")
        author = pr.get("user", {}).get("login", "")

        # Skip if PR is from Devin bot itself
        if author == self.devin_bot_username:
            self.logger.info(
                "skipping_devin_pr",
                extra={
                    "pr_number": pr_number,
                    "repo": repo_name,
                    "author": author,
                    "reason": "PR created by Devin bot"
                }
            )
            return

        self.metrics["prs_reviewed"] += 1
        self._comment_pr(repo_name, pr_number, "Devin is reviewing this PR...")

        start = time.time()

        try:
            session_id = self._create_devin_review_session(pr_url, pr_title)
            self.metrics["sessions_started"] += 1

            result = self._wait_for_devin(session_id)
            status = result.get("status_enum")

            duration = time.time() - start
            self._update_duration(duration)

            if status == "finished":
                self.metrics["success"] += 1
            else:
                self.metrics["failure"] += 1

        except Exception as e:
            self.metrics["failure"] += 1
            self._comment_pr(repo_name, pr_number, f"❌ Review error: {e!s}")

    # ----------------------------------------
    # HELPERS
    # ----------------------------------------

    def _should_trigger(self, issue: dict[str, Any], title: str) -> bool:
        """Check if issue should trigger auto-remediation.

        Args:
            issue: GitHub issue object.
            title: Issue title string.

        Returns:
            bool: True if issue should be processed.
        """
        for label in issue.get("labels", []):
            if label.get("name") == "auto-fix":
                return True
        return "[auto-fix]" in title.lower()

    def _update_duration(self, duration: float) -> None:
        """Update duration metrics.

        Args:
            duration: Session duration in seconds.
        """
        self.metrics["total_duration_secs"] += duration
        if self.metrics["sessions_started"] > 0:
            self.metrics["avg_duration_secs"] = self.metrics["total_duration_secs"] / self.metrics["sessions_started"]

    # ----------------------------------------
    # DEVIN
    # ----------------------------------------

    @retry(
        stop=stop_after_attempt(5), wait=wait_exponential(min=1, max=10), retry=retry_if_exception_type(RetryableError)
    )
    def _create_devin_session(self, issue_url: str, title: str) -> str:
        """Create a new Devin AI session.

        Args:
            issue_url: Full GitHub issue URL.
            title: Issue title.
            body: Issue description.

        Returns:
            str: Session ID.

        Raises:
            RetryableError: For retryable API errors (429, 5xx).
            Exception: For non-retryable errors.
        """
        url = "https://api.devin.ai/v1/sessions"

        prompt = f"""
You are an experienced software engineer working on a GitHub repository.

## Objective
Check the issue below and create a pull request to fix it.

## Issue
{issue_url}

Title: {title}

## Instructions
1. Understand the issue and identify the root cause.
2. Modify the minimal amount of code required to fix the issue.
3. Ensure the fix does not introduce regressions.
4. If applicable, add or update tests.
5. Commit your changes with a clear message.
6. Create a Pull Request against the default branch.

## Constraints
- Do NOT make unrelated changes.
- use a fork + branch workflow when possible
- Keep changes minimal and focused
- If the request is unclear or cannot be completed, explain why

## Output (STRICT FORMAT)
At the end of your work, output exactly:

PR_URL: https://github.com/<owner>/<repo>/pull/<number>

If no PR was created, output:

PR_URL: NONE
REASON: <short explanation>
"""

        res = requests.post(
            url,
            headers={"Authorization": f"Bearer {self.devin_api_key}", "Content-Type": "application/json"},
            json={"prompt": prompt},
            timeout=30,
        )

        response_json = res.json() if res.status_code == 200 else None
        self.logger.info("devin_create_session_response", extra={"status_code": res.status_code})
        self.logger.debug(
            "devin_create_session_response_raw",
            extra={
                "status_code": res.status_code,
                "response_body": res.text,
                "response_json": response_json,
            },
        )

        if res.status_code == 429 or res.status_code >= 500:
            raise self.RetryableError(res.text)

        if res.status_code != 200:
            raise Exception(res.text)

        return res.json()["session_id"]
    @retry(
        stop=stop_after_attempt(5), wait=wait_exponential(min=1, max=10), retry=retry_if_exception_type(RetryableError)
    )
    def _create_devin_review_session(self, pr_url: str, title: str) -> str:
        """Create a new Devin AI session for PR review.

        Args:
            pr_url: Full GitHub PR URL.
            title: PR title.

        Returns:
            str: Session ID.

        Raises:
            RetryableError: For retryable API errors (429, 5xx).
            Exception: For non-retryable errors.
        """
        url = "https://api.devin.ai/v1/sessions"

        prompt = f"""
You are an experienced software engineer conducting a code review.

## Objective
Review the pull request below and provide constructive feedback.

## Pull Request
{pr_url}

Title: {title}

## Instructions
1. Review the code changes in the PR
2. Check for:
   - Code quality and best practices
   - Potential bugs or issues
   - Security concerns
   - Performance implications
   - Test coverage
   - Documentation completeness
3. Provide specific, actionable feedback
4. Highlight both strengths and areas for improvement
5. Be constructive and professional
6. If no issues are found, simply post a comment saying "Everything looks good!" and stop here. Your work is done.
7. Do not wait for instruction just post your comment and review and finish the session

## Output Format
Provide your review as comments on the PR. Focus on:
- Specific line-by-line feedback where applicable
- Overall assessment of the changes
- Suggestions for improvement
- Any blocking issues that should be addressed before merging
"""

        res = requests.post(
            url,
            headers={"Authorization": f"Bearer {self.devin_api_key}", "Content-Type": "application/json"},
            json={"prompt": prompt},
            timeout=30,
        )

        response_json = res.json() if res.status_code == 200 else None
        self.logger.info("devin_create_review_session_response", extra={"status_code": res.status_code})
        self.logger.debug(
            "devin_create_review_session_response_raw",
            extra={
                "status_code": res.status_code,
                "response_body": res.text,
                "response_json": response_json,
            },
        )

        if res.status_code == 429 or res.status_code >= 500:
            raise self.RetryableError(res.text)

        if res.status_code != 200:
            raise Exception(res.text)

        return res.json()["session_id"]


    @retry(
        stop=stop_after_attempt(5), wait=wait_exponential(min=1, max=10), retry=retry_if_exception_type(RetryableError)
    )
    def _get_session(self, session_id: str) -> dict[str, Any]:
        """Get Devin session status.

        Args:
            session_id: Devin session ID.

        Returns:
            dict: Session data including status.
        """
        url = f"https://api.devin.ai/v1/sessions/{session_id}"
        res = requests.get(url, headers={"Authorization": f"Bearer {self.devin_api_key}"}, timeout=15)

        # Log the response from Devin API
        response_data = res.json()
        self.logger.info(
            "devin_get_session_response",
            extra={
                "session_id": session_id,
                "status": response_data.get("status"),
            }
        )
        self.logger.debug(
            "devin_get_session_response_raw",
            extra={
                "session_id": session_id,
                "status_code": res.status_code,
                "response_body": response_data,
            },
        )

        return response_data

    def _wait_for_devin(self, session_id: str, timeout: int = 1200) -> dict[str, Any]:
        """Poll Devin session until completion or timeout.

        Args:
            session_id: Devin session ID.
            timeout: Maximum wait time in seconds (default: 1200 = 20 minutes).

        Returns:
            dict: Final session data.

        Raises:
            Exception: On timeout with last known status.
        """
        start = time.time()
        last_known_data = None

        while True:
            data = self._get_session(session_id)
            status = data.get("status")
            last_known_data = data

            # Debug: Log full response from Devin
            self.logger.debug(
                "devin_full_response",
                extra={
                    "session_id": session_id,
                    "status": status,
                    "full_data": data
                }
            )

            self.logger.info("devin_status", extra={"session_id": session_id, "status": status})

            # Continue polling while Devin is actively processing the session
            if status in {"working", "claimed", "new", "resuming", "suspended", "running"}:
                elapsed = time.time() - start
                if elapsed > timeout:
                    # Timeout reached - return last known status
                    self.logger.warning(
                        "devin_session_timeout",
                        extra={
                            "session_id": session_id,
                            "last_status": status,
                            "elapsed_seconds": elapsed,
                            "timeout_seconds": timeout
                        }
                    )
                    self._log_failure_detail(session_id, {
                        **last_known_data,
                        "timeout_info": {
                            "elapsed_seconds": elapsed,
                            "last_status": status
                        }
                    })
                    raise Exception(f"Timeout after {elapsed:.0f}s. Last status: {status}")

                time.sleep(5)
                continue

            # Any other status is terminal - stop polling and return
            self.logger.info(
                "devin_session_final_response",
                extra={
                    "session_id": session_id,
                    "status": status,
                    "full_response": data
                }
            )

            if status != "exit":
                self._log_failure_detail(session_id, data)

            return data

    # ----------------------------------------
    # LOGGING
    # ----------------------------------------

    def _log_failure_detail(self, session_id: str, data: dict[str, Any]) -> None:
        """Log and store failure details.

        Args:
            session_id: Devin session ID.
            data: Session data containing failure information.
        """
        record = {
            "session_id": session_id,
            "status": data.get("status"),
            "raw": data,
            "timestamp": time.strftime("%H:%M:%S"),
        }

        self.recent_failures.append(record)
        self.recent_failures = self.recent_failures[-5:]

        self.logger.error("devin_failure", extra=record)

    # ----------------------------------------
    # UTIL
    # ----------------------------------------

    def _extract_pr_url(self, data: dict[str, Any]) -> str | None:
        """Extract PR URL from Devin session data.

        Args:
            data: Session data dictionary.

        Returns:
            str or None: PR URL if found, None otherwise.
        """
        text = json.dumps(data)

        # Check if Devin explicitly said no PR was created
        if "PR_URL: NONE" in text:
            return None

        # Try to find a GitHub PR URL
        match = re.search(r"https://github\.com/[^\s]+/pull/\d+", text)
        return match.group(0) if match else None

    def _extract_no_pr_reason(self, data: dict[str, Any]) -> str | None:
        """Extract reason why no PR was created from Devin session data.

        Args:
            data: Session data dictionary.

        Returns:
            str or None: Reason if found, None otherwise.
        """
        text = json.dumps(data)

        # Look for REASON: after PR_URL: NONE
        if "PR_URL: NONE" in text:
            reason_match = re.search(r"REASON:\s*(.+?)(?:\n|$|\")", text)
            if reason_match:
                return reason_match.group(1).strip()

        return None

    def _comment_issue(self, repo: str, number: int, message: str) -> None:
        """Post a comment on a GitHub issue.

        Args:
            repo: Repository full name (owner/repo).
            number: Issue number.
            message: Comment message text.
        """
        url = f"https://api.github.com/repos/{repo}/issues/{number}/comments"

        requests.post(
            url,
            headers={"Authorization": f"Bearer {self.github_token}", "Accept": "application/vnd.github+json"},
            json={"body": message},
        )

    def _comment_pr(self, repo: str, number: int, message: str) -> None:
        """Post a comment on a GitHub pull request.

        Args:
            repo: Repository full name (owner/repo).
            number: PR number.
            message: Comment message text.
        """
        url = f"https://api.github.com/repos/{repo}/issues/{number}/comments"

        requests.post(
            url,
            headers={"Authorization": f"Bearer {self.github_token}", "Accept": "application/vnd.github+json"},
            json={"body": message},
        )
