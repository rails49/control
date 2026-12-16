# Coding standards

These hold in every folder. The review holds a change to them. A folder's
own `CODING_STANDARDS.md` or `AGENTS.md` adds to them, and wins where it
asks for a specific comment.

## Comments

- Default to none. First try a better name, type or test.
- A docstring says what a caller must know and the signature does not show.
  Usually one to three lines.
- An inline comment states a constraint or trap the code cannot show.
- No history, rejected alternatives or design reasons. Those go in the
  commit, issue or ADR.
- Do not repeat the name or the code in words.
- Say what None, an empty value or a special case means where the type does not
  show it.
- Cite an issue or ADR only where the code looks wrong without it: a reader
  would "fix" it and break a decision. State the fact, then the number.
- Behaviour that spans modules goes in the folder's docs.
- These rules win over the style of the surrounding code. Trim the comments
  on code you change, and leave the rest.

### Trimming a file

A ticket that trims existing comments changes no code. The author and the
review each compare the old file with the new one:

- Before an issue or ADR number goes, ask whether a reader would "fix" the code
  without it. If so, keep the fact and the number.
- Before any other comment goes, look for its fact in the code and the folder's
  docs. If it is in neither and a caller or a later change needs it, keep it in
  one line, or move it to the docs if it spans modules.
- Check each comment that stays or is rewritten against the code, and each
  number it cites against the ADR or issue. List each contradiction in the pull
  request. Correct the comment or the doc, and leave the code.
- Keep comments that tools read, such as `type: ignore` and `noqa`.
- For Python and TypeScript, `uv run scripts/comments_only.py <path>...` passes.
