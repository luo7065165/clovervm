#ifndef CL_JIT_REFERENCE_MAP_H
#define CL_JIT_REFERENCE_MAP_H

#include "jit/physical_location.h"
#include "runtime/fatal.h"
#include "util/dense_id.h"

#include <cstddef>
#include <cstdint>
#include <limits>
#include <vector>

namespace cl::jit
{
    struct ReferenceMap
    {
        std::vector<PhysicalLocation> locations;
    };

    using ReferenceMapId = DenseId<ReferenceMap>;

    inline ReferenceMapId next_reference_map_id(size_t count)
    {
        if(count > std::numeric_limits<uint32_t>::max())
            fatal("too many JIT reference maps");
        return ReferenceMapId(static_cast<uint32_t>(count));
    }
}  // namespace cl::jit

#endif  // CL_JIT_REFERENCE_MAP_H
