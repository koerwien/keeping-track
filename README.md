# keeping-track

A localhost-only, single-user web app for tracking tasks and projects.

The data is plain text, nothing else: **one flat `nodes/` folder of
`.txt` files — the filesystem is the database, the prose is the tree.**
A node's lines starting with `- ` declare its children, in order; a
child's filename carries its whole ancestry (`learn-rust_build a CLI.txt`
hangs below `learn-rust.txt`). A `_` in a name is doubled in its
filename; stems without an unescaped `_` are roots, and there may be
any number of them. No folders, no indexes, no formats beyond that. The app is just a lens over it; git is the safety net.

Status: **design phase** — the full plan lives in [DESIGN.md](DESIGN.md).
