#ifndef CL_JIT_REFERENCE_MAP_H
#define CL_JIT_REFERENCE_MAP_H

#include "jit/physical_location.h"
#include "util/dense_id.h"

#include <vector>

namespace cl::jit
{
    struct ReferenceMap
    {
        std::vector<PhysicalLocation> locations;
    };

    using ReferenceMapId = DenseId<ReferenceMap>;
}  // namespace cl::jit

#endif  // CL_JIT_REFERENCE_MAP_H
