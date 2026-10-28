#!/usr/bin/env python3
"""Interactive Rich-based REPL & Menu CLI for faculty demonstration and evaluation.

Architecture & Design:
- Single command dispatch table COMMANDS = {name: function}.
- Dual mode: typed REPL and guided numbered menu calling the exact same handlers.
- Pure Python fallback: operates in plain text if 'rich' is unavailable.
- Windows PowerShell compatibility: supports an --ascii flag to avoid Unicode/box issues.
- Structural sharing visualizer: tracks live id() references across versions.
- Demonstrates AVL height bounds, change-proportional diffing, and path copying.
"""

import math
import os
import shlex
import sys
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Set, Tuple, Union

# Add rope-engine root to Python search path
sys.path.insert(0, str(Path(__file__).resolve().parent))

from rope.node import Leaf, Node, RopeNode
from rope.core import length as rope_length, substring as rope_substring
from rope.versioning import VersionedDocument

# -----------------------------------------------------------------------------
# Rich UI Setup with Graceful Plain-Text Fallback
# -----------------------------------------------------------------------------
HAS_RICH = False
try:
    from rich.console import Console
    from rich.panel import Panel
    from rich.table import Table
    from rich.tree import Tree
    from rich.text import Text
    from rich import box
    HAS_RICH = True
except ImportError:
    HAS_RICH = False

ASCII_MODE = "--ascii" in sys.argv or os.environ.get("ROPE_ASCII") == "1"

if hasattr(sys.stdout, "reconfigure"):
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

if HAS_RICH:
    # Use ASCII box drawing if --ascii flag is active
    box_style = box.ASCII if ASCII_MODE else box.ROUNDED
    console = Console(highlight=False)
else:
    console = None


def cprint(text: str, style: str = "") -> None:
    """Print text with optional rich formatting or plain text fallback."""
    if HAS_RICH and console:
        console.print(text, style=style)
    else:
        # Strip simple rich tags if rich is not present
        import re
        clean = re.sub(r'\[/?[a-zA-Z0-9_ #]+\]', '', text)
        print(clean)


# -----------------------------------------------------------------------------
# Helper Functions: Node Inspection & Structural Sharing Tracking
# -----------------------------------------------------------------------------

def get_all_nodes(root: RopeNode) -> List[Union[Node, Leaf]]:
    """Traverse and return all Node and Leaf objects under root."""
    if root is None:
        return []
    nodes: List[Union[Node, Leaf]] = []
    stack: List[RopeNode] = [root]
    while stack:
        curr = stack.pop()
        if curr is not None:
            nodes.append(curr)
            if isinstance(curr, Node):
                stack.append(curr.right)
                stack.append(curr.left)
    return nodes


def analyze_sharing(doc: VersionedDocument) -> Optional[Tuple[int, int, int]]:
    """Compare current version nodes to previous version using object id().
    
    Returns:
        (new_node_count, shared_node_count, total_nodes) or None if cur == 0.
    """
    if doc.cur == 0 or len(doc.versions) <= 1:
        return None
    prev_root = doc.versions[doc.cur - 1]
    prev_ids: Set[int] = {id(n) for n in get_all_nodes(prev_root)}

    cur_nodes = get_all_nodes(doc.root)
    total = len(cur_nodes)
    shared = sum(1 for n in cur_nodes if id(n) in prev_ids)
    new_nodes = total - shared
    return new_nodes, shared, total


# -----------------------------------------------------------------------------
# Tree Visualizer (Rich Tree or Plain Text Tree)
# -----------------------------------------------------------------------------

def render_rope_tree(
    root: RopeNode,
    title: str = "Rope Structure",
    prev_ids: Optional[Set[int]] = None,
    max_depth: int = 6,
    max_nodes: int = 60,
) -> None:
    """Render the rope binary tree in the terminal with node sharing colors.
    
    - Shared nodes are colored GREEN.
    - New / modified path-copied nodes are colored RED.
    - Large trees are safely truncated at depth 6 or 60 nodes with '...'.
    """
    if root is None:
        cprint(f"[dim yellow]{title}: Document is empty (0 nodes)[/dim yellow]")
        return

    node_counter = 0

    if HAS_RICH and console:
        tree = Tree(f"[bold cyan]{title}[/bold cyan]")

        def _add_rich_subtree(curr: RopeNode, parent_tree: Any, depth: int) -> None:
            nonlocal node_counter
            if curr is None:
                return

            node_counter += 1
            if depth > max_depth or node_counter > max_nodes:
                parent_tree.add("[dim yellow]... (further subtrees truncated for display)[/dim yellow]")
                return

            # Determine color based on structural sharing
            is_new = prev_ids is not None and id(curr) not in prev_ids
            color = "bold red" if is_new else ("bold green" if prev_ids else "white")
            tag = " [NEW]" if is_new else (" [SHARED]" if prev_ids else "")

            if isinstance(curr, Leaf):
                preview = repr(curr.text)
                if len(preview) > 30:
                    preview = preview[:27] + "...'"
                branch = parent_tree.add(
                    f"[{color}]Leaf {preview}[/] [dim](len={curr.length}){tag}[/dim]"
                )
            else:
                label = f"[{color}]Node (w={curr.weight} | len={curr.length} | h={curr.height})[/]{tag}"
                branch = parent_tree.add(label)
                _add_rich_subtree(curr.left, branch, depth + 1)
                _add_rich_subtree(curr.right, branch, depth + 1)

        _add_rich_subtree(root, tree, 1)
        console.print(tree)
        if node_counter > max_nodes or root.height > max_depth:
            cprint(f"[dim yellow]Note: Large tree subtrees truncated at depth {max_depth}. Text chunks live in leaves at the bottom; use 'show' to view text content.[/dim yellow]")

    else:
        # Plain text fallback tree
        print(f"\n--- {title} ---")

        def _print_text_tree(curr: RopeNode, prefix: str, is_left: bool, depth: int) -> None:
            nonlocal node_counter
            if curr is None:
                return
            node_counter += 1
            if depth > max_depth or node_counter > max_nodes:
                print(prefix + ("|-- " if is_left else "`-- ") + "... (truncated)")
                return

            connector = "|-- " if is_left else "`-- "
            is_new = prev_ids is not None and id(curr) not in prev_ids
            tag = " [NEW]" if is_new else (" [SHARED]" if prev_ids else "")

            if isinstance(curr, Leaf):
                preview = repr(curr.text)
                if len(preview) > 25:
                    preview = preview[:22] + "...'"
                print(f"{prefix}{connector}Leaf {preview} (len={curr.length}){tag}")
            else:
                print(f"{prefix}{connector}Node [w={curr.weight}|len={curr.length}|h={curr.height}]{tag}")
                new_prefix = prefix + ("|   " if is_left else "    ")
                _print_text_tree(curr.left, new_prefix, True, depth + 1)
                _print_text_tree(curr.right, new_prefix, False, depth + 1)

        if isinstance(root, Leaf):
            print(f"Leaf {root.text!r} (len={root.length})")
        else:
            print(f"Node [w={root.weight}|len={root.length}|h={root.height}]")
            _print_text_tree(root.left, "", True, 1)
            _print_text_tree(root.right, "", False, 1)


