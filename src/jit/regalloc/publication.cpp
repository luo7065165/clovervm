#include "jit/regalloc/publication.h"

#include "jit/regalloc/allocation_state.h"
#include "jit/regalloc/packing.h"
#include "jit/transfer_storage.h"
#include "runtime/fatal.h"

#include <algorithm>
#include <cassert>
#include <cstddef>
#include <optional>

namespace cl::jit::regalloc
{
    namespace
    {
        struct SplitSource
        {
            Position position;
            PhysicalLocation location;
        };

        void publish_roots(std::span<const ReferenceMapSite> sites,
                           std::span<ReferenceMap> maps, const Bundle &bundle,
                           const SliceCoverage &coverage,
                           PhysicalLocation location)
        {
            if(location.is_stack() &&
               location.stack().kind() == StackLocationKind::FrameHeader)
                return;

            // One definition must cover both Early and Late. Adjacent
            // intervals in a packed bundle may describe different values.
            for(IntervalIndex i = coverage.first_interval;
                i <= coverage.last_interval; ++i)
            {
                const Interval interval = coverage.interval(bundle, i);
                auto site = std::ranges::lower_bound(
                    sites, interval.start, {}, &ReferenceMapSite::position);
                while(site != sites.end() &&
                      late(site->position) < interval.stop)
                {
                    maps[site->id.value()].locations.push_back(location);
                    ++site;
                }
            }
        }

        template <typename Map>
        void add_transfer(Map &sets, typename Map::key_type key,
                          AllocationType type, PhysicalLocation source,
                          PhysicalLocation destination)
        {
            if(storage(type, source) != storage(type, destination))
                sets[key].push_back({type, source, destination});
        }
    }  // namespace

    RegisterAllocationPlan publish(const PackedProblem &problem,
                                   const AllocationState &state,
                                   std::span<const ReferenceMapSite> sites,
                                   size_t reference_map_count)
    {
        assert(state.pending.empty());
        assert(std::ranges::is_sorted(sites, {}, &ReferenceMapSite::position));
        size_t count = 0;
        for(const Bundle &bundle: problem.bundles)
            count += bundle.occurrences.size();

        RegisterAllocationPlan result;
        result.reference_maps.resize(reference_map_count);
        for(const ReferenceMapSite &site: sites)
        {
            assert(site.position == early(site.position));
            if(site.id.value() >= reference_map_count)
                fatal("invalid JIT reference map ID");
        }
        result.occurrence_assignments.reserve(count);
        for(const BundlePartition &partition: state.bundle_partitions)
        {
            std::optional<SplitSource> source;
            for(SliceId id: partition.slices)
            {
                const Slice &slice = state.slice(id);
                const Bundle &bundle = problem.bundle(slice.bundle);
                const SliceBounds &bounds = slice.bounds;
                const auto location = state.slice_assignment(id);
                assert(location);
                // A transfer-only slice can carry a root without occurrences.
                if(!sites.empty() && bundle.type == AllocationType::GPR64Tagged)
                    publish_roots(sites, result.reference_maps, bundle,
                                  slice.coverage, *location);

                for(OccurrenceIndex i = bounds.begin_idx; i < bounds.end_idx;
                    ++i)
                {
                    const OccurrenceAnchor anchor =
                        bundle.occurrences[i].anchor;
                    result.occurrence_assignments.emplace(anchor, *location);
                    // Each binding is indexed at both ends. Publish it only
                    // from the argument, even when packing merged the ranges.
                    if(anchor.kind() != OccurrenceAnchor::Kind::EdgeArgument)
                        continue;
                    for(const IncidentConnection &binding:
                        bundle.incident(i, i + 1))
                    {
                        const SliceId parameter =
                            state.owning_slice(binding.other);
                        const auto destination =
                            state.slice_assignment(parameter);
                        assert(destination);
                        add_transfer(result.transfer_plan.edges,
                                     anchor.edge_id(), bundle.type, *location,
                                     *destination);
                    }
                }

                // All receivers at P read its original source. An empty slice
                // can receive at P and then supply a later point Q.
                if(bounds.incoming)
                {
                    assert(source && source->position == *bounds.incoming);
                    add_transfer(result.transfer_plan.splits, *bounds.incoming,
                                 bundle.type, source->location, *location);
                }
                if(bounds.outgoing)
                    source = SplitSource{*bounds.outgoing, *location};
            }
        }
        assert(result.occurrence_assignments.size() == count);
        return result;
    }
}  // namespace cl::jit::regalloc
