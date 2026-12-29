import Lean
import Lean.Replay

/- A local driver for trusted Lean 4.19 object files. No project tactics or commands
   are elaborated. Project constants are replayed into a kernel environment. -/
open Lean Meta

structure UnitFile where
  path : String
  moduleId : String
  deriving FromJson

structure Slot where
  fromStep : Nat
  binder : String
  head : String
  projection : String
  deriving FromJson

structure Stage where
  decl : String
  pool : String
  file : Nat
  slots : Array Slot
  deriving FromJson

structure Job where
  key : String
  stages : Array Stage
  deriving FromJson

structure Manifest where
  units : Array UnitFile
  pools : Array (String × Array Nat)
  jobs : Array Job
  deriving FromJson

abbrev AtlasMap := Std.HashMap Name ConstantInfo
abbrev Pools := Std.HashMap String AtlasMap

deriving instance BEq for Lean.InductiveVal

def equivalentDecl (a b : ConstantInfo) : Bool :=
  match a,b with
  | .thmInfo u, .thmInfo v => u == v
  | .defnInfo u, .defnInfo v => u == v
  | .ctorInfo u, .ctorInfo v => u == v
  | .inductInfo u, .inductInfo v => u == v
  | .recInfo u, .recInfo v => u == v
  | .opaqueInfo u, .opaqueInfo v => u == v
  | _, _ => false

partial def closure (base : Environment) (src : AtlasMap) (n : Name)
    (seen : NameSet) : IO NameSet := do
  if seen.contains n then return seen
  if base.contains n then
    if src.contains n then throw <| IO.userError s!"base collision {n}"
    return seen
  let some ci := src[n]? | throw <| IO.userError s!"missing object dependency {n}"
  if ci.isUnsafe || ci.isPartial then throw <| IO.userError s!"unsafe dependency {n}"
  if let .axiomInfo _ := ci then throw <| IO.userError s!"project axiom {n}"
  let mut done := seen.insert n
  for key in ci.getUsedConstantsAsSet do
    done ← closure base src key done
  if let .inductInfo v := ci then
    for key in v.all ++ v.ctors do
      done ← closure base src key done
  return done

def gather (base : Environment) (pools : Pools) (data : Array ModuleData) (job : Job) : IO AtlasMap := do
  let mut total : AtlasMap := {}
  for stage in job.stages do
    let n := stage.decl.toName
    let some src := pools[stage.pool]? | throw <| IO.userError "unknown module pool"
    let some obj := data[stage.file]? | throw <| IO.userError "module index missing"
    let some (.thmInfo t) := obj.constants.find? (·.name == n)
      | throw <| IO.userError s!"theorem missing from specified object {n}"
    let some ci := src[n]? | throw <| IO.userError s!"missing constant {n}"
    unless equivalentDecl ci (.thmInfo t) do throw <| IO.userError s!"object disagreement {n}"
    for key in (← closure base src n {}) do
      let v := src[key]!
      if let some prev := total[key]? then
        unless equivalentDecl prev v do throw <| IO.userError s!"conflicting declarations {key}"
      else total := total.insert key v
  return total

def compose (job : Job) : MetaM Json := do
  let mut applied : Array Expr := #[]
  let mut linksFound : Array String := #[]
  for stage in job.stages do
    let n := stage.decl.toName
    let fn ← mkConstWithFreshMVarLevels n
    let (args, _, _) ← forallMetaTelescope (← inferType fn)
    for slot in stage.slots do
      let some baseTerm := applied[slot.fromStep]? | throwError "not topologically ordered"
      let mut term := baseTerm
      for direction in slot.projection.toList do
        let ty ← inferType term
        unless ty.isAppOf ``And do throwError "not a conjunction"
        if direction == 'R' then
          term ← mkAppM ``And.right #[term]
        else if direction == 'L' then
          term ← mkAppM ``And.left #[term]
        else throwError "unknown projection"
      let mut holes : Array Expr := #[]
      for arg in args do
        let md ← arg.mvarId!.getDecl
        if md.userName.toString == slot.binder then holes := holes.push arg
      unless holes.size == 1 do throwError "binder ambiguous or absent: {n}.{slot.binder}"
      let hole := holes[0]!
      if ← hole.mvarId!.isAssigned then throwError "already assigned"
      let expected ← instantiateMVars (← inferType hole)
      let supplied ← instantiateMVars (← inferType term)
      let some head := expected.getAppFn.constName? | throwError "target is not a predicate"
      unless head == slot.head.toName && supplied.getAppFn.constName? == some head do
        throwError "predicate mismatch: expected {head}, supplied {supplied.getAppFn}"
      unless ← isProp expected do throwError "binder is not a proposition"
      -- Rigid inductive parameters with different constructors cannot be
      -- unified by renaming the external variables.
      for a in expected.getAppArgs, b in supplied.getAppArgs do
        if let some na := a.getAppFn.constName? then
          if let some nb := b.getAppFn.constName? then
            if na != nb then
              if let some (.inductInfo _) := (← getEnv).find? na then
                if let some (.inductInfo _) := (← getEnv).find? nb then
                  throwError "incompatible inductive domains {na.toString} vs {nb.toString}"
      unless ← isDefEq expected supplied do
        throwError "cannot unify {toString expected} with {toString supplied}"
      hole.mvarId!.assign term
      let proj := if slot.projection.isEmpty then "" else " [" ++ slot.projection ++ "]"
      linksFound := linksFound.push s!"{n}.{slot.binder} <- {head}{proj}"
    applied := applied.push (mkAppN fn args)
  let some raw := applied.back? | throwError "empty job"
  -- Solve universe assignments inside binder types before generalising levels.
  let lower ← abstractMVars raw false
  let closed ← abstractMVars (← instantiateMVars lower.expr)
  let term := closed.expr
  let ty ← inferType term
  if term.hasMVar || term.hasFVar || ty.hasMVar || ty.hasFVar then throwError "unclosed term"
  for stage in job.stages do
    unless term.getUsedConstantsAsSet.contains stage.decl.toName do
      throwError "a requested theorem disappeared"
  let n := Name.str `AgentAtlas.Automatic job.key
  let decl := Declaration.thmDecl {name := n, levelParams := closed.paramNames.toList,
                                    type := ty, value := term}
  let env ← getEnv
  match env.addDeclCore 0 decl none true with
  | .error err => throwError "kernel: {err.toMessageData {}}"
  | .ok checked => setEnv checked
  let axioms ← collectAxioms n
  for ax in axioms do
    unless [`propext, `Quot.sound, `Classical.choice].contains ax do
      throwError "unapproved axiom {ax}"
  let mut goals : Array String := #[]
  let mut conclusion := ""
  let (proofGoals, result) ← lambdaTelescope term fun xs body => do
    let mut hypotheses : Array String := #[]
    for x in xs do
      let t ← inferType x
      if ← isProp t then hypotheses := hypotheses.push (← ppExpr t).pretty
    return (hypotheses, (← ppExpr (← inferType body)).pretty)
  goals := proofGoals
  conclusion := result
  return Json.mkObj [("theorem", toJson n.toString),
    ("links", toJson linksFound), ("assumptions",toJson goals), ("result",toJson conclusion),
    ("axioms", toJson (axioms.map Name.toString)), ("parameters",toJson lower.numMVars),
    ("term",toJson (← ppExpr term).pretty), ("type",toJson (← ppExpr ty).pretty)]

