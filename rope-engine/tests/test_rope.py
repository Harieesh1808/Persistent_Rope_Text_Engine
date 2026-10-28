"""Rigorous unit and randomized stress tests for the persistent Rope core.

Tests verify:
1. Exact functional equivalence against Python's builtin str oracle.
2. check_invariants() after EVERY single operation (weights, lengths, heights, AVL balance).
3. Tiny B (2, 3, 4) stress tests to constantly trigger rotations and splits.
4. Historical immutability (old versions never change).
5. Comprehensive boundary and edge cases (empty doc, index 0, index n, delete all).
"""

import random
import pytest
from rope.node import Leaf, Node, RopeNode
from rope.core import (
    build,
    index,
    concat,
    split,
    insert,
    delete,
    substring,
    to_string,
    stats,
    length,
    height,
)


def check_invariants(n: RopeNode, B: int):
    """Recursively verify structural and AVL invariants on any rope node.
    
    Invariants checked:
    - Leaves: 0 < len(text) <= 2 * B, length == len(text), height == 1
    - Internal nodes:
        weight == left.length
        length == left.length + right.length
        height == 1 + max(left.height, right.height)
        |left.height - right.height| <= 1 (AVL balance)
    """
    if n is None:
        return 0, 0
    if isinstance(n, Leaf):
        assert 0 < len(n.text) <= 2 * B, f"Leaf length {len(n.text)} violated (0, {2*B}]"
        assert n.length == len(n.text), f"Leaf length mismatch: {n.length} vs {len(n.text)}"
        assert n.height == 1, f"Leaf height must be 1, got {n.height}"
        return len(n.text), 1

    assert isinstance(n, Node), f"Unknown node type: {type(n)}"
    ll, lh = check_invariants(n.left, B)
    rl, rh = check_invariants(n.right, B)

    assert n.weight == ll, f"Weight invariant failed: {n.weight} != left length {ll}"
    assert n.length == ll + rl, f"Length invariant failed: {n.length} != {ll + rl}"
    assert n.height == 1 + max(lh, rh), f"Height invariant failed: {n.height} != {1 + max(lh, rh)}"
    assert abs(lh - rh) <= 1, f"AVL balance violated: |{lh} - {rh}| = {abs(lh - rh)} > 1"
    return n.length, n.height


# -----------------------------------------------------------------------------
# Basic & Edge Case Tests
# -----------------------------------------------------------------------------

def test_empty_document():
    B = 512
    r = build("", B=B)
    assert r is None
    check_invariants(r, B)
    assert to_string(r) == ""
    assert substring(r, 0, 5) == ""
    assert stats(r) == (0, 0, 0)
    with pytest.raises(IndexError):
        index(r, 0)


def test_single_leaf_lifecycle():
    B = 8
    text = "Hello"
    r = build(text, B=B)
    assert isinstance(r, Leaf)
    assert r.text == text
    check_invariants(r, B)
    assert to_string(r) == text
    for i, c in enumerate(text):
        assert index(r, i) == c


def test_insert_boundaries():
    B = 4
    r = build("World", B=B)
    check_invariants(r, B)

    # Prepend (index 0)
    r1 = insert(r, 0, "Hello ", B=B)
    check_invariants(r1, B)
    assert to_string(r1) == "Hello World"

    # Append (index n)
    r2 = insert(r1, length(r1), "!", B=B)
    check_invariants(r2, B)
    assert to_string(r2) == "Hello World!"

    # Out of bounds
    with pytest.raises(IndexError):
        insert(r2, -1, "test", B=B)
    with pytest.raises(IndexError):
        insert(r2, length(r2) + 1, "test", B=B)


def test_delete_boundaries():
    B = 4
    r = build("Hello World", B=B)
    check_invariants(r, B)

    # Delete beginning
    r1 = delete(r, 0, 6, B=B)
    check_invariants(r1, B)
    assert to_string(r1) == "World"

    # Delete end
    r2 = delete(r, 5, length(r), B=B)
    check_invariants(r2, B)
    assert to_string(r2) == "Hello"

    # Delete everything
    r3 = delete(r, 0, length(r), B=B)
    assert r3 is None
    check_invariants(r3, B)
    assert to_string(r3) == ""

    # Delete empty range (no-op)
    r4 = delete(r, 3, 3, B=B)
    check_invariants(r4, B)
    assert to_string(r4) == "Hello World"


def test_substring_boundaries():
    B = 4
    text = "The quick brown fox jumps over the lazy dog"
    r = build(text, B=B)
    check_invariants(r, B)

    assert substring(r, 0, len(text)) == text
    assert substring(r, 4, 9) == "quick"
    assert substring(r, 0, 0) == ""
    assert substring(r, 5, 2) == ""
    assert substring(r, -10, 5) == "The q"
    assert substring(r, 40, 100) == "dog"


