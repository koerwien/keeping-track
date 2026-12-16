"""Pure logic of the flat forest: names, the file contract, dash lines.

No I/O lives here — everything works on strings and lists, which makes the
whole model trivially testable (DESIGN.md §4). The filename stem is the
flattened path: names joined with `_`, each name's own underscores doubled.
Parsing and building are exact inverses (DESIGN.md §2.1).
"""
from __future__ import annotations

import re
import unicodedata

STATUS_VOCABULARY = ("todo", "doing", "done", "archived")

STATUS_RE = re.compile(r"^status: (\S+)$")

# A filename cannot contain the path separators / and \, and NTFS cannot
# store these either: it substitutes the private-use character U+F000 +
# the original codepoint (':' → U+F03A, '?' → U+F03F). Stems use that
# same spelling on every platform, so a file created under Linux is still
# the same node when Windows opens the forest — and what the user types
# is what the app shows.
ILLEGAL = '<>:"|?*/\\'
_PUA_BASE = 0xF000
_ENCODED = {char: chr(_PUA_BASE + ord(char)) for char in ILLEGAL}
_DECODED = {encoded: char for char, encoded in _ENCODED.items()}


# --- names & stems ---

def encode_illegal(name: str) -> str:
    """Node name → filename-safe spelling. Already-encoded stems pass
    through, so this is safe to apply at every filesystem boundary."""
    return "".join(_ENCODED.get(char, char) for char in name)


def decode_illegal(name: str) -> str:
    """Filename-safe spelling → node name, the inverse of encode_illegal."""
    return "".join(_DECODED.get(char, char) for char in name)


def canonical_stem(stem: str) -> str:
    """Normalize a stem read from the filesystem. WSL's drvfs shows NTFS's
    private-use characters as the original ASCII, Windows shows the
    private-use forms; both are encoded to the one internal spelling.
    NFC also folds macOS/HFS+ decomposed names back to composed ones."""
    return encode_illegal(unicodedata.normalize("NFC", stem))


def identity(stem: str) -> str:
    """The case- and normalization-insensitive key of a stem. Names are
    one node regardless of capitalisation or accent spelling; the stored
    stem keeps whatever spelling the user typed."""
    return canonical_stem(stem).casefold()


def escape(name: str) -> str:
    """Literal underscores doubled: keep_track → keep__track."""
    return name.replace("_", "__")


def build(path: list[str]) -> str:
    """List of names → filename stem. Exact inverse of parse()."""
    return "_".join(escape(canonical_stem(name)) for name in path)


def parse(stem: str) -> list[str]:
    """Filename stem → list of names. Exact inverse of build().

    Scanning left to right: `__` is a literal underscore, a single `_`
    separates two names.
    """
    stem = unicodedata.normalize("NFC", stem)
    names: list[str] = []
    current: list[str] = []
    i = 0
    while i < len(stem):
        if stem[i] == "_":
            if i + 1 < len(stem) and stem[i + 1] == "_":
                current.append("_")
                i += 2
                continue
            names.append(decode_illegal("".join(current)))
            current = []
            i += 1
            continue
        current.append(stem[i])
        i += 1
    names.append(decode_illegal("".join(current)))
    return names


def is_root(stem: str) -> bool:
    """A stem with no unescaped underscore is a root."""
    return len(parse(stem)) == 1


def parent_stem(stem: str) -> str | None:
    """The stem of the parent node, or None for a root (whose parent is home)."""
    path = parse(stem)
    if len(path) == 1:
        return None
    return build(path[:-1])


def own_name(stem: str) -> str:
    """The node's own name: the last path segment."""
    return parse(stem)[-1]


def child_stem(parent: str | None, name: str) -> str:
    """The derived stem of a child of `parent` (None = root) named `name`."""
    path = [] if parent is None else parse(parent)
    return build(path + [name])


CONTROLS = re.compile(r"[\x00-\x1f\x7f]")


