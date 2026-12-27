#include "jit/regalloc/allocator.h"

#include "jit/allocation_constraints.h"
#include "jit/regalloc/allocator_internal.h"
#include "jit/regalloc/assignment.h"
#include "jit/regalloc/live_range_scanner.h"

#include <utility>

namespace cl::jit::regalloc
{
    Result<AssignedProblem, RegisterAllocationError>
    assign_registers(const ControlFlowGraph &graph,
                     const AllocationConstraints &constraints)
    {
        using AssignRegistersResult =
            Result<AssignedProblem, RegisterAllocationError>;
        auto [scan, frequencies, reference_map_sites] =
            CL_TRY(regalloc::scan_live_ranges(graph, constraints));
        const AllocationTarget &target = constraints.target();
        order_connections_for_packing(scan);
        PackedProblem problem = finalize(target, scan, pack(scan), frequencies);

        // The spill area starts empty and grows down from offset zero.
        AllocationState state = initial_allocation_state(target, problem, 0);
        switch(assign(target, problem, frequencies, state))
        {
            case AssignmentStatus::Complete:
                return AssignRegistersResult::ok(
                    {std::move(problem), std::move(state),
                     std::move(reference_map_sites)});
            case AssignmentStatus::Blocked:
                return AssignRegistersResult::error(
                    RegisterAllocationError::UnsatisfiableRegisterConstraints);
            case AssignmentStatus::FrameOverflow:
                return AssignRegistersResult::error(
                    RegisterAllocationError::FrameOffsetOverflow);
        }
        __builtin_unreachable();
    }

    Result<RegisterAllocation, RegisterAllocationError>
    allocate_registers(const ControlFlowGraph &graph,
                       const AllocationConstraints &constraints)
    {
        AssignedProblem assigned_problem =
            CL_TRY(assign_registers(graph, constraints));
        RegisterAllocationPlan plan = publish(
            assigned_problem.problem, assigned_problem.state,
            assigned_problem.reference_map_sites, graph.reference_map_count());
        return Result<RegisterAllocation, RegisterAllocationError>::ok(
            {std::move(plan.occurrence_assignments),
             RegisterTransferSchedule::attach_transfers(
                 graph, std::move(plan.transfer_plan)),
             std::move(plan.reference_maps),
             assigned_problem.managed_frame_spill_extent()});
    }

    Result<RegisterAllocatedCFG, RegisterAllocationError>
    allocate_and_materialize(CompilationSession &session,
                             const ControlFlowGraph &graph,
                             const AllocationConstraints &constraints)
    {
        RegisterAllocation published =
            CL_TRY(regalloc::allocate_registers(graph, constraints));
        auto [materialized, overlay] =
            materialize_cfg(session, graph, published.transfer_schedule,
                            constraints.target().materialization_scratch(),
                            std::move(published.reference_maps));
        return Result<RegisterAllocatedCFG, RegisterAllocationError>::ok(
            {materialized,
             {std::move(published.occurrence_assignments), std::move(overlay)},
             published.managed_frame_spill_extent});
    }
}  // namespace cl::jit::regalloc
