| trial | baseline tok | fixed tok | reduction | turns (b→f) | pytest (b/f) |
|------:|------:|------:|------:|:----:|:----:|
| 1 | 125,764 | 139,063 | -10.6% | 8→8 | ✓/✓ |
| 2 | 145,219 | 101,531 | 30.1% | 9→7 | ✓/✓ |
| 3 | 108,042 | 93,520 | 13.4% | 7→6 | ✓/✓ |

**Median token reduction: 13.4%** (range -10.6–30.1%)

- G1 freshness: PASS
- G2 outcome (fixed pass ≥ baseline pass): PASS (3/3 vs 3/3)
- G3 savings (median ≥ 20%): FAIL
- G4 render invariants: PASS

**GATES FAILED**
