"""Tests for VersionedDocument: persistence, undo/redo, and history truncation."""

import pytest
from rope.versioning import VersionedDocument
from tests.test_rope import check_invariants


def test_linear_undo_redo():
    doc = VersionedDocument("Hello", B=8)
    assert doc.to_string() == "Hello"
    assert doc.cur == 0
    assert len(doc.versions) == 1

    # v1
    doc.insert(5, " World")
    assert doc.to_string() == "Hello World"
    assert doc.cur == 1

    # v2
    doc.insert(11, "!")
    assert doc.to_string() == "Hello World!"
    assert doc.cur == 2

    # Undo to v1
    assert doc.undo() is True
    assert doc.cur == 1
    assert doc.to_string() == "Hello World"

    # Undo to v0
    assert doc.undo() is True
    assert doc.cur == 0
    assert doc.to_string() == "Hello"

    # Undo at v0 fails cleanly
    assert doc.undo() is False
    assert doc.cur == 0

    # Redo back to v1
    assert doc.redo() is True
    assert doc.cur == 1
    assert doc.to_string() == "Hello World"

    # Redo back to v2
    assert doc.redo() is True
    assert doc.cur == 2
    assert doc.to_string() == "Hello World!"

    # Redo at latest fails cleanly
    assert doc.redo() is False


def test_redo_branch_truncation():
    """Verify that editing after an undo truncates the future redo timeline."""
    doc = VersionedDocument("A", B=4)
    doc.insert(1, "B")  # v1: AB
    doc.insert(2, "C")  # v2: ABC
    doc.insert(3, "D")  # v3: ABCD
    assert doc.to_string() == "ABCD"
    assert doc.cur == 3

    # Undo twice back to v1 ("AB")
    assert doc.undo() is True
    assert doc.undo() is True
    assert doc.cur == 1
    assert doc.to_string() == "AB"

    # Branch off: insert "X" -> new v2 should be "ABX", and previous "ABC", "ABCD" discarded
    doc.insert(2, "X")
    assert doc.cur == 2
    assert len(doc.versions) == 3
    assert doc.to_string() == "ABX"

    # Redo must now fail because future was truncated
    assert doc.redo() is False

    # Check that previous versions in list remain intact
    assert doc.versions[0].text == "A"
    assert doc.substring(0, 3) == "ABX"


def test_checkout_and_stats():
    doc = VersionedDocument("Base", B=4)
    doc.insert(4, " 1")  # v1
    doc.insert(6, " 2")  # v2
    doc.insert(8, " 3")  # v3

    assert doc.checkout(1) is True
    assert doc.to_string() == "Base 1"
    assert doc.cur == 1

    assert doc.checkout(3) is True
    assert doc.to_string() == "Base 1 2 3"

    # Invalid checkouts
    assert doc.checkout(-1) is False
    assert doc.checkout(99) is False

    # Invariants on all versions
    for v in doc.versions:
        check_invariants(v, doc.B)
