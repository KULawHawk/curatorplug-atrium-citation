"""Pytest configuration for curatorplug-atrium-citation tests."""
from __future__ import annotations

import pytest


@pytest.fixture
def fresh_plugin():
    """Return a fresh AtriumCitationPlugin instance for each test.

    The module-level ``plugin = AtriumCitationPlugin()`` instance is the one
    the entry point binds to in production; tests that need clean state
    instantiate their own.
    """
    from curatorplug.atrium_citation.plugin import AtriumCitationPlugin
    return AtriumCitationPlugin()
