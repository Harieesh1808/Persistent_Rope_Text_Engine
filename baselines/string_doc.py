"""Baseline implementation: Full-string snapshots.

Every edit creates a new Python str by full copy O(n).
History is maintained as a list of str snapshots. For documents up to 10M,
history is capped to prevent Out-Of-Memory exhaustion.
"""

from typing import List


class StringDoc:
    """Document managed via full immutable Python string copies.
    
    Exposes the same interface as VersionedDocument.
    """

    def __init__(self, initial_text: str = "", max_history: int = 50) -> None:
        self.max_history: int = max_history
        self.versions: List[str] = [initial_text]
        self.cur: int = 0

    def insert(self, i: int, text: str) -> None:
        """Insert text at index i by full string reallocation O(n)."""
        if not text:
            return
        cur_text = self.versions[self.cur]
        if i < 0 or i > len(cur_text):
            raise IndexError(f"Insert index {i} out of bounds")

        # Truncate redo tail
        if self.cur < len(self.versions) - 1:
            self.versions = self.versions[:self.cur + 1]

        new_text = cur_text[:i] + text + cur_text[i:]
        self.versions.append(new_text)

        # Enforce history cap for large doc safety
        if len(self.versions) > self.max_history:
            self.versions.pop(0)
            self.cur = len(self.versions) - 1
        else:
            self.cur += 1

    def delete(self, i: int, j: int) -> None:
        """Delete range [i, j) by full string reallocation O(n)."""
        cur_text = self.versions[self.cur]
        if i < 0 or j > len(cur_text) or i > j:
            raise IndexError(f"Delete range [{i}, {j}) invalid")
        if i == j:
            return

        if self.cur < len(self.versions) - 1:
            self.versions = self.versions[:self.cur + 1]

        new_text = cur_text[:i] + cur_text[j:]
        self.versions.append(new_text)

        if len(self.versions) > self.max_history:
            self.versions.pop(0)
            self.cur = len(self.versions) - 1
        else:
            self.cur += 1

    def undo(self) -> bool:
        """Revert to previous snapshot in O(1)."""
        if self.cur > 0:
            self.cur -= 1
            return True
        return False

    def redo(self) -> bool:
        """Advance to next snapshot in O(1)."""
        if self.cur < len(self.versions) - 1:
            self.cur += 1
            return True
        return False

    def checkout(self, k: int) -> bool:
        """Jump to snapshot k in O(1)."""
        if 0 <= k < len(self.versions):
            self.cur = k
            return True
        return False

    def to_string(self) -> str:
        """Return the current snapshot string in O(1)."""
        return self.versions[self.cur]

    def substring(self, i: int, j: int) -> str:
        """Extract slice [i, j) from current snapshot in O(m)."""
        return self.versions[self.cur][i:j]

    def length(self) -> int:
        """Return length of current snapshot."""
        return len(self.versions[self.cur])
