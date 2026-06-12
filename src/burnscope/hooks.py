"""hooks.py — PreToolUse dedup hook for Read (fix #1).

Hashes the file's CURRENT bytes at read time; a hit on a prior byte-identical read is DENIED with a
reason the model obeys. Any edit changes the hash, so fresh reads always pass (freshness gate G1).
Implemented in S9.
"""


def make_dedup_hook(out_dir, cwd):
    raise NotImplementedError("hooks.make_dedup_hook — implemented in S9")
