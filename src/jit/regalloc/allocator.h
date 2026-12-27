#ifndef CL_JIT_REGALLOC_ALLOCATOR_H
#define CL_JIT_REGALLOC_ALLOCATOR_H

#include "jit/emission_assignments.h"
#include "jit/reference_map.h"
#include "jit/regalloc/publication.h"
#include "jit/register_allocation_error.h"
#include "jit/register_transfer_schedule.h"
#include "util/result.h"

#include <cstdint>
#include <vector>

namespace cl::jit
{
    class AllocationConstraints;
}

namespace cl::jit::regalloc
{
    // Owns its tables. All IDs refer to the original MachineSSA graph.
    struct RegisterAllocation
    {
        OccurrenceAssignments occurrence_assignments;
        RegisterTransferSchedule transfer_schedule;
        std::vector<ReferenceMap> reference_maps;
        uint32_t managed_frame_spill_extent;  // Value slots below FP, including
                                              // padding.
    };

    // Both entry points require published MachineSSA. Fixed cells must be
    // identical or disjoint within each area. SpillSlot is allocator-owned.
    Result<RegisterAllocation, RegisterAllocationError>
    allocate_registers(const ControlFlowGraph &graph,
                       const AllocationConstraints &constraints);

    Result<RegisterAllocatedCFG, RegisterAllocationError>
    allocate_and_materialize(CompilationSession &session,
                             const ControlFlowGraph &graph,
                             const AllocationConstraints &constraints);
}  // namespace cl::jit::regalloc

#endif  // CL_JIT_REGALLOC_ALLOCATOR_H
