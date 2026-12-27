#include "jit/regalloc/allocator.h"

#include "jit/allocation_constraints.h"
#include "jit/regalloc/assignment.h"
#include "jit/regalloc/live_range_scanner.h"
#include "jit/regalloc/packing.h"

#include <utility>

namespace cl::jit::regalloc
{
    Result<RegisterAllocation, RegisterAllocationError>
    allocate_registers(const ControlFlowGraph &graph,
                       const AllocationConstraints &constraints)
    {
        auto [scan, frequencies, reference_map_sites] =
            CL_TRY(regalloc::scan_live_ranges(graph, constraints));
        const AllocationTarget &target = constraints.target();
        order_connections_for_packing(scan);
        PackedProblem problem = finalize(target, scan, pack(scan), frequencies);

        RegisterAllocationResult result =
            CL_TRY(assign(target, problem, frequencies));
        RegisterAllocationPlan plan = publish(
            problem, result, reference_map_sites, graph.reference_map_count());
        return Result<RegisterAllocation, RegisterAllocationError>::ok(
            {std::move(plan.occurrence_assignments),
             RegisterTransferSchedule::attach_transfers(
                 graph, std::move(plan.transfer_plan)),
             std::move(plan.reference_maps),
             result.managed_frame_spill_extent()});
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