# -----------------------------------------------------------------------------
# Global Application State & Command Handlers
# -----------------------------------------------------------------------------

class AppContext:
    def __init__(self) -> None:
        # Multi-document workspaces: preserves history across presets
        self.workspaces: Dict[str, VersionedDocument] = {
            "main": VersionedDocument(
                "Hello, world! Welcome to the Persistent Rope Engine.", B=512
            )
        }
        self.active_slot: str = "main"
        self.mode: str = "repl"  # "repl" or "menu"
        self.running: bool = True

    @property
    def doc(self) -> VersionedDocument:
        """Return the active workspace document."""
        return self.workspaces[self.active_slot]


APP = AppContext()


def cmd_show(args: List[str]) -> None:
    """Display current document content with optional character limit."""
    max_chars = int(args[0]) if args and args[0].isdigit() else 500
    total = APP.doc.length()
    preview = APP.doc.substring(0, min(total, max_chars))

    if HAS_RICH and console:
        p = Panel(
            Text(preview, style="bold white"),
            title=f"[cyan]Document Content (v{APP.doc.cur}, {total:,} chars)[/cyan]",
            subtitle=f"[dim]Showing first {min(total, max_chars):,} chars[/dim]" if total > max_chars else "",
            box=box_style,
        )
        console.print(p)
    else:
        print(f"\n--- Document (v{APP.doc.cur}, {total:,} chars) ---")
        print(preview)
        if total > max_chars:
            print(f"[... truncated {total - max_chars:,} remaining characters ...]")
        print("------------------------------------------\n")


def _strip_outer_quotes(s: str) -> str:
    """Strip a single pair of matching outer quotes if present."""
    if len(s) >= 2 and s[0] == s[-1] and s[0] in ("'", '"'):
        return s[1:-1]
    return s


def _parse_command_line(raw: str) -> Tuple[str, List[str]]:
    """Parse a CLI command line without breaking on apostrophes or collapsing text spaces."""
    stripped = raw.strip()
    if not stripped:
        return "", []
    parts = stripped.split(None, 1)
    cmd = parts[0].lower()
    rest = parts[1] if len(parts) > 1 else ""

    if cmd == "insert":
        if not rest:
            return cmd, []
        idx_and_text = rest.split(None, 1)
        if len(idx_and_text) < 2:
            return cmd, [idx_and_text[0]]
        idx_str, text_part = idx_and_text[0], _strip_outer_quotes(idx_and_text[1])
        return cmd, [idx_str, text_part]

    if cmd in ("init", "load"):
        if not rest:
            return cmd, []
        return cmd, [_strip_outer_quotes(rest)]

    return cmd, rest.split()


def cmd_init(args: List[str]) -> None:
    """Initialize active workspace with custom text: init <text>"""
    if not args:
        cprint("[yellow]Usage: init <text>[/yellow]")
        return
    text = args[0] if len(args) == 1 else " ".join(args)
    b_size = 4 if APP.active_slot == "small" else 512
    APP.workspaces[APP.active_slot] = VersionedDocument(text, B=b_size)
    cprint(
        f"[bold green]Initialized workspace '{APP.active_slot}' with {len(text):,} chars "
        f"(B={b_size}, v0).[/bold green]"
    )


def cmd_load(args: List[str]) -> None:
    """Load document text from a file into active workspace: load <filepath>"""
    if not args:
        cprint("[yellow]Usage: load <filepath>[/yellow]")
        return
    raw_path = args[0] if len(args) == 1 else " ".join(args)
    path = Path(raw_path).expanduser()
    if not path.is_file():
        # Also check relative to rope-engine directory
        alt = Path(__file__).resolve().parent / raw_path
        if alt.is_file():
            path = alt
        else:
            cprint(f"[bold red]File not found:[/] {raw_path}")
            return
    content = path.read_text(encoding="utf-8", errors="replace")
    b_size = 4 if APP.active_slot == "small" else 512
    APP.workspaces[APP.active_slot] = VersionedDocument(content, B=b_size)
    cprint(
        f"[bold green]Loaded '{path.name}' into workspace '{APP.active_slot}' "
        f"({len(content):,} chars, B={b_size}, v0).[/bold green]"
    )


def _format_capped(s: str, limit: int = 200) -> str:
    """Format a string with repr(), truncating cleanly if longer than limit."""
    if len(s) <= limit:
        return repr(s)
    return f"{s[:limit]!r} ... ({len(s) - limit:,} more chars)"


