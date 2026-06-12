| trial | baseline tok | fixed tok | reduction | turns (b→f) | pytest (b/f) |
|------:|------:|------:|------:|:----:|:----:|
| 1 | 311,348 | 216,487 | 30.5% | 14→10 | ✓/✓ |
| 2 | 272,546 | 174,710 | 35.9% | 13→8 | ✓/✓ |
| 3 | 214,716 | 235,299 | -9.6% | 10→11 | ✓/✓ |

**Median token reduction: 30.5%** (range -9.6–35.9%)

- G1 freshness: PASS
- G2 outcome (fixed pass ≥ baseline pass): PASS (3/3 vs 3/3)
- G3 savings (median ≥ 20%): PASS
- G4 render invariants: PASS

**ALL GATES PASS**