def output (fields : List (String × Json)) : IO Unit := do
  IO.println ("AA " ++ (Json.mkObj fields).compress)
  (← IO.getStdout).flush

def main (args : List String) : IO Unit := do
  initSearchPath (← findSysroot)
  let some input := args.head? | throw <| IO.userError "manifest required"
  let m : Manifest ← IO.ofExcept <| (Json.parse (← IO.FS.readFile input)) >>= fromJson?
  let mut files : Array ModuleData := #[]
  let mut imports : Array Import := #[]
  let mut regions := #[]
  let names := m.units.map (·.moduleId.toName)
  for u in m.units do
    let (obj, region) ← readModuleData u.path
    regions := regions.push region
    files := files.push obj
    for dep in obj.imports do
      if !names.contains dep.module && !imports.any (·.module == dep.module) then
        unless [`Init, `Std, `Lean, `Mathlib, `Batteries, `Aesop, `Qq].any (·.isPrefixOf dep.module) do
          -- These modules are never loaded as external dependencies. The checked
          -- closure must find every referenced project declaration in its own pool.
          output [("unloaded",toJson dep.module.toString),("consumer",toJson u.path)]
          continue
        imports := imports.push dep
  let mut pools : Pools := {}
  for (key,ids) in m.pools do
    let mut store : AtlasMap := {}
    for i in ids do
      for ci in files[i]!.constants do
        if let some v := store[ci.name]? then
          unless equivalentDecl v ci do throw <| IO.userError s!"duplicate constant {ci.name} in {key}"
        store := store.insert ci.name ci
    pools := pools.insert key store
  let base ← importModules imports {} 0
  let mut running := base
  let mut done : AtlasMap := {}
  let mut normalized : Std.HashMap Name Name := {}
  output [("objects",toJson files.size),("jobs",toJson m.jobs.size)]
  for job in m.jobs do
    let phase ← IO.mkRef "dependencies"
    try
      let needed ← gather base pools files job
      phase.set "replay"
      let mut fork := false
      let mut localNames : Std.HashMap Name Name := {}
      for (k,v) in needed do
        let user := privateToUserName k
        if let some old := localNames[user]? then
          unless k == old do throw <| IO.userError s!"name shadowing in assembly {user}"
        localNames := localNames.insert user k
        if let some old := normalized[user]? then
          if old != k then fork := true
        if let some prev := done[k]? then
          if !equivalentDecl v prev then fork := true
      let mut fresh : AtlasMap := {}
      for (k,v) in needed do
        if fork || !done.contains k then fresh := fresh.insert k v
      let env ← (if fork then base else running).replay fresh
      for (k,_) in needed do
        unless env.contains k do throw <| IO.userError s!"replay skipped {k}"
      if !fork then
        running := env
        for (k,v) in fresh do
          done := done.insert k v
          normalized := normalized.insert (privateToUserName k) k
      phase.set "composition"
      let (report, _, _) ← (compose job).toIO
        { fileName := "AgentAtlas", fileMap := default, maxHeartbeats := 50000000 }
        { env := env }
      output [("id",toJson job.key),("status",toJson "verified"),
              ("replayed",toJson needed.size),("report",report)]
    catch e =>
      output [("id",toJson job.key),("status",toJson (← phase.get)),("detail",toJson (toString e))]
  output [("finished",toJson m.jobs.size),("regions",toJson regions.size)]
