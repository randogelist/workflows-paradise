# Difficulty-one equal-attempt benchmark, version 1

Status: source prepared for static review. Compilation, preflight, and measurement belong on the authorized Netcup host. Source preparation is not an execution receipt or a verified result.

## Frozen question and budget

Compare a seeded nonrepeating baseline with the current concrete mask-certificate candidate at the original difficulty-one target. Every accepted complete run has exactly **4,294,967,296 distinct point-candidate attempts per arm**, regardless of hits. Timing is a separate measured outcome. Neither arm stops after a hit.

The fixed seed is `20261129`. There are 16 shards, four nominal templates per shard, and 67,108,864 attempts per arm per nominal template. Thus each shard requires exactly 268,435,456 attempts per arm. Shard `s` owns nominal template IDs `4s` through `4s+3`. All 16 successful, nonduplicated shard receipts are necessary for the complete primary result.

An attempt is a fresh individually evaluated header candidate. A partial per-point rejection or a point probe would still consume an attempt. In this version there are no point probes and every point attempt completes the shared full SHA-256d backend. A symbolic certificate over a region is recorded separately; its covered members are not falsely reported as individually attempted. All certificate computation is included in candidate elapsed time.

## Active algorithms

Both arms use `d1_prepare` and `d1_hash`, the same OpenSSL backend caching the unchanged first SHA-256 block prefix. Every primary point attempt obtains the complete 256-bit digest. **Late-round early-gate rejection is not an active runtime optimization.** It must not be credited as a measured speedup.

The baseline evaluates a prefix of a seeded 32-bit bijection. Its components are xor with a key, right xor-shifts, and multiplication modulo `2^32` by odd constants. This is a cheap seeded pseudorandom-looking permutation. It is not claimed to be a uniformly sampled permutation from all `(2^32)!` possibilities or a cryptographic PRP.

The candidate permutes the 65,536 high-16-bit nonce prefixes, and independently permutes the low 16 bits within each prefix. Each complete region is an aligned numeric nonce cube of size 65,536. Before individually evaluating the first **eight region positions per template**, it calls the bounded exact bitmask exclusion procedure with `free_bits=16`. An `EMPTY` return skips that entire region; `UNKNOWN` causes ordinary full hashing. Later regions are hashed without a certificate call. The cap is fixed before the holdout labels are produced.

The arithmetic permutations in both arms are bijective, so neither arm repeats a nonce within a template. Candidate regions are disjoint. Neither a near-miss predictor, the previous `+23` pilot, a relabeled `+47` rule, nor an assumed fast exact root oracle is substituted for this procedure. The candidate has no access to baseline outcomes.

The two different prefixes need not find the same number of hits. If both arms eventually exhaust the same complete candidate set, a sound candidate necessarily has identical hit counts; such a comparison would measure work savings instead of selection enrichment.

## Fresh height-one-style offline templates

The header uses version 1, the genesis hash as its parent, timestamp `1231469665`, and `nBits=0x1d00ffff`. Its nonce initially equals zero and is replaced with each candidate nonce in little-endian byte order. It is an offline historical-target experiment, not a submission to the present Bitcoin network.

The Merkle root is the raw SHA-256d digest of a newly constructed single coinbase transaction. No historical winning nonce or winning Merkle root selects the benchmark samples. The 100-byte transaction is:

| Field | Encoding |
|---|---|
| Version | Little-endian 32-bit integer 1 |
| Input count | `01` |
| Previous transaction hash | 32 zero bytes |
| Previous output index | `ffffffff` |
| scriptSig length | `27` (39 bytes) |
| scriptSig | `01 01 24`, then ASCII `d1-equal-attempts-v1` (20 bytes), seed LE64, template ID LE64 |
| Sequence | `ffffffff` |
| Output count | `01` |
| Value | Little-endian 64-bit integer 5,000,000,000 satoshis |
| scriptPubKey length and script | `01 6a` (OP_RETURN) |
| Lock time | Four zero bytes |

The transaction's raw digest is serialized directly into the header Merkle-root field. Displayed Bitcoin hash strings reverse the raw digest byte order. The target comparison interprets the raw digest as the unsigned little-endian integer used by Bitcoin.

