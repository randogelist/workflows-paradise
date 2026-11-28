# PrimeRoot1081 zero-bit score protocol, version 2

This protocol fixes the native program, sampling and decisions before either stage runs. It tests the existing response rule on synthetic Bitcoin-format headers, using the eight-bit diagnostic target, with one new follow-up per arm on each qualifying template. It makes no mainnet claim.

## Sampling

The two independent seeded streams use 0xc0111747 and 0xd0111747. The synthetic 76-byte prefixes use experiment tag prime-root-score-v2, the stage index, a stage-specific counter and pseudorandom bits. Sample 1,048,576 eligible first failures per stage, grouped into 524,288 consecutive two-header blocks. A failure qualifies if its unsigned little-endian SHA256d output Y is in [2^253,2^254). For each eligible header with first nonce n and residue r=(Y-1) mod 1081, the own arm picks uniformly among fresh m satisfying (m-n) mod 1081 = r, using ordinary integer subtraction. The swapped arm uses the other eligible header's residue in the same block. The uniform arm uses an unrestricted fresh nonce. Arm-specific pseudorandom streams are fixed before outcomes are read. Each arm pays for the first hashes and its designated follow-up. Identical follow-ups within one template are physically hashed once and credited to all arms that chose them.

## Outcomes and decision

K equals the number of zero bits in digest[31], the most significant byte in the Bitcoin uint256 convention. H equals one if this byte is zero. The two C processes run one stage each, inside a bounded, network-isolated, unprivileged Netcup container. Nothing depends on which worker finishes first. The receipt retains raw arm totals, each block contrast sum and sum of squares, physical and logical counts, source and binary hashes, and measured stage-process overlap.

For each metric and control, X_b is the sum of the two own-minus-control differences in swap block b. With B blocks, S=sum X_b and Q=sum X_b^2, estimate delta=S/(2B) and Z=S/sqrt((B*Q-S^2)/(B-1)). Use a one-sided large-sample normal tail, 0.5*erfc(Z/sqrt(2)). A comparison passes when S>0, variance is positive and p<=0.05. Zero variance is inconclusive. The inference treats independently generated swap blocks as the sampling units.

1. Replicated score improvement requires K to pass against both controls separately in each of the two stages.
2. Empirical improvement in reaching the diagnostic target additionally requires H to pass against both controls on the independent stage 2 confirmation sample. The direct hit tests in stage 1 are descriptive.
3. Report every prespecified comparison, including negative outcomes. There is no adaptive extension, early stopping for a positive result, rule selection, or replacement of a completed stage.

The mathematical sensitivity calculation assumes independent output bits within each arm and a common small positive change in their zero probabilities. The empirical test does not assume that alternative is true. A score result alone is evidence about the number of zero bits. Live network target success requires separate evidence.
