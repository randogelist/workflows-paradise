# Historical1081 fixed mainnet replay

## Historical data and blinding

Use the 64 consecutive Bitcoin mainnet headers for heights 799937 through 800000 inclusive. Freeze the ascending ASCII fixture headers.tsv at SHA-256 c8e50a6ac9d222610a01f2a28e8d1c8d4a15778183969d85bd82e7569e024e57. Before the worker result is admitted, recompute the SHA256d of every original 80-byte header, compare the displayed block ID, decode its nBits, verify published proof of work and check all previous-block links against the anchored interval. Each header's first 76 bytes remain exactly as mined. Reserve its published winning nonce before drawing any experimental nonce. The exclusion set has no scoring contribution. This experiment samples alternative nonces offline. It does not reconstruct the historical miner's search order or the transactions and UTXO state.

## Fixed search and budgets

Two concurrent native workers run disjoint sets of 32 templates. Stage 1 uses zero-based even fixture rows (odd heights) and stage 2 uses the other rows. Use 32,768 eligible initial failures per template, grouped in consecutive pairs on that same template. The four PRNG streams use integer seeds (height << 8) + i for i=0,1,2,3, respectively initial probes, own-residue candidates, unrestricted candidates and swapped-residue candidates. Interpret each double SHA-256 digest as a little-endian uint256. A failure is eligible when its integer Y lies in [2^253,2^254), and its residue is (Y-1) mod 1081.

On an eligible failure at nonce n, the own arm samples m uniformly from allowed fresh nonces with (m-n) mod 1081 equal to its own residue. The swap arm uses the other eligible failure's residue from the same template and pair. Differences are computed in ordinary integer arithmetic. The uniform arm samples any available fresh nonce. Draw both initial failures before scoring any of the six follow-ups of the pair. The order of the three proposals rotates by eligible index among own/uniform/swap, uniform/swap/own, swap/own/uniform. Collision rejection applies across all arms and all initial queries on each template. The search hashes each accepted nonce exactly once. Charge the common initial probes plus one follow-up per eligible failure to each arm. Keep the work performed to validate the historical originals separate from experimental hash counts.

## Outcomes and decisions

For a follow-up let K be the number of zero bits in the most significant byte of the Bitcoin digest. H is 1 when this byte is zero. Report separately the number of alternative hashes satisfying the historical inclusive target from nBits. The historical target remains fixed at its genuine value for each header. Count both initial-probe and follow-up network-target hits and exclude the known winner in every case.

For each stage and control, compute the 32 template-level differences d_i in mean K or mean H between the own and control arms. With sample standard deviation s, report the unweighted mean, its standard error s/sqrt(32), and the upper tail of the Student t distribution with 31 degrees of freedom at t=mean(d)/(s/sqrt(32)). Use a positive mean and a one-sided p of at most 0.05 as the threshold. A zero estimated variance is inconclusive. This analysis treats templates as the units of replication. The selected interval is a fixed, contiguous historical sample.

1. Replicated score improvement requires K to beat both controls separately in both stages.
2. Confirmation of a diagnostic hit advantage additionally requires H to beat both controls separately in stage 2. Stage 1 hit results are descriptive.
3. Report every prespecified contrast and all actual network-target counts. No adaptive extension, data-dependent header replacement, or reselection of the winning comparator.

The experiment has 2,097,152 follow-ups per arm over the two stages. For comparison with an ideal random hash, the actual per-attempt probability is (target+1)/2^256. Expected counts at the historical target are model-based. The qualifying eight-bit proxy and the actual consensus target are distinct reported outcomes.