The original difficulty-one target is `65535 * 2^208`. A hit uses the inclusive comparison `hash <= target`.

### Overflow and quotas

If a template is exhausted before its arm's nominal quota is filled, the arm moves to a fresh deterministic overflow template and fills the remaining quota. For nominal base ID `b`, arm number `a` (baseline 0, candidate 1), and overflow index `k >= 1`, the template ID is

`64 + b + 64 * (2 * (k - 1) + a)`.

This mapping is disjoint from nominal IDs and across bases, arms, and overflow indices. Each overflow row retains its original `base_id`. Nominal IDs themselves are shared between the arms for matched template comparison.

Under the frozen version-one limits, overflow cannot occur in a correct run: at most 8 x 65,536 nonces can be symbolically excluded, leaving far more than the 67,108,864 required point attempts. The explicit overflow path preserves quota semantics if exhaustion occurs; finite output-capacity or other failures invalidate the receipt rather than silently reducing the quota.

## Timing and measurements

Each row's monotonic timer includes its coinbase/header construction, prefix preparation, permutation setup, full point hashing, necessary accounting, and all candidate certificate operations. `certificate_seconds` is a subset of `time_seconds`; it must not be added a second time. Both arms build their own identical nominal header inside their own timer. JSON serialization occurs afterward.

Within each shard, arm order alternates by nominal template ID: baseline first on even IDs, candidate first on odd IDs. This balances order within each four-template shard. Record the Netcup host, compiler/options, OpenSSL version, affinity, concurrency, and source hashes in the external execution receipt. Parallel shard timings must be interpreted with their actual resource allocation; summing them is not the same as elapsed batch wall time.

The reported counters include point attempts, full hashes, exact-target hits, certificate calls and successes, symbolically excluded nonces, certificate time, the minimum observed hash, the first hit's index, and successful headers/digests. First-hit indices are descriptive only and do not stop or change the run.

The 24- and 28-leading-zero-bit counts are **secondary synthetic diagnostics**, computed from the same full digests without additional point attempts. They are not Bitcoin difficulty-one hits, cannot tune this frozen run, and must not substitute for the primary target. In particular, a certificate excluding a 32-bit gate region can exclude candidates that would satisfy these easier diagnostics, so those diagnostic counts are not claims of a complete easier-target search.

The shard can record up to 32 complete winner records across its rows. It continues the full attempt quotas if that capacity is exceeded, but reports `unrecorded_winners` and a failed receipt. An accepted result requires every exact-target hit to have its corresponding independently checkable record. With the fixed eight nominal rows, output remains small; the hard row limit is 16 and exceeding it also fails the receipt.

## Commands and output contract

The executable accepts only `--check` or `--shard 0..15`. There is no seed override, adaptive budget, target override, early-success stopping, or post-result tuning option.

### Check output

`--check` emits one JSON object with schema `d1.equal.check.v1`:

```json
{
  "schema": "d1.equal.check.v1",
  "pass": true,
  "seed": 20261129,
  "sha_selfcheck": true,
  "coinbase_header_check": true,
  "validation_only": true,
  "primary_attempts": 0,
  "coinbase_bytes": 100,
  "late_early_gate_active": false
}
```

The Boolean values above describe the success shape, not an observed result. The SHA selfcheck and coinbase/header byte-layout checks are validation outside both primary arms. Each shard repeats this shared validation before beginning its timed rows. A fully completed successful SHA selfcheck performs 2,690 OpenSSL SHA-256d evaluations (1,026 cached and 1,664 independent one-shot evaluations), three additional cached-prefix compressions, 2,072 abstract gate computations, and exhaustive four-bit primitive-mask checks. The construction check additionally computes three coinbase SHA-256d digests. These are shared validation work, not primary attempts or primary hits. An early validation failure can perform less work and invalidates the receipt. No preflight check is executed locally.

The worker invokes `--check` once and then `--shard` once, so it performs two of these shared validation batches per successful shard. Independent receipt validation also recomputes template and witness hashes outside the measured arms. None of this validation work chooses a measured nonce or supplies a benchmark hit.

### Shard output

`--shard s` emits **one** JSON object, schema `d1.equal.shard.v1`, followed by a newline. It exits zero only for a complete successful shard. Top-level fields are:

