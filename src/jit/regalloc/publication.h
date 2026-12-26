#ifndef CL_JIT_REGALLOC_OCCURRENCE_PUBLICATION_H
#define CL_JIT_REGALLOC_OCCURRENCE_PUBLICATION_H

#include "jit/reference_map.h"
#include "jit/regalloc/problem.h"
#include "jit/transfer_schedule.h"

#include <absl/container/btree_map.h>
#include <absl/container/flat_hash_map.h>

#include <cstddef>
#include <span>
#include <vector>

namespace cl::jit::regalloc
{
    struct AllocationState;
    struct PackedProblem;

    using OccurrenceAssignments =
        absl::flat_hash_map<OccurrenceAnchor, PhysicalLocation>;

    struct RegisterTransferPlan
    {
        absl::btree_map<Position, ParallelTransfer> splits;
        absl::flat_hash_map<BlockEdgeId, ParallelTransfer> edges;
    };

    struct ReferenceMapSite
    {
        Position position;
        ReferenceMapId id;
    };

    struct RegisterAllocationPlan
    {
        OccurrenceAssignments occurrence_assignments;
        RegisterTransferPlan transfer_plan;
        std::vector<ReferenceMap> reference_maps;
    };

    // Requires a complete assignment and sites ordered by Early position.
    // The map count includes unused IDs. The publication owns its tables.
    RegisterAllocationPlan publish(const PackedProblem &problem,
                                   const AllocationState &state,
                                   std::span<const ReferenceMapSite> sites,
                                   size_t reference_map_count);
}  // namespace cl::jit::regalloc

#endif  // CL_JIT_REGALLOC_OCCURRENCE_PUBLICATION_H
