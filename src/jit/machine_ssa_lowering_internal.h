#ifndef CL_JIT_MACHINE_SSA_LOWERING_INTERNAL_H
#define CL_JIT_MACHINE_SSA_LOWERING_INTERNAL_H

#include "jit/instruction.h"

#include <absl/container/flat_hash_set.h>
#include <vector>

namespace cl::jit
{
    class ControlFlowGraph;

    namespace detail
    {
        using SunkInstructionIds = absl::flat_hash_set<InstructionId>;

        struct PlannedSideExit
        {
            InstructionId owner;
            InstructionId snapshot;
            std::vector<InstructionId> retained;
            std::vector<ProgramValueRef> arguments;
        };

        std::vector<PlannedSideExit>
        plan_side_exit_lowering(const ControlFlowGraph &graph,
                                const SunkInstructionIds &sunk_instructions);
    }  // namespace detail
}  // namespace cl::jit

#endif  // CL_JIT_MACHINE_SSA_LOWERING_INTERNAL_H
