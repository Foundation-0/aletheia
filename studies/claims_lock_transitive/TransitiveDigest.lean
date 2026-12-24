/-
Exports what each claim means to Lean's kernel, for `claims-lock` to hash.

  lean --run TransitiveDigest.lean MODULE[,MODULE...] CLAIM [CLAIM...]

For every constant reachable from the claims' statements it prints the expression nodes of that
constant (shared subterms once) and one record. A theorem contributes its statement only, so
proofs stay free to change. A definition contributes its body. An inductive type contributes its
constructors and recursors. For every claim it also prints the axioms its proof rests on.

Core Lean only. Binder names, binder brackets, `mdata` and universe parameter names are dropped.
-/
import Lean
open Lean

structure Out where
  ids : Std.HashMap Expr Nat := {}
  next : Nat := 0
  /-- Constants the kernel reads here, including those behind projections and literals. -/
  refs : NameSet := {}

abbrev M := StateT Out IO

def emit (j : Json) : IO Unit := IO.println j.compress
def str (n : Name) : Json := Json.str (n.toString (escape := true))

partial def level (ps : List Name) : Level → Json
  | .zero => Json.str "0"
  | .succ l => Json.arr #["s", level ps l]
  | .max a b => Json.arr #["m", level ps a, level ps b]
  | .imax a b => Json.arr #["i", level ps a, level ps b]
  | .param n => match ps.idxOf? n with
    | some i => Json.arr #["p", toJson i]
    | none => Json.arr #["?", str n]
  | .mvar _ => Json.str "mvar"

def fresh (e : Expr) (fields : Array Json) : M Nat := do
  let s ← get
  emit (Json.arr (#[Json.str "n", toJson s.next] ++ fields))
  let refs := match e with
    | .const n _ | .proj n .. => s.refs.insert n
    | .lit (.natVal _) => s.refs.insert ``Nat
    | .lit (.strVal _) => s.refs.insert ``String
    | _ => s.refs
  set { ids := s.ids.insert e s.next, next := s.next + 1, refs : Out }
  return s.next

partial def node (ps : List Name) (e : Expr) : M Nat := do
  if let some i := (← get).ids[e]? then return i
  match e with
  | .bvar i => fresh e #["b", toJson i]
  | .sort l => fresh e #["sort", level ps l]
  | .const n ls => fresh e #["const", str n, Json.arr (ls.map (level ps)).toArray]
  | .app f a => let i ← node ps f; let j ← node ps a; fresh e #["app", toJson i, toJson j]
  | .lam _ t b _ => let i ← node ps t; let j ← node ps b; fresh e #["lam", toJson i, toJson j]
  | .forallE _ t b _ => let i ← node ps t; let j ← node ps b; fresh e #["pi", toJson i, toJson j]
  | .letE _ t v b _ =>
    let i ← node ps t; let j ← node ps v; let k ← node ps b
    fresh e #["let", toJson i, toJson j, toJson k]
  | .lit (.natVal n) => fresh e #["nat", Json.str (toString n)]
  | .lit (.strVal s) => fresh e #["str", Json.str s]
  | .proj s i b => let j ← node ps b; fresh e #["proj", str s, toJson i, toJson j]
  | .mdata _ b => node ps b
  | .fvar _ | .mvar _ => throw (IO.userError "open term in the environment")

/-- Kind, body to follow, further constants to follow, and flags that change meaning. -/
def parts : ConstantInfo → String × Option Expr × List Name × Array Json
  | .axiomInfo v => ("axiom", none, [], #[toJson v.isUnsafe])
  | .thmInfo _ => ("theorem", none, [], #[])
  | .defnInfo v => ("def", some v.value, [], #[toJson (v.safety == .safe)])
  | .opaqueInfo v => ("opaque", some v.value, [], #[toJson v.isUnsafe])
  | .quotInfo _ => ("quot", none, [], #[])
  | .inductInfo v => ("inductive", none, v.ctors ++ v.all,
      #[toJson v.numParams, toJson v.numIndices, Json.arr (v.ctors.map str).toArray, toJson v.isUnsafe])
  | .ctorInfo v => ("constructor", none, [v.induct], #[toJson v.cidx, toJson v.numParams, toJson v.numFields])
  | .recInfo v => ("recursor", none, v.all, #[toJson v.numParams, toJson v.numIndices,
      toJson v.numMotives, toJson v.numMinors, toJson v.k])

def record (env : Environment) (ci : ConstantInfo) : IO (List Name) := do
  let (kind, body, more, flags) := parts ci
  let ps := ci.levelParams
  let mod := match env.getModuleIdxFor? ci.name with
    | some i => env.header.moduleNames[i.toNat]!
    | none => .anonymous
  let ((ty, val), out) ← (do
    let t ← node ps ci.type
    let v ← match body with
      | some b => some <$> node ps b
      | none => pure none
    return (t, v) : M (Nat × Option Nat)).run {}
  let refs := more.foldl (·.insert ·) out.refs |>.toList
  emit (Json.arr #["c", str ci.name, kind, str mod, toJson ps.length, toJson ty, toJson val,
    Json.arr flags, Json.arr (refs.map str).toArray])
  return refs

partial def close (env : Environment) (todo : List Name) (seen : NameSet) : IO Unit := do
  match todo with
  | [] => return
  | n :: rest =>
    if seen.contains n then close env rest seen
    else
      let some ci := env.find? n | throw (IO.userError s!"unknown constant {n}")
      let more ← record env ci
      close env (more ++ rest) (seen.insert n)

/-- Axioms under a constant, proofs included. -/
partial def axiomsOf (env : Environment) : List Name → NameSet → Array Name → Array Name
  | [], _, acc => acc
  | n :: rest, seen, acc =>
    if seen.contains n then axiomsOf env rest seen acc else
    let seen := seen.insert n
    match env.find? n with
    | none => axiomsOf env rest seen acc
    | some ci =>
      let acc := if ci matches .axiomInfo _ then acc.push n else acc
      let body := (ci.value? (allowOpaque := true)).map (·.getUsedConstants) |>.getD #[]
      let more := match ci with
        | .inductInfo v => v.ctors
        | _ => []
      axiomsOf env (ci.type.getUsedConstants.toList ++ body.toList ++ more ++ rest) seen acc

def main (args : List String) : IO UInt32 := do
  let mods :: claims := args | throw (IO.userError "usage: MODULES CLAIM...")
  initSearchPath (← findSysroot)
  let imports := (mods.splitOn ",").toArray.map fun m => { module := m.toName : Import }
  let env ← importModules imports {}
  let names := claims.map String.toName
  for n in names do
    unless env.contains n do throw (IO.userError s!"unknown claim {n}")
  close env names {}
  for n in names do
    let ax := (axiomsOf env [n] {} #[]).qsort Name.lt
    emit (Json.arr #["a", str n, Json.arr (ax.map str)])
  return 0
