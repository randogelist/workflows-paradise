# Why the frozen free-16-bit certificate always returns UNKNOWN

**Status:** B-tier static derivation from source inspection and unsigned-word arithmetic. This argument has not been formalized or kernel-checked. It does not establish a general lower bound for SHA-256 search.

**Source pin:** `ac9afc11bc33dd3a5c7691b4d573201be236da18`.

**Dependencies:** the frozen `d1_sha.c` implementations of `gate_mask`, `mask_rounds`, `madd`, `mxor`, `mrotr`, `big0`, and `big1`; the `free_bits=16` calls in `main.c`; eight-bit bytes and 32-bit unsigned words, as required by the source's static assertions. This document adds analysis without modifying the frozen experiment.

## Statement

For every properly prepared `D1Context` and every numeric nonce base aligned to `2^16`, the frozen call

`d1_mask_exclude(ctx, base, 16, &rounds)`

returns `0` (UNKNOWN), with `rounds == 8`. The statement is independent of the header values, seed, and aligned base. It requires no random-hash assumption.

## First uncertainty and addition

The numeric nonce's low 16 bits are free. Little-endian nonce serialization followed by SHA-256's big-endian message-word interpretation makes `W3` have **unknown high 16 bits and known low 16 bits**. The initial state and `W0`, `W1`, and `W2` are fully known, so the first three rounds retain fully known state words.

In this implementation, adding a known constant to a word of that shape preserves the shape exactly. Below bit 16, all operands and carries are determined. At every higher bit, the independently unknown operand bit allows both output-bit values for each possible incoming carry. The carry-set overapproximation cannot make such an output bit known.

Consequently, after round four, `a4` and `e4` have exactly the low 16 bits known; the other six registers remain fully known.

## Rotation and XOR remove the remaining known bits

Number bits from 0 to 31, least significant first. Let the unknown-bit set be `U={16,...,31}`. The rotations used in the two big-sigma functions have the following images:

| Function | Rotation | Rotated unknown bits |
|---|---:|---|
| `big0` | 2 | 14 through 29 |
| `big0` | 13 | 3 through 18 |
| `big0` | 22 | 0 through 9, and 26 through 31 |
| `big1` | 6 | 10 through 25 |
| `big1` | 11 | 5 through 20 |
| `big1` | 25 | 0 through 6, and 23 through 31 |

The three sets for each function cover all 32 positions. The frozen XOR abstraction marks an output bit known only when both corresponding input bits are known: its known-bit support is their intersection. It forgets correlations between rotated copies of the same word.

Thus `big0(a4)` and `big1(e4)` are fully unknown. The explicit `madd` shortcut returns fully unknown whenever either operand is fully unknown. Therefore round five produces fully unknown `a5` and `e5`, regardless of the other operands.

## Exact exit round

Write `K` for a fully known word, `P` for a word with exactly its low 16 bits known, and `U` for a fully unknown word.

| Completed rounds | `a,b,c,d` | `e,f,g,h` |
|---:|---|---|
| 0–3 | K,K,K,K | K,K,K,K |
| 4 | P,K,K,K | P,K,K,K |
| 5 | U,P,K,K | U,P,K,K |
| 6 | U,U,P,K | U,U,P,K |
| 7 | U,U,U,P | U,U,U,P |
| 8 | U,U,U,U | U,U,U,U |

The new `a` and `e` remain unknown, while register shifts propagate that state. At round seven, `d` and `h` still have known low halves. At round eight, `state_unknown` succeeds for the first time, so `mask_rounds` exits with exactly eight rounds counted.

`gate_mask` initialized its output to fully unknown and leaves it unchanged on this exit. Every possible gate value belongs to that enclosure, including `0xa41f32e7`. The exclusion predicate therefore returns UNKNOWN.

## Interpretation and next requirement

This proves that the frozen free-16-bit certificate path cannot eliminate a region. A reported eight-round exit is predicted by the implementation. Any measured timing difference must be attributed to the actual permutation, accounting, and certificate overheads; it cannot be credited to successful family pruning. Sparse differences in hit counts do not overturn this identity.

Changing seeds or historical headers cannot activate this particular path. A successor needs a representation or family geometry that preserves useful constraints. A concrete next requirement is a sound enclosure of the gate values for a non-singleton nonce family that excludes the target gate value, with **both construction and checking** charged below enumerating that family. Retaining bit relations or bounded refinement are possible mechanisms, without an assumed speed advantage. If useful information appears only after splitting into singletons, the procedure has recovered enumeration.
