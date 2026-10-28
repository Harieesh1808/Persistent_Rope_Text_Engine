"""Baseline implementation: ASCII Gap Buffer with snapshot history.

Backed by a Python bytearray (1 byte per ASCII character).
Optimized for localized sequential edits near the gap O(1) amortized,
but suffers O(n) overhead when moving the gap across large documents.
Snapshots are stored as raw bytes and capped to prevent OOM.
"""

from typing import List


class GapBufferDoc:
    """Gap Buffer text document (ASCII-only).
    
    Exposes the same interface as VersionedDocument.
    """

    def __init__(self, initial_text: str = "", max_history: int = 50, initial_gap: int = 64,
                 keep_history: bool = True) -> None:
        # keep_history=False measures the gap buffer ITSELF (no O(n) snapshot per edit).
        # keep_history=True adds snapshot-based undo/redo, which costs O(n) per edit.
        self.keep_history: bool = keep_history
        self.max_history: int = max_history
        raw_bytes = initial_text.encode('ascii')
        
        # Buffer layout: [text_before_gap] [ ... gap ... ] [text_after_gap]
        self.gap_start: int = len(raw_bytes)
        self.gap_end: int = self.gap_start + initial_gap
        self.buf: bytearray = bytearray(raw_bytes) + bytearray(initial_gap)

        # Snapshot history stored as compact immutable bytes
        self.versions: List[bytes] = [raw_bytes]
        self.cur: int = 0

    def _logical_length(self) -> int:
        return len(self.buf) - (self.gap_end - self.gap_start)

    def _move_gap(self, target: int) -> None:
        """Shift the gap to logical position 'target' in O(|target - gap_start|)."""
        if target < self.gap_start:
            shift = self.gap_start - target
            # Move bytes from [target, gap_start) to right end of gap
            self.buf[self.gap_end - shift:self.gap_end] = self.buf[target:self.gap_start]
            self.gap_start = target
            self.gap_end -= shift
        elif target > self.gap_start:
            shift = target - self.gap_start
            # Move bytes from [gap_end, gap_end + shift) to left end of gap
            self.buf[self.gap_start:self.gap_start + shift] = self.buf[self.gap_end:self.gap_end + shift]
            self.gap_start += shift
            self.gap_end += shift

    def _ensure_gap(self, needed: int) -> None:
        """Expand buffer if current gap size is smaller than needed."""
        cur_gap = self.gap_end - self.gap_start
        if cur_gap >= needed:
            return

        new_gap_size = max(needed * 2, len(self.buf), 64)
        suffix_len = len(self.buf) - self.gap_end
        # New buffer = text before gap + new gap + text after gap (exactly, no spare bytes)
        new_buf = bytearray(self.gap_start + new_gap_size + suffix_len)
        
        # Copy prefix
        new_buf[:self.gap_start] = self.buf[:self.gap_start]
        # Copy suffix after new expanded gap
        new_gap_end = self.gap_start + new_gap_size
        new_buf[new_gap_end:new_gap_end + suffix_len] = self.buf[self.gap_end:]

        self.buf = new_buf
        self.gap_end = new_gap_end

    def _snapshot(self) -> bytes:
        """Serialize current state into compact immutable bytes."""
        return bytes(self.buf[:self.gap_start] + self.buf[self.gap_end:])

    def _restore_snapshot(self, data: bytes) -> None:
        """Reload gap buffer from a snapshot bytes object."""
        gap_size = 64
        self.buf = bytearray(data) + bytearray(gap_size)
        self.gap_start = len(data)
        self.gap_end = len(data) + gap_size

    def insert(self, i: int, text: str) -> None:
        """Insert ASCII text at logical index i."""
        if not text:
            return
        data = text.encode('ascii')
        n = self._logical_length()
        if i < 0 or i > n:
            raise IndexError(f"Insert index {i} out of bounds")

        self._move_gap(i)
        self._ensure_gap(len(data))
        
        # Write into gap
        self.buf[self.gap_start:self.gap_start + len(data)] = data
        self.gap_start += len(data)

        if not self.keep_history:
            return

        # Truncate redo tail
        if self.cur < len(self.versions) - 1:
            self.versions = self.versions[:self.cur + 1]

        self.versions.append(self._snapshot())
        if len(self.versions) > self.max_history:
            self.versions.pop(0)
            self.cur = len(self.versions) - 1
        else:
            self.cur += 1

    def delete(self, i: int, j: int) -> None:
        """Delete logical range [i, j)."""
        n = self._logical_length()
        if i < 0 or j > n or i > j:
            raise IndexError(f"Delete range [{i}, {j}) invalid")
        if i == j:
            return

        self._move_gap(i)
        # Expand gap to engulf deleted region
        self.gap_end += (j - i)

        if not self.keep_history:
            return

        if self.cur < len(self.versions) - 1:
            self.versions = self.versions[:self.cur + 1]

        self.versions.append(self._snapshot())
        if len(self.versions) > self.max_history:
            self.versions.pop(0)
            self.cur = len(self.versions) - 1
        else:
            self.cur += 1

    def undo(self) -> bool:
        """Revert to previous snapshot in O(n)."""
        if self.cur > 0:
            self.cur -= 1
            self._restore_snapshot(self.versions[self.cur])
            return True
        return False

    def redo(self) -> bool:
        """Advance to next snapshot in O(n)."""
        if self.cur < len(self.versions) - 1:
            self.cur += 1
            self._restore_snapshot(self.versions[self.cur])
            return True
        return False

    def checkout(self, k: int) -> bool:
        """Jump to snapshot k in O(n)."""
        if 0 <= k < len(self.versions):
            self.cur = k
            self._restore_snapshot(self.versions[self.cur])
            return True
        return False

    def to_string(self) -> str:
        """Flatten buffer to str in O(n)."""
        return (self.buf[:self.gap_start] + self.buf[self.gap_end:]).decode('ascii')

    def substring(self, i: int, j: int) -> str:
        """Extract slice [i, j) in O(m)."""
        full = self.buf[:self.gap_start] + self.buf[self.gap_end:]
        return full[i:j].decode('ascii')

    def length(self) -> int:
        """Return logical length of the document."""
        return self._logical_length()
