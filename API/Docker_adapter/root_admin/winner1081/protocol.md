# Historical winner-class test, version 1

## Question

On the fixed 64 archived Bitcoin mainnet headers, does the residue of a failed hash point toward the publicly recorded winning nonce more often than a residue taken from a different failure of the same header? This is a retrospective test of class prediction for one recorded winner per block. A hit means that the chosen class contains that winner. It never means that the worker found a new valid block.

Use all heights 799937 through 800000 from the previously verified fixture (SHA-256 c8e50a6ac9d222610a01f2a28e8d1c8d4a15778183969d85bd82e7569e024e57). Repeat the header integrity, proof-of-work, and parent checks. Use alternating rows from the ascending fixture, 32 per stage, beginning stage 1 with 799937. Use one fixed non-root native C predictor process per stage. The work uses new probe streams and the existing 1081 rule. This is additional analysis on the same historical blocks, not an independent sample of Bitcoin history.

## Observations and blinding

Give each predictor only the height and unchanged 76-byte prefix for its stage's headers. Hash distinct initial nonces drawn uniformly without replacement by collision rejection, using a per-height CPython-compatible pseudorandom stream seeded with (height << 8) + 177. Do not exclude the published winner using a label: the probe generator is blind. A probe qualifies only if Y, the SHA256d digest interpreted as a little-endian integer, is in [2^253,2^254). The archived winner passes the historical target and cannot enter this failure gate. Stop each template after 32768 qualifying failures. Pair consecutive eligible failures from the same template.

For a probe n and its observed residue r=(Y-1) mod 1081, the absolute own class is (n+r) mod 1081. The swapped class uses the paired failure's r instead. Accumulate complete histograms for all 1081 absolute classes, including counts where the displacement residue was zero. Each policy defines a hypothetical single fresh follow-up from the chosen class excluding n. No follow-up hash is needed. These are repeated one-step predictions. They do not simulate a trajectory excluding all past probes from later action sets.

Both workers must finish and the controller must hash their full output streams before looking up any winner class for scoring. Record per-stage SHA-256 commitments, per-header digests, worker overlap and raw counts. Reuse of previously published labels is permissible only on the auditing side. Histograms are reproducible from the pinned native source, fresh seeds and published header prefixes. The predictor does not receive the winning nonce or a winning-class field.

## Endpoint and decision

For template i let w be its archived winner, a=w mod 1081, M=2^32-1, and c=1+floor((2^32-1-a)/1081). A policy assigns the winner zero probability when its predicted class is not a. On a class match, the probability is 1/c, or 1/(c-1) if the displacement residue is zero. Since n was a failure, n cannot equal w. The unrestricted single-fresh-nonce policy assigns probability 1/M. If m of the 32768 predictions match the winner class and z of these have zero displacement, the template mean likelihood relative to uniform is

    L = M / 32768 * ((m-z)/c + z/(c-1)).

Compute L for own and swapped separately. Within each stage, use the 32 paired template-level differences L_own - L_swap and the 32 excesses L_own - 1. Compute the positive one-sided Student t test with 31 degrees of freedom for each. A positive class-prediction signal requires strictly positive means with p <= 0.05 for both comparisons in BOTH stages. Zero estimated variance is inconclusive. Publish all comparisons, normalized likelihoods and underlying counts. No cutoff tuning, selection of favorable subsets, early stopping for a positive result, or extension of the nonce budget. A positive result would concern the archived winners of this fixed interval, not a measured improvement in Bitcoin block production.
