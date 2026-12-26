#ifndef CL_JIT_BYTECODE_TEMPORARY_LIVENESS_H
#define CL_JIT_BYTECODE_TEMPORARY_LIVENESS_H

#include "bytecode/bytecode_decoder.h"
#include "util/bit_set_vector.h"

#include <cassert>
#include <cstdint>

namespace cl::jit
{
    class BytecodeTemporaryLiveness
    {
    public:
        BytecodeTemporaryLiveness(const CodeObject &code_object,
                                  const BytecodeDecoder &decoder);

        // Prepare a block from the same decoder. Queries use block-relative
        // instruction indices and temporary indices starting after the locals.
        void prepare_block(const BytecodeBlock &block);
        bool live_before(uint32_t instruction_index,
                         uint32_t temporary_index) const
        {
            assert(instruction_index < prepared_instruction_count_);
            return live_before_.test(instruction_index, temporary_index);
        }

    private:
        bool is_temporary(BytecodeValueLocation location) const
        {
            return location.is_stack_slot() &&
                   location.frame_offset < -int32_t(n_locals_);
        }

        uint32_t temporary_index(BytecodeValueLocation location) const
        {
            assert(is_temporary(location));
            return uint32_t(-1 - location.frame_offset) - n_locals_;
        }

        void union_successors(const BytecodeBlock &block, BitSetView live);

        BitSetVector live_in_;
        BitSetVector live_before_;
        BitSetVector scratch_;
        uint32_t n_locals_;
        uint32_t n_temporaries_;
        uint32_t prepared_instruction_count_ = 0;
    };
}  // namespace cl::jit

#endif  // CL_JIT_BYTECODE_TEMPORARY_LIVENESS_H
