# KING LeanExport ERC reference

Frozen 2026-12-17 as a successful example per operator report. Native E: Leaner, Lean 4.33.0. No rebuild or cache mutation. This is a measurement recipe, not final theorem certification. ERC here is the exported NDJSON line count; bytes and elapsed time are separate metrics. Numerical result and independent execution receipt not supplied. Preserve the command verbatim.

```powershell
wsl.exe -d Leaner -u leaner-runner --exec bash -c 'set -e; export LEAN_SYSROOT=/opt/lean/toolchains/lean-4.33.0-linux; export PATH=$LEAN_SYSROOT/bin:$PATH; r=$HOME/dedup-full-20261214/results/full-irrationality-operator-libraries/1797279479011974744-9699e118520b; export LEAN_PATH=$r/root-lake/build/lib/lean:$r/upper/LeanCutout/NativeMathlib/Mathlib433/.lake/build/lib/lean; m=FRONTDOOR_SPECIALISATION_2.KINGS_THEOREM.KX_FULL_FRONTDOOR_TRANSFER.UNCONDITIONAL_SUB_PACKAGE_MAIN; t=NumberTheory.FrontdoorSpecialisation2.Kings.KINGS_THEOREM_unconditional_candidate; d=$(mktemp -d $HOME/KING_ERC.XXXXXXXX); cd $d; echo KING_ERC_STARTED; time $HOME/.local/bin/leanexport-4.33.0 $m -- $t > KING.ndjson; test -s KING.ndjson; echo ERC=$(wc -l < KING.ndjson); echo BYTES=$(wc -c < KING.ndjson); echo OUTPUT=$d/KING.ndjson; echo KING_ERC_COMPLETE'
```

Requires the existing exporter and compatible retained imports. A missing dependency or failed export is an obstruction; do not substitute a conjecturized declaration. No provider pin adoption or execution authorization is implied.
