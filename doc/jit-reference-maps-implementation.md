# Implementing JIT reference maps through Machine IR

Use this checklist with the [reference map design](jit-reference-maps.md).
The deliverable is a verified Machine graph built from optimized Core IR.
Its dump shows the transfers, map ID and writable roots at every poll and
collecting call. Existing executable JIT paths must keep working throughout.

Each numbered step is an independently buildable change. Check off each item
once implemented and verified, before handing it over for review.
The numbers give a suggested landing order. The prerequisites show which
changes actually need one another.

| Step | Prerequisites |
|---|---|
| [1. Separate lowering from emission](#1-separate-lowering-from-emission) | None |
| [2. Give stack areas distinct identities](#2-give-stack-areas-distinct-identities) | None |
| [3. Support fixed stack clobbers](#3-support-fixed-stack-clobbers) | 2 |
| [4. Compute reference maps during publication](#4-compute-reference-maps-during-publication) | 2 |
| [5. Carry maps between graphs](#5-carry-maps-between-graphs) | 4 |
| [6. Support polls in MachineSSA and Machine](#6-support-polls-in-machinessa-and-machine) | 5, [generic side-exit accessors](#generic-side-exit-accessors-before-6a) |
| [7. Lower Core polls](#7-lower-core-polls) | 1, 6 |
| [8. Lower native calls](#8-lower-native-calls) | 7 |
| [9. Lower managed calls with register arguments](#9-lower-managed-calls-with-register-arguments) | 8 |
| [10. Support stack-passed managed arguments](#10-support-stack-passed-managed-arguments) | 3, 9 |

Steps 4–7 build the map machinery from the consumer back to the producer.
Step 8 introduces shared call constraints, error propagation and stack-only
map checks. Step 9 reuses those facilities without depending on the native
ABI. Step 3 can land any time after step 2 and before step 10.

## 1. Separate lowering from emission

- [x] Generalize [side-exit lowering](../src/jit/machine_ssa_lowering.cpp)
  into `lower_to_machine_ssa(session, graph)`. Select sunk instructions
  and plan exits against the original Core graph inside the pass. Commit
  one rewrite and update existing callers.
- [x] Extract [`lower_to_aarch64_machine_ir`](jit-reference-maps.md#shared-aarch64-lowering-entry-point)
  in the [AArch64 backend](../src/jit/aarch64_backend.cpp). Return the
  session-backed Machine graph, effective assignments and spill extent.
  Keep link-register preservation, constraints and allocation in this path.
- [x] Make `compile_to_aarch64` call the shared path and then emit. Preserve
  error propagation and call each IR observer exactly once.
- [x] Lower an existing Core graph with a side exit without a code cache
  or thunk. Check the sunk `BoxF64`, recovery operands and observer order.
  Run the same supported graph through the existing execution path.

## 2. Give stack areas distinct identities

### 2a. Preserve area identity through allocation and transfer resolution

- [x] Rename `LocalOrTemporary` to `FrameHeader` in [physical locations](../src/jit/physical_location.h),
  entry constraints, instruction encoding, printing and all fixtures.
  Keep incoming parameters, spills and header fields FP-relative. Only
  outgoing arguments use the managed call-time SP.
- [x] Include area in equality, hashing, [transfer storage](../src/jit/transfer_storage.h),
  occupancy, fixed-cell validation, overlap checks and feasibility. Sort
  extents by area before offset. Preserve same-area aliasing and the
  existing negative spill offsets. Reject fixed spill requirements so
  only the allocator can create spill slots.
- [x] Extend [Lean storage equality](../proofs/jit/CloverJIT/Allocation/Feasibility.lean)
  and [frame layout](../proofs/jit/CloverJIT/Allocation/FrameLayout.lean)
  to preserve the area across typed accesses to the same cell. Update
  concrete targets, examples and proofs.
- [x] Carry area through the C++ and Lean encoders, decoders and storage
  projections in both differential suites. Update the [Python comparator](../tests/allocation_differential/compare.py)
  and [fixture generator](../tests/materializer_differential/strategies.py).
- [x] Use synthetic transfers to check that incoming and outgoing cells
  at offset 32 require a copy, while a same-cell move disappears. Keep
  a spill at −8 live.

### 2b. Protect the frame header during materialization

- [x] In [`emit_copies`](../src/jit/cfg_materializer.cpp), call `fatal` on a
  resolved store into the header in Debug and Release. Allow header loads,
  eliminated identity copies and explicit backend link-register saves.
- [x] Force a mixed join and a split that would write a header field.
  Verify both fault and a field-preserving join succeeds.

## 3. Support fixed stack clobbers

- [x] Extend [allocation constraints](../src/jit/allocation_constraints.h)
  to use one ordered list of typed register and stack clobbers.
  Give each reservation a unique occurrence anchor.
- [x] In the [live-range scanner](../src/jit/regalloc/live_range_scanner.cpp),
  create a Late definition with no uses for each clobbered cell. Handle
  stack-only lists.
- [x] Generalize the [C++ validator](../src/jit/regalloc/problem.cpp) and
  [Lean occurrence rules](../proofs/jit/CloverJIT/Allocation/Problem.lean)
  together. Preserve fixed-location validity and temporary constraints.
- [x] With synthetic constraints, accept an Early use followed by a Late
  clobber of that cell. Reject a conflicting Late use, an Early clobber
  and any use supplied by the clobber. Check independent areas at the
  same offset in both models.

## 4. Compute reference maps during publication

- [x] Define the IR-owned `ReferenceMap` as a vector of `PhysicalLocation`
  and `ReferenceMapId` as its dense index. Keep `ReferenceMapSite` in
  the allocator with an Early position and ID.
- [x] Extend [`publish`](../src/jit/regalloc/publication.cpp) to take a
  position-ordered span of sites and the map count. Add the map array
  to `RegisterAllocationPlan`. Update all callers and structured bindings.
  Graphs without stops pass an empty span and zero count at this step.
- [x] Fill maps in the existing final-slice loop. Apply the
  [single-interval rule](jit-reference-maps.md#one-rule-for-both-kinds-of-stop)
  before visiting occurrences. Skip structural header cells, preserve
  other live copies and leave unused indices empty.
- [x] In [publication tests](../tests/test_jit_allocation_publication.cpp),
  supply synthetic sites directly. Compare against an independent
  site-first calculation for reordered IDs, holes, touching intervals,
  transfer-only spills, reused storage and live tagged copies.
  Use no CFG or poll opcode in these tests.

## 5. Carry maps between graphs

- [x] Add CFG ownership and read-only access to the [map array](jit-reference-maps.md#representation-and-ownership).
  Use named [builder factories](../src/jit/graph_builder.h) for all three
  levels. Core has no entries. MachineSSA appends empty maps. Machine
  takes ownership of the complete array at construction.
- [x] Test graph-local IDs and independent map contents within one session.
  Reject appending maps through Core and Machine builders.
- [x] Stage new IDs in [`RewriteContext`](../src/jit/graph_rewriter.h).
  Check index capacity, append on commit and preserve existing indices
  across rewrites. Never recycle holes.
- [x] Test staged allocation during lowering and MachineSSA rewrites,
  unused indices, no-op rewrites and ID capacity.
- [x] Pass the source map count to publication. Move the completed array
  through [`RegisterAllocation`](../src/jit/regalloc/allocator.h) into the
  Machine graph before `GraphBuilder::finalize()`. Keep MachineSSA unchanged.
- [x] Exercise transport with unused indices and empty maps. Check that
  materialization preserves populated synthetic maps on either side of
  an unused index. Step 6 supplies the first real owners.

## Generic side-exit accessors before 6a

- [x] Derive the side-exit region slot from the typed attribute layout in
  [instruction metadata](../src/jit/instruction.h). Expose the region ID
  and recovery arguments on generic instructions.
- [x] Use the accessors in CFG verification, AArch64 transition binding
  and allocation constraints. Compare generic and typed access across
  all five families and cover an empty recovery range.

## 6. Support polls in MachineSSA and Machine

### 6a. Represent polls and map IDs

- [x] Add `EffectProfile::MayEnterSafepoint`, the map ID attribute and
  `PollWithRefMap` at both machine levels in [instruction definitions](../src/jit/instruction.def).
  Cover typed and generic accessors, attribute storage, decoding and
  ID printing. Check that reconstruction preserves the ID and that a
  rewrite adding a second poll assigns it a fresh ID.

### 6b. Verify and print reference maps

- [x] Extend the [CFG verifier](../src/jit/cfg_verifier.cpp) to check effect
  and ID agreement, unique in-range owners, empty MachineSSA maps and
  legal, distinct Machine locations. Reject safepoints in side-exit regions.
  Print Machine roots alongside the ID and ignore unused Machine maps,
  including populated entries.

### 6c. Connect scanning to publication

- [x] Record one site per instruction carrying the effect during scanning,
  even for operand-free polls. Check IDs before indexing in Release and
  Debug. Move sites through `ScanResult` and `AssignedProblem` to publication.
  Assert the bounds in publication.
- [x] Check position order with reordered IDs, live tagged values, an
  unboxed value across an empty poll and removal of all polls.

### 6d. Support polls in the AArch64 backend through Machine IR

- [x] Give polls no register or stack clobbers. Account for the slow path
  in [link-register preservation](../src/jit/aarch64_link_register_preservation.cpp).
  Reject mapped instructions in the [emitter preflight](../src/jit/aarch64_cfg_emitter.cpp)
  with `JitCodeError::UnsupportedInstruction` in both builds.

### 6e. Check poll maps and materialized transfers

- [x] Build MachineSSA directly. Check fresh IDs for additional polls,
  reordered IDs, a surviving empty map, an invalid ID with zero roots
  and a graph with all polls removed.
- [x] Check the exact roots at a diamond join and a loop header. Inspect
  both incoming paths and the register swap on the backedge.
- [x] Force a spill across a poll. Match the mapped slot to the store
  before the poll and the reload feeding the return.

## 7. Lower Core polls

- [x] Add the standalone Core `Poll` carrying the effect and no ID.
  Preserve reachable polls in their original instruction order through
  optimization and lowering.
- [x] Lower each poll to `PollWithRefMap` with a fresh ID in the rewrite
  from step 1. Preserve the effect and commit the empty entry with its owner.
- [x] Run optimized Core graphs through the shared AArch64 entry point.
  Check instruction order, ID ownership, inserted copies and printed
  maps. Verify no-stop graphs retain existing behavior.

## 8. Lower native calls

### 8a. Migrate trusted calls

- [x] Rename `TrustedHandlerCall` to `NoSafepointCall` across translation,
  verification, constraints, link-register handling and supported emission.
  Rename the attribute to `target` and retain `TrustedHandlerTarget`.
  Preserve existing effects, platform clobbers and eligibility checks,
  including the one-to-three argument restriction. Keep rejection of
  raising helpers independent of safepoint eligibility. Leave `BoxF64`
  specialized.

### 8b. Generalize native argument counts

- [x] Apply the [native ABI](jit-reference-maps.md#native-calls) to
  `NoSafepointCall`. Use Early `x1`–`x7`, implicit thread state from `x25`
  into `x0` and a Late result in `x0`. Keep the one-to-three argument
  restriction in trusted-handler translation only.
- [x] Make AArch64 constraint construction fallible. Propagate
  `UnsupportedNativeCallArity` through the backend and diagnostic paths.
  Execute calls with zero and seven explicit arguments and check that
  eight arguments produce a recoverable compilation error.

### 8c. Lower collecting native calls

- [x] Lower Core `NativeCall` to `NativeCallWithRefMap` with a fresh ID.
  Keep the target, explicit tagged arguments and tagged result. Preserve
  `MachineState` for both families. Only the collecting family gets a map.
- [x] Implement the common mapped-call rule. Reserve all allocatable
  registers Late, omitting the fixed result from explicit clobbers.
  Require stack-only call maps.
  Preserve platform clobbers for non-collecting calls.
- [x] Check lowering alongside a poll, result use rewriting and the
  complete AArch64 clobber set. Verify that a live caller argument spills
  across a mapped call with an unused result and emission stays disabled.

### 8d. Test native call boundaries

- [x] Test collecting calls with zero, seven and eight explicit arguments.
  Check repeated inputs in `x1`–`x7` and an empty map when only the result
  is needed after the call.
- [x] Keep both native call forms when their results are unused. Check
  that a raise-only helper resumes in the interpreter at the operator.
- [x] Match tagged and unboxed spills to their reloads across a collecting
  call. Include only the tagged slot in the map. Verify existing trusted
  calls still execute and mapped calls cannot emit.

## 9. Lower managed calls with register arguments

### 9a. Represent resolved managed calls in Core IR

- [x] Replace Core `PythonCall` and its in-repo users with the separate
  [managed call families](jit-reference-maps.md#call-instructions-and-lowering).
  Store the resolved compiled target and interpreter return offset.
  Keep the closure operand separate from the adapted argument range.
- [x] Test operand traversal, reconstruction, unused results and printed
  target identity, including distinct closure operands sharing a target.

### Prerequisite for 9b. Support indirect instruction attributes

- [x] When attributes cannot fit inline, allocate them together with the
  operands. Store the attribute offset in slot 0 and the operand offset in
  slot 2. Keep the operand count and traversal unchanged.
- [x] Use the family layout for typed attribute access and record attribute
  indirection in family metadata for generic reference map and side exit IDs.

### 9b. Lower managed calls to MachineSSA

- [x] Test indirect storage of the compiled target, return offset and
  reference map ID with zero and multiple arguments, including generic ID
  access, operand traversal and reconstruction after storage growth.
- [x] Lower both families to their `WithRefMap` variants. Preserve result
  uses, allocate distinct IDs and preserve the link register
  for both families. Verify that suspended roots use surviving stack slots.

### 9c. Assign managed call registers

- [x] Apply the common mapped-call register reservations to both families.
  Use Early `x0`–`x7` for ordinary arguments, Early `x20` only for the
  closure and Late `x0` for the result. Clobber `x20` and `x24` Late.
  Return `UnsupportedManagedCallArity` for more than eight ordinary
  arguments until step 10.

### 9d. Test managed call boundaries

- [x] Test zero and eight arguments, two closures sharing code, argument
  and result reuse of `x0`, recovery-only liveness and a surviving value
  reloaded after return. Reject executable managed calls.

## 10. Support stack-passed managed arguments

### 10a. Accept incoming stack parameters

- [x] For zero-based `i >= 8`, assign the callee parameter to
  `IncomingParameter(32 + 8 * (i - 8))`. Preserve the frame header and
  accumulator constraints. Keep the interpreter entry limit until adapters exist.
- [x] Check that a live incoming parameter appears in poll and suspended
  call maps and reloads from the same cell. Exclude dead parameters.

### 10b. Size the outgoing argument area

- [x] Compute the maximum managed overflow count before assigning any
  call's constraints. Store the count in `AllocationConstraints` and let
  the backend copy it to the allocated CFG separately from the spill extent.
  Exclude closure operands and alignment padding.

### 10c. Constrain outgoing arguments and clobbers

- [ ] For zero-based `i >= 8`, use Early `OutgoingCallArgument(8 * (i - 8))`
  in the caller. Remove the temporary managed call arity restriction.
  Check the nonzero reservation on the allocated CFG for mixed arities.
- [ ] Reserve every outgoing argument cell with a Late clobber at each
  mapped call, including native calls and managed calls with no overflow.
  Exclude alignment padding. Polls preserve the entire outgoing area.

### 10d. Verify outgoing arguments through Machine IR

- [ ] Allow live tagged outgoing cells in poll maps. Stage an argument
  before a poll and check that the map and the call's Early input name
  the same cell. Exclude dead cells and reject outgoing cells
  in suspended caller maps.
- [ ] Test a poll before the largest call, odd overflow counts, reuse
  across arities and staging on an incoming edge. Check that live incoming
  parameters and spills survive a nested call and no outgoing root survives.

### 10e. Check the integrated Machine IR

- [ ] Inspect a final Machine dump for both managed families, both native
  families and polls. Verify a staged argument can supply a side-exit
  operand while retaining its outgoing area identity through Machine IR.

## Verification and stopping point

- [ ] For each code change, run its focused checks and
  `ninja -C build-debug all check`. Exercise the specified fatal and
  recoverable failures in Release too.
- [ ] For changes to the Lean model or fixture formats, run
  `lake build` and `lake build CloverJIT.Audit` in `proofs/jit`, then the
  affected [differential suites](../proofs/jit/README.md#build).
- [ ] Confirm existing executable paths still pass and no new poll or
  collecting call produces executable code.

Stop at Machine IR. [Executable integration](jit-reference-maps.md#executable-integration)
covers bytecode call specialization, fused entry, adapters, frame
capacity, outgoing offset resolution, PC binding, scanning and resumption.
Once polls are executable, force collection at every poll and check that
subsequent uses and side-exit recovery observe relocated values.
Exception unwinding and frame elision remain separate work.
