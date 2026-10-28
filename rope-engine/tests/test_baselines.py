"""Tests for baseline document models (StringDoc and GapBufferDoc)."""

import pytest
from baselines.string_doc import StringDoc
from baselines.gap_buffer_doc import GapBufferDoc


@pytest.mark.parametrize("DocClass", [StringDoc, GapBufferDoc])
def test_baseline_basic_operations(DocClass):
    doc = DocClass("Hello World")
    assert doc.to_string() == "Hello World"
    assert doc.length() == 11
    assert doc.substring(0, 5) == "Hello"

    # Insert
    doc.insert(5, " Beautiful")
    assert doc.to_string() == "Hello Beautiful World"

    # Delete
    doc.delete(5, 15)
    assert doc.to_string() == "Hello World"

    # Undo
    assert doc.undo() is True
    assert doc.to_string() == "Hello Beautiful World"
    assert doc.undo() is True
    assert doc.to_string() == "Hello World"
    assert doc.undo() is False

    # Redo
    assert doc.redo() is True
    assert doc.to_string() == "Hello Beautiful World"
    assert doc.redo() is True
    assert doc.to_string() == "Hello World"
    assert doc.redo() is False


@pytest.mark.parametrize("DocClass", [StringDoc, GapBufferDoc])
def test_baseline_history_cap(DocClass):
    # Cap at 5 versions
    doc = DocClass("A", max_history=5)
    for i in range(10):
        doc.insert(doc.length(), f"{i}")
    
    assert len(doc.versions) <= 5
    assert doc.cur == len(doc.versions) - 1


def test_gap_buffer_without_history_matches_string():
    import random
    rng = random.Random(3)
    gb = GapBufferDoc('hello world', keep_history=False)
    oracle = 'hello world'
    for _ in range(500):
        n = len(oracle)
        if rng.random() < 0.6 or n == 0:
            p = rng.randint(0, n); s = ''.join(rng.choices('abcxyz', k=rng.randint(1, 80)))
            gb.insert(p, s); oracle = oracle[:p] + s + oracle[p:]
        else:
            i = rng.randint(0, n - 1); j = min(n, i + rng.randint(1, 30))
            gb.delete(i, j); oracle = oracle[:i] + oracle[j:]
        assert gb.to_string() == oracle
    assert len(gb.versions) == 1  # no snapshots were stored