| Field | Meaning |
|---|---|
| `schema`, `pass`, `shard`, `seed` | Identity and receipt status |
| `attempts_per_arm` | Fixed required total: 268,435,456 |
| `nominal_templates` | 4 |
| `attempts_per_nominal_template` | 67,108,864 |
| `actual_attempts.baseline`, `actual_attempts.candidate` | Completed point counts; both must equal the required total |
| `preflight_passed`, `preflight_in_primary` | Validation status; latter is false |
| `late_early_gate_active`, `stop_after_hit` | Both false |
| `error` | Null on success; fixed diagnostic string on failure |
| `rows` | Chronological per-arm/per-template measurements |

Each row contains `template_id`, `base_id`, `overflow_index`, `arm`, `requested_attempts`, `arm_attempt_start`, `attempts`, `full_hashes`, `point_probes`, `repeated_attempts`, `time_seconds`, `hits_d1`, `hits24`, `hits28`, `certificate_calls`, `certified_regions`, `excluded_nonces`, `certificate_seconds`, `max_certificate_rounds`, `template_exhausted`, `header_nonce0`, `min_hash`, `min_nonce`, `min_attempt`, `certified_region_positions`, `first_hit_attempt`, `unrecorded_winners`, and `winners`.

- `arm` is `baseline` or `candidate`.
- `arm_attempt_start` is the number of completed attempts for that arm earlier in the same shard, not a global index across shards.
- `first_hit_attempt` is one-based within the row, or null.
- `header_nonce0` is the exact 80-byte serialized header as 160 lowercase hex characters.
- `min_hash` is a 64-character numeric/display-order hex string, or null when no point was evaluated.
- `min_nonce` and one-based row-local `min_attempt` witness that minimum; both are null when no point was evaluated.
- `certified_region_positions` lists the zero-based region-order positions that were skipped, in ascending order. Each is in 0 through 7 and covers 65,536 nonces. The aligned numeric base is `permute16(position, key) << 16`, with the same key derivation as the candidate row. This permits independent rank reconstruction without enumerating the candidate set.
- Each winner has `attempt` (one-based row index), `arm_attempt` (one-based shard-arm index), `nonce`, `header` (160 hex characters with its actual nonce), `hash_raw` (64 raw-digest hex characters), and `hash_display` (the reverse-byte display string).
- Every accepted winner must satisfy independent SHA-256d recomputation and the exact inclusive target. The header must also match the deterministic template apart from its nonce.

### Reproducing candidate ranks

For a row-local one-based rank `k`, baseline nonce reconstruction is `permute32(k - 1, key)`. All arithmetic in `mix64` is modulo `2^64`; `permute32` uses modulo-`2^32` arithmetic and logical shifts. The key is `mix64(seed XOR mix64(template_id + arm_salt))`, with salts `0x75a82f6b09e43cd1` for baseline and `0xc8e2941357ab60df` for candidate. The exact bijections and constants are specified in `main.c`.

For the candidate, set `j=(k-1) mod 65536` and initially set `region=floor((k-1)/65536)`. For each ascending certified region position `s`, increment `region` if `s <= region`; this maps the live-region ordinal past skipped regions. Then `base=permute16(region,key)<<16`, `inner_key=mix64(key XOR base XOR 0x4f3b2981de60a7c5)`, and `nonce=base OR permute16(j,inner_key)`. These checks validate rank membership but do not independently prove a claimed region certificate; certificate soundness is a separate obligation.

## Interpretation and acceptance

Freeze and retain the exact source before observing any primary labels. Require successful external preflight, all 16 distinct shard IDs, identical source/configuration identity, exact per-arm totals, no truncated winner records, and independent verification of every winner. Verify deterministic header reconstruction and nonce uniqueness from the frozen bijections and disjoint region schedule. Missing or failed evidence does not become a pass.

Use the exact-target hit counts as the equal-attempt comparison; report timing separately. Shared templates and potential candidate-set overlap require paired/template-aware analysis. The approximately one expected difficulty-one hit per arm in this first fixed budget is too little evidence to claim a modest statistical enrichment. Synthetic diagnostics, isolated favorable counts, and a conditional mask argument do not establish a general mining speedup or a hard success guarantee.