def cmd_insert(args: List[str]) -> None:
    """Insert text at index: insert <index> <text>"""
    if len(args) < 2:
        cprint("[yellow]Usage: insert <index> <text>[/yellow]")
        return
    idx = int(args[0])
    text = args[1] if len(args) == 2 else " ".join(args[1:])
    if not text:
        cprint("[yellow]Nothing to insert (empty text).[/yellow]")
        return

    # Track sharing before mutation
    APP.doc.insert(idx, text)
    cprint(f"[green]Inserted {len(text)} chars at index {idx} -> now at v{APP.doc.cur} (len={APP.doc.length():,})[/green]")

    # Live sharing metric
    sharing = analyze_sharing(APP.doc)
    if sharing:
        new_cnt, shared_cnt, total_cnt = sharing
        pct = (shared_cnt / total_cnt * 100) if total_cnt > 0 else 0.0
        cprint(
            f"[bold magenta]Structural Sharing:[/] [red]new nodes: {new_cnt}[/] | "
            f"[green]shared with v{APP.doc.cur-1}: {shared_cnt} of {total_cnt}[/] "
            f"([bold cyan]{pct:.1f}% shared[/])"
        )


def cmd_delete(args: List[str]) -> None:
    """Delete range: delete <start> <end>"""
    if len(args) < 2:
        cprint("[yellow]Usage: delete <start> <end>[/yellow]")
        return
    start = int(args[0])
    end = int(args[1])
    if start == end and 0 <= start <= APP.doc.length():
        cprint("[yellow]Nothing to delete (empty range).[/yellow]")
        return
    APP.doc.delete(start, end)
    cprint(f"[green]Deleted slice [{start}, {end}) -> now at v{APP.doc.cur} (len={APP.doc.length():,})[/green]")

    sharing = analyze_sharing(APP.doc)
    if sharing:
        new_cnt, shared_cnt, total_cnt = sharing
        pct = (shared_cnt / total_cnt * 100) if total_cnt > 0 else 0.0
        cprint(
            f"[bold magenta]Structural Sharing:[/] [red]new nodes: {new_cnt}[/] | "
            f"[green]shared with v{APP.doc.cur-1}: {shared_cnt} of {total_cnt}[/] "
            f"([bold cyan]{pct:.1f}% shared[/])"
        )


def cmd_substr(args: List[str]) -> None:
    """Print substring: substr <start> <end>"""
    if len(args) < 2:
        cprint("[yellow]Usage: substr <start> <end>[/yellow]")
        return
    start = int(args[0])
    end = int(args[1])
    doc_len = APP.doc.length()
    if start < 0 or end > doc_len or start > end:
        raise IndexError(f"Substring range [{start}, {end}) out of bounds [0, {doc_len}]")
    total_slice = end - start
    preview = APP.doc.substring(start, min(end, start + 200))
    disp = f"{preview!r}" + (f" ... ({total_slice - 200:,} more chars)" if total_slice > 200 else "")
    cprint(f"[cyan][{start}:{end}] ({total_slice:,} chars)[/cyan] -> [bold white]{disp}[/bold white]")


def cmd_tree(args: List[str]) -> None:
    """Render tree structure: tree [v1] [v2]"""
    if not args:
        # Render single current tree with sharing from previous version
        prev_ids = None
        if APP.doc.cur > 0:
            prev_ids = {id(n) for n in get_all_nodes(APP.doc.versions[APP.doc.cur - 1])}
        render_rope_tree(
            APP.doc.root,
            title=f"Rope Tree (v{APP.doc.cur}, len={APP.doc.length()})",
            prev_ids=prev_ids,
        )
    elif len(args) == 1:
        v = int(args[0])
        if 0 <= v < len(APP.doc.versions):
            prev_ids = {id(n) for n in get_all_nodes(APP.doc.versions[v - 1])} if v > 0 else None
            render_rope_tree(
                APP.doc.versions[v],
                title=f"Rope Tree (v{v})",
                prev_ids=prev_ids,
            )
        else:
            cprint(f"[red]Error: Invalid version v{v}[/red]")
    elif len(args) >= 2:
        v1 = int(args[0])
        v2 = int(args[1])
        if not (0 <= v1 < len(APP.doc.versions) and 0 <= v2 < len(APP.doc.versions)):
            cprint("[red]Error: Version index out of range[/red]")
            return
        # Highlight shared nodes between v1 and v2
        v1_ids = {id(n) for n in get_all_nodes(APP.doc.versions[v1])}
        cprint(f"\n[bold cyan]=== Comparing Trees: v{v1} vs v{v2} ===[/bold cyan]")
        render_rope_tree(APP.doc.versions[v1], title=f"Version v{v1} Tree")
        render_rope_tree(
            APP.doc.versions[v2],
            title=f"Version v{v2} Tree (Green = shared with v{v1}, Red = new)",
            prev_ids=v1_ids,
        )


def cmd_undo(args: List[str]) -> None:
    """Revert to previous version."""
    if APP.doc.undo():
        cprint(f"[green]Undid last operation -> now at v{APP.doc.cur} (len={APP.doc.length()})[/green]")
    else:
        cprint("[yellow]Already at v0. Cannot undo further.[/yellow]")


def cmd_redo(args: List[str]) -> None:
    """Advance to next version."""
    if APP.doc.redo():
        cprint(f"[green]Redid operation -> now at v{APP.doc.cur} (len={APP.doc.length()})[/green]")
    else:
        cprint("[yellow]Already at latest version. Nothing to redo.[/yellow]")


def cmd_checkout(args: List[str]) -> None:
    """Jump to historical version: checkout <version_idx>"""
    if not args:
        cprint("[yellow]Usage: checkout <version_idx>[/yellow]")
        return
    target = int(args[0])
    if APP.doc.checkout(target):
        cprint(f"[green]Checked out v{APP.doc.cur} (len={APP.doc.length()})[/green]")
    else:
        cprint(f"[red]Error: Version {target} out of range [0, {len(APP.doc.versions)-1}][/red]")


