"""Tests for change-proportional diffing across rope versions."""

import random
from rope.core import build, insert, delete, to_string
from rope.diff import diff


def test_diff_identical():
    r = build("The quick brown fox", B=4)
    start, rem_len, ins_text = diff(r, r)
    assert (start, rem_len, ins_text) == (0, 0, "")


def test_diff_single_insert():
    base_text = "The quick brown fox jumps over the lazy dog"
    r0 = build(base_text, B=8)
    
    # Insert "[FAST]" at position 4
    r1 = insert(r0, 4, "[FAST]", B=8)
    
    start, rem_len, ins_text = diff(r0, r1)
    assert start == 4
    assert rem_len == 0
    assert ins_text == "[FAST]"
    reconstructed = base_text[:start] + ins_text + base_text[start + rem_len:]
    assert reconstructed == to_string(r1)


def test_diff_single_delete():
    base_text = "The quick brown fox jumps over the lazy dog"
    r0 = build(base_text, B=8)
    
    # Delete "quick" (indices 4 to 9)
    r1 = delete(r0, 4, 9, B=8)
    
    start, rem_len, ins_text = diff(r0, r1)
    reconstructed = base_text[:start] + ins_text + base_text[start + rem_len:]
    assert reconstructed == to_string(r1)


def test_diff_replacement():
    r0 = build("Hello brave new world", B=8)
    # Replace "brave" with "peaceful"
    r1 = delete(r0, 6, 11, B=8)
    r2 = insert(r1, 6, "peaceful", B=8)

    start, rem_len, ins_text = diff(r0, r2)
    assert start == 6
    assert rem_len == 5
    assert ins_text == "peaceful"


def test_diff_random_edits_oracle():
    """Verify that diff(r0, r1) applied to str(r0) always reconstructs str(r1)."""
    random.seed(999)
    for trial in range(50):
        B = random.choice([2, 4, 8, 16])
        text_a = "abcdefghijklmnopqrstuvwxyz" * random.randint(1, 4)
        r_a = build(text_a, B=B)

        mutation_type = random.choice(["insert", "delete", "replace"])

        if mutation_type == "insert":
            pos = random.randint(0, len(text_a))
            ins = "XYZ"
            r_b = insert(r_a, pos, ins, B=B)
        elif mutation_type == "delete" and len(text_a) > 2:
            pos = random.randint(0, len(text_a) - 2)
            del_len = random.randint(1, min(5, len(text_a) - pos))
            r_b = delete(r_a, pos, pos + del_len, B=B)
        else:
            pos = random.randint(0, len(text_a) - 2)
            ins = "MODIFIED"
            del_len = random.randint(1, min(4, len(text_a) - pos))
            tmp = delete(r_a, pos, pos + del_len, B=B)
            r_b = insert(tmp, pos, ins, B=B)

        start, rem_len, ins_text = diff(r_a, r_b)
        
        # Apply hunk to text_a
        reconstructed = text_a[:start] + ins_text + text_a[start + rem_len:]
        assert reconstructed == to_string(r_b), (
            f"Diff failed for trial {trial}:\n"
            f"Original: {text_a}\nTarget: {to_string(r_b)}\n"
            f"Hunk: start={start}, rem={rem_len}, ins={ins_text!r}"
        )


def test_optimised_and_plain_diff_agree():
    """The right-side subtree skipping must never change the result."""
    import rope.diff as d
    rng = random.Random(7)
    for _ in range(300):
        B = rng.choice([2, 3, 4, 8])
        text = ''.join(rng.choices('abc', k=rng.randint(1, 80)))  # tiny alphabet: many repeats
        r0 = build(text, B=B)
        r1 = r0
        for _ in range(rng.randint(1, 3)):
            n = len(to_string(r1))
            if rng.random() < 0.5 or n == 0:
                r1 = insert(r1, rng.randint(0, n), ''.join(rng.choices('abc', k=rng.randint(1, 20))), B=B)
            else:
                i = rng.randint(0, n - 1)
                r1 = delete(r1, i, min(n, i + rng.randint(1, 20)), B=B)
        d.USE_PARALLEL_SUFFIX = True
        fast = d.diff(r0, r1)
        d.USE_PARALLEL_SUFFIX = False
        plain = d.diff(r0, r1)
        d.USE_PARALLEL_SUFFIX = True
        assert fast == plain, (text, fast, plain)
        s0, s1 = to_string(r0), to_string(r1)
        st, rem, ins = fast
        assert s0[:st] + ins + s0[st + rem:] == s1