def test_split_boundaries():
    B = 4
    text = "0123456789"
    r = build(text, B=B)
    check_invariants(r, B)

    # Split at 0
    l0, r0 = split(r, 0, B=B)
    assert l0 is None
    assert to_string(r0) == text
    check_invariants(r0, B)

    # Split at end
    ln, rn = split(r, len(text), B=B)
    assert to_string(ln) == text
    assert rn is None
    check_invariants(ln, B)

    # Split in middle
    for k in range(len(text) + 1):
        left, right = split(r, k, B=B)
        check_invariants(left, B)
        check_invariants(right, B)
        assert to_string(left) == text[:k]
        assert to_string(right) == text[k:]


# -----------------------------------------------------------------------------
# Tiny B Stress Testing with String Oracle
# -----------------------------------------------------------------------------

@pytest.mark.parametrize("B", [2, 3, 4])
def test_random_ops_against_oracle_tiny_B(B):
    """Stress test with tiny B (2-4).
    
    Tiny B ensures almost every insert and delete triggers node splitting,
    rebalancing, and AVL rotations.
    Every operation checks:
    - Text matches the python string oracle exactly.
    - check_invariants() holds true at every step.
    """
    random.seed(42 + B)
    oracle = "The quick brown fox"
    r = build(oracle, B=B)
    check_invariants(r, B)

    letters = "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789 "

    for op_idx in range(600):
        op = random.choice(["insert", "delete", "substr", "index"])
        n = len(oracle)

        if op == "insert" or n == 0:
            pos = random.randint(0, n)
            chunk_len = random.randint(1, 5)
            s = "".join(random.choices(letters, k=chunk_len))
            oracle = oracle[:pos] + s + oracle[pos:]
            r = insert(r, pos, s, B=B)

        elif op == "delete":
            i = random.randint(0, n - 1)
            j = random.randint(i + 1, min(n, i + 6))
            oracle = oracle[:i] + oracle[j:]
            r = delete(r, i, j, B=B)

        elif op == "substr":
            i = random.randint(0, max(0, n - 1))
            j = random.randint(i, min(n, i + 10))
            expected = oracle[i:j]
            got = substring(r, i, j)
            assert got == expected, f"Substring mismatch at [{i}, {j}): got {got!r}, expected {expected!r}"

        elif op == "index":
            idx = random.randint(0, n - 1)
            assert index(r, idx) == oracle[idx]

        # Verify structural invariants and whole text equality after every mutation
        check_invariants(r, B)
        assert to_string(r) == oracle, f"Rope text diverged at step {op_idx}"
        assert length(r) == len(oracle)


def test_historical_immutability():
    """Verify that earlier rope versions remain 100% intact when new versions are created."""
    B = 4
    versions_rope = []
    versions_oracle = []

    cur_str = "Origin"
    cur_rope = build(cur_str, B=B)
    versions_rope.append(cur_rope)
    versions_oracle.append(cur_str)

    random.seed(1337)
    for i in range(50):
        pos = random.randint(0, len(cur_str))
        ch = f"[{i}]"
        cur_str = cur_str[:pos] + ch + cur_str[pos:]
        cur_rope = insert(cur_rope, pos, ch, B=B)
        check_invariants(cur_rope, B)

        versions_rope.append(cur_rope)
        versions_oracle.append(cur_str)

    # Now verify all past versions are STILL identical to their oracle
    for ver_idx, (r, s) in enumerate(zip(versions_rope, versions_oracle)):
        check_invariants(r, B)
        assert to_string(r) == s, f"Version {ver_idx} was mutated!"
        assert length(r) == len(s)


def test_nodes_are_immutable():
    """Assigning to or deleting any node attribute must raise AttributeError."""
    leaf = Leaf('abc')
    node = build('abcdefghij', B=2)
    for obj, attr in [(leaf, 'text'), (leaf, 'length'), (node, 'left'), (node, 'weight'), (node, 'height')]:
        with pytest.raises(AttributeError):
            setattr(obj, attr, None)
    with pytest.raises(AttributeError):
        del node.left


@pytest.mark.parametrize('B', [2, 3, 7, 512])
def test_build_balanced_and_correct(B):
    for n in [1, 2, 3, B - 1, B, B + 1, 5 * B + 3, 100 * B + 1]:
        if n < 1:
            continue
        s = ''.join(chr(97 + i % 26) for i in range(n))
        r = build(s, B=B)
        check_invariants(r, B)
        assert to_string(r) == s
