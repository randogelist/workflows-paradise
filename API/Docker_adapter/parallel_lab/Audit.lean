import Lean
import Mathlib.Combinatorics.SimpleGraph.Cayley

open Lean Elab Command

-- Trusted consumer/audit code, separate from the submitted module.
-- The serialized Expr is compared with the exact pinned reference on Netcup.
run_cmd do
  let target := `SimpleGraph.mulCayley_compl_singleton_one
  let env ← getEnv
  let some info := env.find? target
    | throwError "TEST02_TARGET_MISSING"
  let isTheorem := match info with
    | .thmInfo _ => true
    | _ => match getOriginalConstKind? env target with
      | some .thm => true
      | _ => false
  unless isTheorem do
    throwError "TEST02_TARGET_NOT_THEOREM"
  let axioms ← collectAxioms target
  let allowed := #[`propext, `Classical.choice, `Quot.sound]
  unless axioms.all (fun name => allowed.contains name) do
    throwError "TEST02_UNAPPROVED_AXIOMS {axioms}"
  let olean ← liftIO <| findOLean `Mathlib.Combinatorics.SimpleGraph.Cayley
  let resolved ← liftIO <| IO.FS.realPath olean
  let result := Json.mkObj [
    ("target_name", toJson target.toString),
    ("target_is_theorem", toJson isTheorem),
    ("type_repr", toJson (reprStr info.type)),
    ("resolved_olean", toJson resolved.toString),
    ("axioms", toJson ((axioms.qsort Name.lt).map (fun name => name.toString)))
  ]
  logInfo m!"TEST02_AUDIT_JSON={result.compress}"
