#ifndef CL_JIT_REGALLOC_ASSIGNMENT_H
#define CL_JIT_REGALLOC_ASSIGNMENT_H

#include "jit/regalloc/allocation_state.h"
#include "jit/regalloc/frequency.h"
#include "jit/register_allocation_error.h"
#include "util/result.h"

#include <span>

namespace cl::jit::regalloc
{
    [[nodiscard]] Result<void, RegisterAllocationError>
    run_strategy(const AllocationTarget &target, const PackedProblem &problem,
                 std::span<const Frequency> frequencies,
                 AllocationState &state);

}  // namespace cl::jit::regalloc

#endif  // CL_JIT_REGALLOC_ASSIGNMENT_H
