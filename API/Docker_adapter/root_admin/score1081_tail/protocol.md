# PrimeRoot1081 nested-target replay

Replay both stages of Netcup run 46144283662, originally built from commit
`7229543dbf4b4cfaff9e669d01fb9f4dfec8dff2`. Use its five RNG streams,
synthetic header tag, gate, three sampling arms, stage seeds and stopping rule.
Each stage has 1,048,576 qualifying headers in 524,288 two-header swap pairs.
The sampling seeds are 0xc0111747 and 0xd0111747. The historical projections
of both stages are recorded in reference.json.

For a SHA256d digest interpreted as a Bitcoin little-endian integer Y, a b-bit
hit means Y < 2^(256-b). Count hits for b = 8, 12, 16. For 12 bits, require
byte 31 equal to zero and the high nibble of byte 30 equal to zero. For 16
bits, require bytes 31 and 30 both equal to zero. Count first probes and each
of the own-residue, swapped-residue and uniform follow-up arms separately.
Retain the original zero-bit score for byte 31, the logical costs and the
physical deduplication accounting.

Each stage must match every recorded integer in reference.json, including the
original eight-bit block sums and squared sums. Require monotonically nested
hit counts. For each follow-up threshold and comparator retain the signed
sum and squared sum of the two-header block contrasts. Count a duplicate
candidate for every arm that chose it. The first probes are shared.

Report both stages and pooled counts. At each depth, a policy's complete yield
is (shared first hits + that arm's follow-up hits) / logical hashes per arm.
Within each arm the fraction of eight-bit hits reaching 12 or 16 bits directly
describes the conditional tail. Under uniform continuation the two fractions
are 1/16 and 1/256. The thresholds here describe a retrospective replay on the
original samples. Any subsequent confirmation requires independent samples.
