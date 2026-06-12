"""Burnscope — pprof for AI agents.

Profiles a Claude Agent SDK session into a token flamegraph (redundant re-reads, orientation
waste, context re-sent every turn), applies two fixes (a byte-identical read-dedup hook + a
generated repo map), and proves savings with a before/after where pytest stays green on both sides.
"""

__version__ = "0.1.0"
