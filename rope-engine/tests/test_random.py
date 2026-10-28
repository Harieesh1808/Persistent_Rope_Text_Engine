"""Extended randomized correctness tests.

For many seeds and tiny chunk sizes B, run random sequences of
insert / delete / undo / redo / checkout on a VersionedDocument and compare
against a plain-string oracle that keeps its own list of version strings.

After EVERY operation we check:
  1. the current text equals the oracle,
  2. AVL / weight / length / height invariants hold for EVERY retained version,
  3. EVERY retained version still equals its oracle string (nothing mutated).
"""

import random
import pytest

from rope.versioning import VersionedDocument
from rope.core import to_string, length, stats
from rope.diff import diff
from tests.test_rope import check_invariants

ALPHABET = "abcdefghijklmnopqrstuvwxyz0123456789 "


def rand_text(rng, max_len):
    return "".join(rng.choices(ALPHABET, k=rng.randint(1, max_len)))


def verify_all(doc, o_versions, o_cur):
    """Check invariants and content of every retained version."""
    assert len(doc.versions) == len(o_versions)
    assert doc.cur == o_cur
    for k, expected in enumerate(o_versions):
        root = doc.versions[k]
        check_invariants(root, doc.B)
        assert to_string(root) == expected, f"version {k} changed"
        assert length(root) == len(expected)


@pytest.mark.parametrize("B", [2, 3, 4, 5])
@pytest.mark.parametrize("seed", range(8))
def test_random_versioned_ops(B, seed):
    rng = random.Random(seed * 1000 + B)
    start = rand_text(rng, 30)
    doc = VersionedDocument(start, B=B)
    o_versions = [start]
    o_cur = 0

    for step in range(150):
        op = rng.choice(["insert", "insert_big", "delete", "delete_big",
                         "undo", "redo", "checkout"])
        cur_text = o_versions[o_cur]
        n = len(cur_text)

        if op in ("insert", "insert_big"):
            pos = rng.randint(0, n)
            s = rand_text(rng, 4 if op == "insert" else 6 * B + 5)
            doc.insert(pos, s)
            o_versions = o_versions[:o_cur + 1] + [cur_text[:pos] + s + cur_text[pos:]]
            o_cur += 1

        elif op in ("delete", "delete_big") and n > 0:
            i = rng.randint(0, n - 1)
            width = rng.randint(1, 3) if op == "delete" else rng.randint(1, max(1, n))
            j = min(n, i + width)
            doc.delete(i, j)
            o_versions = o_versions[:o_cur + 1] + [cur_text[:i] + cur_text[j:]]
            o_cur += 1

        elif op == "undo":
            ok = doc.undo()
            assert ok == (o_cur > 0)
            if ok:
                o_cur -= 1

        elif op == "redo":
            ok = doc.redo()
            assert ok == (o_cur < len(o_versions) - 1)
            if ok:
                o_cur += 1

        elif op == "checkout":
            k = rng.randint(-1, len(o_versions))
            ok = doc.checkout(k)
            assert ok == (0 <= k < len(o_versions))
            if ok:
                o_cur = k

        verify_all(doc, o_versions, o_cur)
        assert doc.to_string() == o_versions[o_cur]


@pytest.mark.parametrize("B", [2, 4])
def test_height_stays_logarithmic_on_worst_case_inserts(B):
    """Prepending and appending repeatedly must not degrade the tree."""
    doc = VersionedDocument("x", B=B)
    for k in range(400):
        doc.insert(0 if k % 2 == 0 else doc.length(), "ab")
        _, h, n = doc.stats()
        leaves = max(2, -(-n // B))
        # AVL bound: h <= 1.44*log2(leaves) + 2; leaves may be up to 2x
        # more fragmented than n/B, so allow a small slack on the leaf count.
        import math
        assert h <= 1.44 * math.log2(leaves * 2) + 2
    check_invariants(doc.root, B)


@pytest.mark.parametrize("seed", range(10))
def test_diff_matches_oracle_across_versions(seed):
    """diff(a, b) applied to version a must always reproduce version b."""
    rng = random.Random(seed)
    B = rng.choice([2, 3, 4, 8])
    doc = VersionedDocument(rand_text(rng, 60), B=B)
    for _ in range(40):
        if rng.random() < 0.5 or doc.length() == 0:
            doc.insert(rng.randint(0, doc.length()), rand_text(rng, 12))
        else:
            i = rng.randint(0, doc.length() - 1)
            doc.delete(i, min(doc.length(), i + rng.randint(1, 15)))
    texts = [to_string(r) for r in doc.versions]
    for _ in range(60):
        a = rng.randrange(len(texts))
        b = rng.randrange(len(texts))
        start, removed, inserted = doc.diff(a, b)
        rebuilt = texts[a][:start] + inserted + texts[a][start + removed:]
        assert rebuilt == texts[b], f"diff({a},{b}) wrong"
