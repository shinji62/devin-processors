"""Tests for DevinProcessor class.

This module contains unit tests for the GitHub issue processing
and Devin AI integration functionality.
"""

import pytest
from unittest.mock import patch, MagicMock
from processor import DevinProcessor


@pytest.fixture
def processor():
    """Create a DevinProcessor instance for testing.

    Returns:
        DevinProcessor: Fresh processor instance.
    """
    return DevinProcessor()


def test_trigger(processor):
    """Test that issues with [auto-fix] trigger processing."""
    issue = {"title": "[auto-fix] bug", "labels": []}
    assert processor._should_trigger(issue, issue["title"])


def test_no_trigger(processor):
    """Test that normal issues don't trigger processing."""
    issue = {"title": "normal", "labels": []}
    assert not processor._should_trigger(issue, issue["title"])


def test_extract_pr(processor):
    """Test PR URL extraction from session data."""
    data = {"output": "PR_URL: https://github.com/x/y/pull/1"}
    assert processor._extract_pr_url(data) == "https://github.com/x/y/pull/1"


@patch.object(DevinProcessor, "_create_devin_session")
@patch.object(DevinProcessor, "_wait_for_devin")
@patch.object(DevinProcessor, "_comment_issue")
def test_happy_path(m_comment, m_wait, m_create, processor):
    """Test successful issue processing - Devin handles the issue."""
    m_create.return_value = "s1"
    m_wait.return_value = {
        "status_enum": "finished",
        "output": "PR_URL: https://github.com/x/y/pull/2"
    }

    payload = {
        "issue": {"title": "[auto-fix] bug", "body": "", "number": 1, "labels": [], "html_url": "https://github.com/x/y/issues/1"},
        "repository": {"full_name": "x/y"}
    }

    processor.handle_issue_event(payload)

    assert processor.metrics["success"] == 1
    # Should comment once when Devin starts handling the issue
    assert m_comment.call_count == 1
    # Verify the comment mentions Devin is handling the issue
    call_args = m_comment.call_args[0]
    assert "Devin is now handling this issue" in call_args[2]
    assert "s1" in call_args[2]  # Session ID should be in the message


@patch.object(DevinProcessor, "_create_devin_session")
@patch.object(DevinProcessor, "_comment_issue")
def test_exception(m_comment, m_create, processor):
    """Test error handling when session creation fails."""
    m_create.side_effect = Exception("fail")

    payload = {
        "issue": {"title": "[auto-fix]", "body": "", "number": 1, "labels": []},
        "repository": {"full_name": "x/y"}
    }

    processor.handle_issue_event(payload)

    assert processor.metrics["failure"] == 1