def valid_name(name: str) -> bool:
    """A legal node name: non-empty, not the current/parent dot names, and
    no control characters — NUL is illegal on every filesystem and the
    rest don't belong in a name. Path separators and the other
    filename-illegal characters are fine: build() encodes them into the
    filename, so what you type is what you see."""
    return bool(name) and name not in (".", "..") and not CONTROLS.search(name)


# --- the file contract: one optional line ---

def split_content(text: str | None) -> tuple[str | None, str]:
    """File content → (status | None, prose). A missing file (None) is a
    plain note: no status, empty prose — callers need no special case.

    A `status: <word>` line only counts as the first line, and only with a
    word from the fixed vocabulary. Anything else is prose from line one.
    """
    if text is None:
        return None, ""
    lines = text.split("\n")
    if lines:
        match = STATUS_RE.match(lines[0])
        if match and match.group(1) in STATUS_VOCABULARY:
            rest = lines[1:]
            if rest and rest[0] == "":
                rest = rest[1:]  # the blank separator line
            return match.group(1), "\n".join(rest)
    return None, text


def join_content(status: str | None, prose: str) -> str:
    """(status, prose) → file content. Exact inverse of split_content()
    for canonical shapes."""
    if status is None:
        return prose
    return f"status: {status}\n\n{prose}"


# --- hierarchy in prose: dash lines ---

def child_names(prose: str) -> list[str]:
    """Child names declared by `- ` lines, in line order. Duplicates kept.

    Leading whitespace on a line is ignored (indentation is cosmetic);
    the name is the rest of the line, trimmed. A bare `-` or `- ` names
    nothing, and `-word` (no space) is plain prose.
    """
    names: list[str] = []
    for line in prose.split("\n"):
        stripped = line.lstrip()
        if not stripped.startswith("- "):
            continue
        name = stripped[2:].strip()
        if name:
            names.append(name)
    return names


def scratch_dash_line(prose: str, name: str) -> str:
    """Remove the first dash line referencing `name`; leave the rest alone."""
    out: list[str] = []
    removed = False
    for line in prose.split("\n"):
        if not removed:
            stripped = line.lstrip()
            if stripped.startswith("- ") and identity(stripped[2:].strip()) == identity(name):
                removed = True
                continue
        out.append(line)
    return "\n".join(out)


def replace_dash_line_with_block(prose: str, name: str, block: str) -> str:
    """Rewrite the first dash line referencing `name` into a prose block
    (the merge): the block takes the line's place; everything before and
    after is untouched. Indentation is dropped — the block starts at
    column zero."""
    out: list[str] = []
    replaced = False
    for line in prose.split("\n"):
        if not replaced:
            stripped = line.lstrip()
            if stripped.startswith("- ") and identity(stripped[2:].strip()) == identity(name):
                replaced = True
                out.append(block)
                continue
        out.append(line)
    return "\n".join(out)


def replace_dash_line(prose: str, old: str, new: str) -> str:
    """Rewrite every dash line referencing `old` to `new`, in place —
    order and indentation preserved."""
    out: list[str] = []
    for line in prose.split("\n"):
        stripped = line.lstrip()
        if stripped.startswith("- ") and identity(stripped[2:].strip()) == identity(old):
            indent = line[: len(line) - len(stripped)]
            out.append(f"{indent}- {new}")
        else:
            out.append(line)
    return "\n".join(out)


def rewrite_dash_lines(prose: str, replacements: dict[int, str]) -> str:
    """Rewrite dash lines by position — the zero-based index among the
    names `child_names` reports — so one occurrence can change while an
    identical line elsewhere stays as typed. Everything else, including
    indentation, is untouched."""
    out: list[str] = []
    index = -1
    for line in prose.split("\n"):
        stripped = line.lstrip()
        if stripped.startswith("- ") and stripped[2:].strip():
            index += 1
            if index in replacements:
                indent = line[: len(line) - len(stripped)]
                out.append(f"{indent}- {replacements[index]}")
                continue
        out.append(line)
    return "\n".join(out)