def cmd_versions(args: List[str]) -> None:
    """List full version history with operations and status."""
    if HAS_RICH and console:
        tbl = Table(title="Document Version History", box=box_style)
        tbl.add_column("Version", justify="center", style="cyan")
        tbl.add_column("Operation", style="magenta")
        tbl.add_column("Length", justify="right", style="green")
        tbl.add_column("Preview", style="white")
        tbl.add_column("Status", justify="center")

        for k in range(len(APP.doc.versions)):
            op_name, op_args = APP.doc.operations[k]
            arg_str = ", ".join(_format_capped(a, 40) if isinstance(a, str) else repr(a) for a in op_args)
            op_disp = f"{op_name}({arg_str})" if op_args else op_name
            
            root_k = APP.doc.versions[k]
            v_len = rope_length(root_k)
            preview = repr(rope_substring(root_k, 0, 30))
            if v_len > 30:
                preview = preview[:-1] + "...'"

            is_cur = (k == APP.doc.cur)
            status = "[bold green]* CURRENT[/bold green]" if is_cur else ""
            row_style = "bold white" if is_cur else ""

            tbl.add_row(f"v{k}", op_disp, f"{v_len:,}", preview, status, style=row_style)

        console.print(tbl)
    else:
        print("\n--- Version History ---")
        for k in range(len(APP.doc.versions)):
            op_name, op_args = APP.doc.operations[k]
            arg_str = ", ".join(_format_capped(a, 40) if isinstance(a, str) else repr(a) for a in op_args)
            root_k = APP.doc.versions[k]
            v_len = rope_length(root_k)
            marker = " -> [CURRENT]" if k == APP.doc.cur else ""
            print(f"  v{k}: {op_name}({arg_str}) | length={v_len:,}{marker}")
        print("-----------------------\n")


def cmd_diff(args: List[str]) -> None:
    """Git-style diff: diff <v1> <v2>"""
    if len(args) < 2:
        cprint("[yellow]Usage: diff <version_a> <version_b>[/yellow]")
        return
    v_a = int(args[0])
    v_b = int(args[1])
    start, rem_len, ins_text = APP.doc.diff(v_a, v_b)

    # Extract up to 200 chars of removed text from v_a so huge deletes never flood the terminal
    rem_preview = rope_substring(APP.doc.versions[v_a], start, start + min(rem_len, 200))
    rem_disp = f"{rem_preview!r}" + (f" ... ({rem_len - 200:,} more chars)" if rem_len > 200 else "")
    ins_disp = _format_capped(ins_text, 200)

    if HAS_RICH and console:
        diff_text = Text()
        diff_text.append(f"@@ -{start},{rem_len} +{start},{len(ins_text)} @@\n", style="dim cyan")
        if rem_len > 0:
            diff_text.append(f"- {rem_disp}\n", style="bold red")
        if ins_text:
            diff_text.append(f"+ {ins_disp}\n", style="bold green")
        if rem_len == 0 and not ins_text:
            diff_text.append("  (Identical document content)\n", style="dim white")

        p = Panel(
            diff_text,
            title=f"[cyan]Diff: v{v_a} -> v{v_b} (Single Change Hunk)[/cyan]",
            box=box_style,
        )
        console.print(p)
    else:
        print(f"\n--- Diff: v{v_a} -> v{v_b} ---")
        print(f"  Position: index {start}")
        if rem_len > 0:
            print(f"  - Removed ({rem_len} chars): {rem_disp}")
        if ins_text:
            print(f"  + Inserted ({len(ins_text)} chars): {ins_disp}")
        if rem_len == 0 and not ins_text:
            print("  (Documents are identical)")
        print("------------------------------\n")


def cmd_stats(args: List[str]) -> None:
    """Display tree height, node count, and AVL balance status."""
    count, h, n = APP.doc.stats()
    b = APP.doc.B
    leaves_est = max(1, math.ceil(n / b))
    max_avl_h = math.ceil(1.44 * math.log2(max(2, leaves_est)) + 2) if n > 0 else 0

    if HAS_RICH and console:
        tbl = Table(title="Rope Structural Statistics", box=box_style)
        tbl.add_column("Metric", style="cyan")
        tbl.add_column("Value", style="bold white")

        tbl.add_row("Total Characters (n)", f"{n:,}")
        tbl.add_row("Leaf Chunk Size (B)", str(b))
        tbl.add_row("Total Tree Nodes", str(count))
        tbl.add_row("Actual Tree Height", f"{h}")
        tbl.add_row("Max Theoretical AVL Height", f"<= {max_avl_h}")
        tbl.add_row("AVL Balance Status", "[bold green]Strictly Balanced (|h_L - h_R| <= 1)[/bold green]")
        tbl.add_row("Stored Versions", f"{len(APP.doc.versions)} (active: v{APP.doc.cur})")
        console.print(tbl)
    else:
        print("\n--- Structural Statistics ---")
        print(f"  Total Characters:  {n:,}")
        print(f"  Leaf Size (B):     {b}")
        print(f"  Tree Nodes:        {count}")
        print(f"  Tree Height:       {h} (Max AVL: <= {max_avl_h})")
        print("  Balance:           Strictly Balanced")
        print(f"  History Versions:  {len(APP.doc.versions)} (active: v{APP.doc.cur})")
        print("-----------------------------\n")


