"""Smoke tests for the v0.1 scaffolding.

These tests verify that the plugin scaffolding loads correctly and the
hookimpl methods can be called without raising. Real verification logic
tests come in P1.
"""
from __future__ import annotations

import pytest


def test_module_imports():
    """The plugin package imports cleanly."""
    import curatorplug.atrium_citation
    assert curatorplug.atrium_citation.__version__ == "0.1.0a0"


def test_plugin_module_imports():
    """The plugin.py module imports and exposes the entry-point instance."""
    from curatorplug.atrium_citation import plugin as plugin_module
    assert hasattr(plugin_module, "plugin")
    assert plugin_module.plugin.__class__.__name__ == "AtriumCitationPlugin"


def test_plugin_instantiation(fresh_plugin):
    """A fresh plugin instance has the expected scaffolded state."""
    assert fresh_plugin.pm is None  # no plugin manager passed yet


def test_curator_plugin_init_stores_pm(fresh_plugin):
    """curator_plugin_init captures the pm reference for later use."""
    sentinel_pm = object()
    fresh_plugin.curator_plugin_init(pm=sentinel_pm)
    assert fresh_plugin.pm is sentinel_pm


def test_curator_source_write_post_does_not_raise(fresh_plugin):
    """Per DM-1 (advisory): the post-write hook MUST NOT raise.

    This is a non-negotiable behavior contract for the v0.1 plugin. Even
    if internal recording fails, the hook returns None silently rather
    than refusing the write.
    """
    # Should not raise even with weird-but-legal arguments.
    result = fresh_plugin.curator_source_write_post(
        source_id="local",
        file_id="C:/some/path/file.txt",
        src_xxhash="abc123",
        written_bytes_len=1024,
    )
    assert result is None

    # Even with None src_xxhash (verify_hash=False case).
    result2 = fresh_plugin.curator_source_write_post(
        source_id="local",
        file_id="C:/some/path/file.txt",
        src_xxhash=None,
        written_bytes_len=0,
    )
    assert result2 is None


def test_exceptions_module_is_empty_in_v01():
    """Per DM-1 (RATIFIED advisory mode), v0.1 exports no exceptions.

    The exceptions module exists as a v0.2+ placeholder if soft-enforcement
    becomes the design. v0.1 must not export anything.
    """
    from curatorplug.atrium_citation import exceptions
    assert exceptions.__all__ == []