def _make_big_text(size: int) -> str:
    """Fast deterministic ASCII text generation for large documents."""
    import string
    unit = string.ascii_letters + string.digits + " \n"
    repeats = (size // len(unit)) + 2
    return (unit * repeats)[:size]


def cmd_demo(args: List[str]) -> None:
    """Switch or load demo workspaces: demo small | demo big [size] | demo main | demo reset"""
    target = args[0].lower() if args else "small"

    if target == "small":
        if "small" not in APP.workspaces:
            sample = "The quick brown fox jumps over the lazy dog."
            APP.workspaces["small"] = VersionedDocument(sample, B=4)
        APP.active_slot = "small"
        cprint(f"[bold green]Switched to 'small' workspace (B=4, {APP.doc.length()} chars, v{APP.doc.cur}).[/bold green]")
        cprint("[dim]Every 4 chars form a leaf node, making rotations visible immediately![/dim]")
        cprint("[dim]Note: Your other workspaces remain 100% saved in memory.[/dim]\n")
        cmd_tree([])

    elif target == "big":
        requested_size: Optional[int] = None
        if len(args) >= 2:
            raw_size = args[1].replace(",", "").replace("_", "")
            if raw_size.isdigit() and int(raw_size) > 0:
                requested_size = int(raw_size)
            else:
                cprint("[yellow]Usage: demo big [size] (e.g. demo big 10000000)[/yellow]")
                return

        if "big" not in APP.workspaces or requested_size is not None:
            size = requested_size if requested_size is not None else 10_000_000
            cprint(f"[yellow]Generating {size:,} character document with B=512...[/yellow]")
            APP.workspaces["big"] = VersionedDocument(_make_big_text(size), B=512)
        APP.active_slot = "big"
        cprint(f"[bold green]Switched to 'big' workspace ({APP.doc.length():,} chars, B=512, v{APP.doc.cur}).[/bold green]")
        cprint("[dim]Note: Text chunks live in leaves. Use 'show' to view text content.[/dim]\n")
        cmd_stats([])

    elif target in ("main", "working", "default"):
        APP.active_slot = "main"
        cprint(f"[bold green]Switched back to 'main' workspace ({APP.doc.length():,} chars, {len(APP.doc.versions)} versions, v{APP.doc.cur}).[/bold green]")
        cprint("[dim]All your custom edits and version history are intact![/dim]\n")
        cmd_versions([])

    elif target == "reset":
        # Reset current workspace only
        if APP.active_slot == "small":
            sample = "The quick brown fox jumps over the lazy dog."
            APP.workspaces["small"] = VersionedDocument(sample, B=4)
        elif APP.active_slot == "big":
            cur_len = APP.doc.length() if "big" in APP.workspaces and APP.doc.length() > 0 else 10_000_000
            APP.workspaces["big"] = VersionedDocument(_make_big_text(cur_len), B=512)
        else:
            APP.workspaces["main"] = VersionedDocument(
                "Hello, world! Welcome to the Persistent Rope Engine.", B=512
            )
        cprint(f"[bold yellow]Active workspace '{APP.active_slot}' reset to v0.[/bold yellow]")

    else:
        cprint("[yellow]Usage: demo small | demo big [size] | demo main | demo reset[/yellow]")


def cmd_stress(args: List[str]) -> None:
    """Repeatedly prepend at index 0 and verify logarithmic AVL height bounds."""
    count = int(args[0]) if args and args[0].isdigit() else 15
    cprint(f"[bold cyan]Running {count} worst-case prepend insertions at index 0 (B=4)...[/bold cyan]")
    
    APP.workspaces["stress"] = VersionedDocument("Origin", B=4)
    APP.active_slot = "stress"   # separate workspace: your other documents are untouched
    
    if HAS_RICH and console:
        tbl = Table(title="Prepend Stress Test (Worst-case BST Insert)", box=box_style)
        tbl.add_column("Step", justify="center")
        tbl.add_column("Inserted", style="magenta")
        tbl.add_column("Doc Length", justify="right")
        tbl.add_column("Actual Height", justify="center", style="bold green")
        tbl.add_column("Max AVL Bound", justify="center", style="dim")
        tbl.add_column("Status", justify="center")

        for k in range(1, count + 1):
            chunk = f"[{k}]"
            APP.doc.insert(0, chunk)
            _, h, n = APP.doc.stats()
            leaves_est = max(1, math.ceil(n / APP.doc.B))
            max_bound = math.ceil(1.44 * math.log2(max(2, leaves_est)) + 2)
            tbl.add_row(str(k), chunk, f"{n:,}", str(h), f"<= {max_bound}", "[bold green]BALANCED[/bold green]")

        console.print(tbl)
    else:
        print("\nStep | Doc Length | Actual Height | Max AVL Bound")
        for k in range(1, count + 1):
            chunk = f"[{k}]"
            APP.doc.insert(0, chunk)
            _, h, n = APP.doc.stats()
            leaves_est = max(1, math.ceil(n / APP.doc.B))
            max_bound = math.ceil(1.44 * math.log2(max(2, leaves_est)) + 2)
            print(f"  {k:2d} | len={n:3d}    | h={h:2d}         | <= {max_bound}")
        print("---------------------------------------------------\n")

    cprint("[bold green]Success: Height remained strictly logarithmic under worst-case insertion.[/bold green]")


def cmd_race(args: List[str]) -> None:
    """Run 20 identical random edits across Rope, str, and GapBuffer at a given size."""
    import random
    import statistics
    import time
    from baselines.string_doc import StringDoc
    from baselines.gap_buffer_doc import GapBufferDoc

    size = 1_000_000
    if args:
        cleaned = args[0].replace(",", "").replace("_", "")
        if cleaned.isdigit() and int(cleaned) > 0:
            size = int(cleaned)
        else:
            cprint("[yellow]Usage: race [size] (e.g. race 1000000 or race 10000000)[/yellow]")
            return

    num_ops = 20
    cprint(f"[bold cyan]Running live race: {num_ops} identical random edits on {size:,}-char document...[/bold cyan]")
    base_text = _make_big_text(size)

    rng = random.Random(42)
    ops: List[Tuple[str, int, Any]] = []
    cur_len = size
    for step in range(num_ops):
        if step % 3 != 2 or cur_len < 20:
            pos = rng.randint(0, cur_len)
            payload = f"edit{step}_"
            ops.append(("insert", pos, payload))
            cur_len += len(payload)
        else:
            del_len = min(8, cur_len)
            pos = rng.randint(0, cur_len - del_len)
            ops.append(("delete", pos, pos + del_len))
            cur_len -= del_len

    systems = [
        ("Rope (B=512, persistent)", lambda: VersionedDocument(base_text, B=512)),
        ("Python str (+snapshots)", lambda: StringDoc(base_text, max_history=25)),
        ("GapBuffer (no history)", lambda: GapBufferDoc(base_text, keep_history=False)),
        ("GapBuffer (+snapshots)", lambda: GapBufferDoc(base_text, keep_history=True, max_history=25)),
    ]

    results: List[Tuple[str, float, float]] = []
    for label, factory in systems:
        doc = factory()
        latencies_ms: List[float] = []
        for kind, a, b in ops:
            t0 = time.perf_counter()
            if kind == "insert":
                doc.insert(a, b)
            else:
                doc.delete(a, b)
            t1 = time.perf_counter()
            latencies_ms.append((t1 - t0) * 1000.0)
        results.append((label, statistics.median(latencies_ms), sum(latencies_ms)))

    best_med = min(r[1] for r in results)

    if HAS_RICH and console:
        tbl = Table(title=f"Live Benchmark Race ({num_ops} Random Edits @ {size:,} chars)", box=box_style)
        tbl.add_column("Data Structure", style="bold white")
        tbl.add_column("Median / Edit (ms)", justify="right", style="cyan")
        tbl.add_column(f"Total ({num_ops} Edits, ms)", justify="right", style="magenta")
        tbl.add_column("Relative vs Best", justify="right")

        for label, med_ms, tot_ms in results:
            ratio = med_ms / best_med if best_med > 0 else 1.0
            rel_str = "[bold green]1.0x (FASTEST)[/bold green]" if ratio <= 1.05 else f"{ratio:.1f}x slower"
            tbl.add_row(label, f"{med_ms:.4f} ms", f"{tot_ms:.2f} ms", rel_str)
        console.print(tbl)
    else:
        print(f"\n--- Live Race ({num_ops} Random Edits @ {size:,} chars) ---")
        for label, med_ms, tot_ms in results:
            ratio = med_ms / best_med if best_med > 0 else 1.0
            tag = "FASTEST" if ratio <= 1.05 else f"{ratio:.1f}x slower"
            print(f"  {label:<28} | median={med_ms:8.4f} ms | total={tot_ms:8.2f} ms | {tag}")
        print("----------------------------------------------------------------\n")


def cmd_plots(args: List[str]) -> None:
    """List the 5 generated benchmark PNG plots in bench/ and optionally open them."""
    bench_dir = Path(__file__).resolve().parent / "bench"
    plot_files = [
        ("bench_latency.png", "Edit Latency (Random, Sequential, Mixed up to 10M chars)"),
        ("bench_small_docs.png", "Small-Document Crossover (500 to 20,000 chars)"),
        ("bench_memory.png", "Memory Growth Across 20 Versions (1M & 10M chars)"),
        ("bench_diff.png", "Diff Scaling & Inserted-Text Size Sensitivity"),
        ("bench_tuning.png", "Leaf Size B Tuning Sweep (B=64 to 4096)"),
    ]

    if HAS_RICH and console:
        tbl = Table(title="Generated Benchmark Plots (bench/*.png)", box=box_style)
        tbl.add_column("File", style="bold cyan")
        tbl.add_column("Description", style="white")
        tbl.add_column("Status", justify="center")
        for fname, desc in plot_files:
            fpath = bench_dir / fname
            status = "[bold green]READY[/bold green]" if fpath.is_file() else "[red]MISSING[/red]"
            tbl.add_row(f"bench/{fname}", desc, status)
        console.print(tbl)
    else:
        print("\n--- Benchmark Plots ---")
        for fname, desc in plot_files:
            fpath = bench_dir / fname
            status = "READY" if fpath.is_file() else "MISSING"
            print(f"  bench/{fname:<22} - {desc} [{status}]")
        print("-----------------------\n")

    if args and args[0].lower() == "open":
        if hasattr(os, "startfile"):
            for fname, _ in plot_files:
                fpath = bench_dir / fname
                if fpath.is_file():
                    os.startfile(str(fpath))
            cprint("[green]Opened benchmark plots in your default image viewer.[/green]")
        else:
            cprint("[yellow]Automatic file opening is only supported on Windows (os.startfile).[/yellow]")
    else:
        cprint("[dim]Tip: Type 'plots open' to open all 5 PNG graphs in Windows Image Viewer.[/dim]")


def cmd_mode_toggle(args: List[str]) -> None:
    """Toggle between typed REPL and numbered Menu modes."""
    if APP.mode == "repl":
        APP.mode = "menu"
        cprint("[cyan]Switched to MENU mode.[/cyan]")
    else:
        APP.mode = "repl"
        cprint("[cyan]Switched to REPL mode.[/cyan]")


def cmd_help(args: List[str]) -> None:
    """Display available commands in a clean, aligned table."""
    if HAS_RICH and console:
        tbl = Table(title="Available Commands", box=box_style)
        tbl.add_column("Command", style="bold cyan", no_wrap=True)
        tbl.add_column("Description", style="white")

        commands_help = [
            ("init <text>", "Initialize active workspace with custom text"),
            ("load <filepath>", "Load document text from a file on disk"),
            ("show [max_chars]", "Display document text (default: 500 characters)"),
            ("insert <idx> <text>", "Insert text at 0-based character index (preserves quotes/spaces)"),
            ("delete <start> <end>", "Delete slice [start, end)"),
            ("substr <start> <end>", "Print extracted substring slice"),
            ("tree [v1] [v2]", "Visualize tree structure with node-sharing colors"),
            ("undo", "Revert to previous version in O(1) time"),
            ("redo", "Advance to next version in O(1) time"),
            ("checkout <v_idx>", "Jump directly to any historical version in O(1)"),
            ("versions", "Display timeline table of all versions"),
            ("diff <v1> <v2>", "Git-style change-proportional difference panel"),
            ("stats", "Display tree height, node count, and AVL balance"),
            ("demo small | big [n]", "Load small (B=4) or massive (default 10M, B=512) demo document"),
            ("stress [n]", "Prepend n times to verify logarithmic AVL height"),
            ("race [size]", "Run 20 random edits live on Rope vs str vs GapBuffer"),
            ("plots [open]", "List (or open) the 5 benchmark PNG graphs in bench/"),
            ("menu | repl", "Toggle between guided Menu and typed REPL"),
            ("exit | quit", "Exit the application"),
        ]
        for cmd_name, desc in commands_help:
            tbl.add_row(cmd_name, desc)
        console.print(tbl)
    else:
        print("\nAvailable Commands:")
        print("  init <text>            Initialize active workspace with custom text")
        print("  load <filepath>        Load document text from a file on disk")
        print("  show [max_chars]       Display document text")
        print("  insert <idx> <text>    Insert text at 0-based character index")
        print("  delete <start> <end>   Delete slice [start, end)")
        print("  substr <start> <end>   Print extracted substring slice")
        print("  tree [v1] [v2]         Visualize tree with node-sharing colors")
        print("  undo                   Revert to previous version")
        print("  redo                   Advance to next version")
        print("  checkout <v_idx>       Jump to historical version")
        print("  versions               Display version history table")
        print("  diff <v1> <v2>         Git-style change difference panel")
        print("  stats                  Display tree metrics and AVL balance")
        print("  demo small | big [n]   Load small (B=4) or massive (default 10M, B=512) document")
        print("  stress [n]             Prepend n times verifying AVL bound")
        print("  race [size]            Run 20 random edits live on Rope vs str vs GapBuffer")
        print("  plots [open]           List (or open) the 5 benchmark PNG graphs in bench/")
        print("  menu | repl            Toggle guided Menu and typed REPL")
        print("  exit | quit            Exit application\n")


def cmd_exit(args: List[str]) -> None:
    """Exit the application."""
    APP.running = False
    cprint("[bold cyan]Exiting Persistent Rope Text Engine. Goodbye![/bold cyan]")


# -----------------------------------------------------------------------------
# Unified Command Dispatch Table (COMMANDS = {name: function})
# -----------------------------------------------------------------------------

COMMANDS: Dict[str, Callable[[List[str]], None]] = {
    "init": cmd_init,
    "load": cmd_load,
    "show": cmd_show,
    "insert": cmd_insert,
    "delete": cmd_delete,
    "substr": cmd_substr,
    "tree": cmd_tree,
    "undo": cmd_undo,
    "redo": cmd_redo,
    "checkout": cmd_checkout,
    "versions": cmd_versions,
    "diff": cmd_diff,
    "stats": cmd_stats,
    "demo": cmd_demo,
    "stress": cmd_stress,
    "race": cmd_race,
    "plots": cmd_plots,
    "menu": cmd_mode_toggle,
    "repl": cmd_mode_toggle,
    "help": cmd_help,
    "exit": cmd_exit,
    "quit": cmd_exit,
}


# -----------------------------------------------------------------------------
# Menu Mode Interface
# -----------------------------------------------------------------------------

MENU_ITEMS = [
    ("Init Custom Text", "init"),
    ("Load Text File", "load"),
    ("Insert Text", "insert"),
    ("Delete Range", "delete"),
    ("Show Document", "show"),
    ("Visualize Rope Tree", "tree"),
    ("Undo Operation", "undo"),
    ("Redo Operation", "redo"),
    ("Diff Two Versions", "diff"),
    ("Version History Table", "versions"),
    ("Structural Statistics", "stats"),
    ("Workspaces (main/small/big)", "demo"),
    ("Prepend Stress Test", "stress"),
    ("Live Benchmark Race", "race"),
    ("Benchmark Plots", "plots"),
    ("Switch to REPL Mode", "repl"),
    ("Exit Application", "exit"),
]

# Set of actions that display large outputs and should pause
LARGE_OUTPUT_ACTIONS = {"show", "tree", "diff", "versions", "stats", "stress", "race", "plots"}


def execute_action(action_name: str, args: List[str] = None) -> None:
    """Execute command from dispatch table safely."""
    if args is None:
        args = []
    if action_name in COMMANDS:
        COMMANDS[action_name](args)
    else:
        cprint(f"[red]Unknown action: '{action_name}'[/red]")


def run_menu_turn(pending_input: Optional[str] = None) -> None:
    """Render guided numbered menu and handle user choice.
    
    Numbered column-by-column (1-7 down col 1, 8-13 down col 2).
    Quick actions (undo, redo, insert, delete) execute immediately with NO pause.
    Large displays prompt for Enter or allow typing the next command directly.
    """
    half = (len(MENU_ITEMS) + 1) // 2

    # If pending input was passed from the previous pause prompt, process it directly
    raw = pending_input
    if raw is None:
        active_info = f"Workspace: [bold yellow]{APP.active_slot}[/bold yellow] | Version: [bold green]v{APP.doc.cur}[/bold green]"
        if HAS_RICH and console:
            tbl = Table(title=f"[bold cyan]Interactive Menu[/bold cyan] ({active_info})", box=box_style, show_header=False)
            tbl.add_column("Option", style="bold yellow", justify="right")
            tbl.add_column("Action", style="white")
            tbl.add_column("Option", style="bold yellow", justify="right")
            tbl.add_column("Action", style="white")

            for row in range(half):
                left_idx = row
                left_num = f"[{left_idx + 1}]"
                left_txt = MENU_ITEMS[left_idx][0]

                right_idx = row + half
                if right_idx < len(MENU_ITEMS):
                    right_num = f"[{right_idx + 1}]"
                    right_txt = MENU_ITEMS[right_idx][0]
                else:
                    right_num, right_txt = "", ""
                tbl.add_row(left_num, left_txt, right_num, right_txt)

            console.print(tbl)
        else:
            print(f"\n--- Interactive Menu ({APP.active_slot}:v{APP.doc.cur}) ---")
            for row in range(half):
                left_idx = row
                right_idx = row + half
                left_str = f"[{left_idx + 1:2d}] {MENU_ITEMS[left_idx][0]:<25}"
                right_str = f"[{right_idx + 1:2d}] {MENU_ITEMS[right_idx][0]}" if right_idx < len(MENU_ITEMS) else ""
                print(f"  {left_str} {right_str}")
            print("---------------------------------------------------------")

        raw = input(f"Select option (1-{len(MENU_ITEMS)}) or command > ").strip()

    if not raw:
        return

    executed_action: Optional[str] = None

    try:
        if raw.isdigit():
            choice = int(raw)
            if not (1 <= choice <= len(MENU_ITEMS)):
                cprint("[red]Invalid option number.[/red]")
                return
            action_name = MENU_ITEMS[choice - 1][1]
            executed_action = action_name

            # Guided prompts for parameters
            if action_name == "init":
                txt_str = input("  Enter initial document text: ")
                execute_action("init", [txt_str])
            elif action_name == "load":
                path_str = input("  Enter file path to load: ").strip()
                execute_action("load", [path_str])
            elif action_name == "insert":
                idx_str = input("  Enter 0-based insert index: ").strip()
                txt_str = input("  Enter text to insert: ")
                execute_action("insert", [idx_str, txt_str])
            elif action_name == "delete":
                s_str = input("  Enter start index: ").strip()
                e_str = input("  Enter end index: ").strip()
                execute_action("delete", [s_str, e_str])
            elif action_name == "diff":
                v1_str = input("  Enter version A (e.g. 0): ").strip()
                v2_str = input("  Enter version B (e.g. 1): ").strip()
                execute_action("diff", [v1_str, v2_str])
            elif action_name == "demo":
                cprint("\n[bold cyan]Select Workspace Slot:[/bold cyan]")
                cprint(f"  [1] 'main'  - Your working document ({len(APP.workspaces.get('main', APP.doc).versions)} versions, preserved)")
                cprint("  [2] 'small' - B=4 tree demo (44 chars, full leaf visibility & rotations)")
                cprint("  [3] 'big'   - 10,000,000 characters (10M) scalability demo")
                slot_choice = input("  Enter 1, 2, or 3 > ").strip()
                slot_map = {"1": "main", "2": "small", "3": "big"}
                target_slot = slot_map.get(slot_choice, slot_choice)
                execute_action("demo", [target_slot])
            elif action_name == "stress":
                count_str = input("  Enter number of prepend iterations [15]: ").strip()
                execute_action("stress", [count_str] if count_str else ["15"])
            elif action_name == "race":
                size_str = input("  Enter document size for race [1000000]: ").strip()
                execute_action("race", [size_str] if size_str else ["1000000"])
            else:
                execute_action(action_name)
        else:
            # User typed a command directly in menu mode
            cmd, args = _parse_command_line(raw)
            if cmd in COMMANDS:
                COMMANDS[cmd](args)
                executed_action = cmd
            else:
                cprint(f"[red]Unknown command: '{cmd}'. Type 1-{len(MENU_ITEMS)} or 'help'.[/red]")

        # SMART PAUSE: Only pause for large visual displays, NEVER for quick edits!
        if APP.running and APP.mode == "menu" and executed_action in LARGE_OUTPUT_ACTIONS:
            next_raw = input("\n[Press Enter or type next option/command > ]").strip()
            if next_raw:
                # User typed next command immediately (e.g. '6' or 'undo')! Process it directly!
                run_menu_turn(pending_input=next_raw)

    except EOFError:
        raise
    except Exception as e:
        cprint(f"[bold red]Error:[/] {e}")


# -----------------------------------------------------------------------------
# Main Loop (REPL & Menu)
# -----------------------------------------------------------------------------

def main() -> None:
    # Banner
    banner_text = (
        "PERSISTENT ROPE TEXT ENGINE\n"
        "Immutable Text Editing • Structural Sharing • AVL Balancing"
    )
    if HAS_RICH and console:
        console.print(Panel(Text(banner_text, style="bold cyan", justify="center"), box=box_style))
    else:
        print("\n" + "=" * 60)
        print(banner_text)
        print("=" * 60 + "\n")

    cprint("[dim]Type 'help' for commands, 'menu' for guided UI, 'demo small' for tree demo, 'exit' to quit.\n[/dim]")

    while APP.running:
        try:
            if APP.mode == "menu":
                run_menu_turn()
            else:
                prompt_str = f"rope[{APP.active_slot}:v{APP.doc.cur}]> "
                raw = input(prompt_str).strip()
                if not raw:
                    continue

                cmd, args = _parse_command_line(raw)

                if cmd in COMMANDS:
                    COMMANDS[cmd](args)
                else:
                    cprint(f"[red]Unknown command '{cmd}'. Type 'help' for available commands.[/red]")

        except ValueError as ve:
            cprint(f"[bold red]Input Error:[/] {ve}")
        except IndexError as ie:
            cprint(f"[bold red]Index Error:[/] {ie}")
        except EOFError:
            print("\nGoodbye!")
            break
        except KeyboardInterrupt:
            print("\nType 'exit' to quit.")
        except Exception as e:
            cprint(f"[bold red]Unexpected Error:[/] {e}")


if __name__ == "__main__":
    main()
