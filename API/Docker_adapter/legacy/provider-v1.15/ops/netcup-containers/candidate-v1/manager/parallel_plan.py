"""Pure bridge topology and estimated scheduling; no execution or admission.

Only a reviewed, complete actual Lean dependency DAG is admissible to a
runtime scheduler. The estimates here are not measurements or proof results.
"""
import re

ID = re.compile(r"[A-Za-z][A-Za-z0-9_.-]{0,127}\Z")

def need(ok, reason):
    if not ok:
        raise ValueError(reason)

def chain_tree(interfaces, leaf_ids):
    """Plan ordered composition, not proof independence or Lean source."""
    need(isinstance(interfaces, list) and isinstance(leaf_ids, list)
         and len(interfaces) == len(leaf_ids) + 1
         and 1 <= len(leaf_ids) <= 256, "CHAIN_SIZE")
    need(all(isinstance(x, str) and x for x in interfaces)
         and all(isinstance(x, str) and ID.fullmatch(x)
                 and not x.startswith("Merge_") for x in leaf_ids)
         and len(set(leaf_ids)) == len(leaf_ids), "CHAIN_IDS")
    nodes = [{"id": leaf, "start": i, "end": i+1,
              "source": interfaces[i], "destination": interfaces[i+1],
              "children": [], "requires_reviewed_actual_dependencies": True}
             for i, leaf in enumerate(leaf_ids)]
    current = list(nodes)
    levels = [[x["id"] for x in current]]
    while len(current) > 1:
        nxt = []
        for i in range(0, len(current), 2):
            left = current[i]
            if i+1 == len(current):
                nxt.append(left)
                continue
            right = current[i+1]
            need(left["end"] == right["start"] and
                 left["destination"] == right["source"], "INTERFACE_MISMATCH")
            node = {"id": f'Merge_{left["start"]}_{right["end"]}',
                    "start": left["start"], "end": right["end"],
                    "source": left["source"], "destination": right["destination"],
                    "children": [left["id"], right["id"]],
                    "requires_reviewed_actual_dependencies": True}
            nodes.append(node)
            nxt.append(node)
        levels.append([x["id"] for x in nxt])
        current = nxt
    return {"nodes": nodes, "levels": levels, "root": current[0]["id"],
            "dependency_completeness_verified": False, "proof_evidence": False}

def estimate(tasks, requested_cores, admitted_cores, memory_bytes):
    """Deterministic list schedule with fixed reserved CPU/RAM and durations.

    Input dependencies must come from an independently reviewed DAG.
    Durations are positive estimated milliseconds, not observed telemetry.
    """
    for v in (requested_cores, admitted_cores, memory_bytes):
        need(type(v) is int and v > 0, "INVALID_BUDGET")
    cores = min(requested_cores, admitted_cores)
    need(isinstance(tasks, list) and 1 <= len(tasks) <= 1024, "TASK_COUNT")
    by = {}
    for t in tasks:
        need(isinstance(t, dict) and set(t) ==
             {"id", "requires", "duration_ms", "cores", "memory_bytes"},
             "TASK_FIELDS")
        name = t["id"]
        need(isinstance(name, str) and ID.fullmatch(name)
             and name not in by, "TASK_ID")
        for k in ("duration_ms", "cores", "memory_bytes"):
            need(type(t[k]) is int and t[k] > 0, "UNKNOWN_OR_INVALID_COST")
        need(t["cores"] <= cores and t["memory_bytes"] <= memory_bytes,
             "TASK_EXCEEDS_BUDGET")
        deps = t["requires"]
        need(isinstance(deps, list) and all(isinstance(x, str) for x in deps)
             and len(set(deps)) == len(deps) and name not in deps,
             "INVALID_DEPENDENCIES")
        by[name] = t
    children = {n: [] for n in by}
    for n, t in by.items():
        for d in t["requires"]:
            need(d in by, "UNKNOWN_DEPENDENCY")
            children[d].append(n)
    degree = {n: len(t["requires"]) for n, t in by.items()}
    queue = sorted(n for n in by if degree[n] == 0)
    order = []
    while queue:
        n = queue.pop(0)
        order.append(n)
        for child in children[n]:
            degree[child] -= 1
            if degree[child] == 0:
                queue.append(child)
        queue.sort()
    need(len(order) == len(by), "DEPENDENCY_CYCLE")
    remaining_path = {}
    for n in reversed(order):
        remaining_path[n] = by[n]["duration_ms"] + max(
            (remaining_path[c] for c in children[n]), default=0)
    time, done, pending, running, schedule = 0, set(), set(by), {}, []
    while pending or running:
        finished = [n for n, end in running.items() if end == time]
        for n in finished:
            del running[n]
            done.add(n)
        free_c = cores - sum(by[n]["cores"] for n in running)
        free_m = memory_bytes - sum(by[n]["memory_bytes"] for n in running)
        ready = sorted((n for n in pending if set(by[n]["requires"]) <= done),
                       key=lambda n: (-remaining_path[n], n))
        for n in ready:
            t = by[n]
            if t["cores"] <= free_c and t["memory_bytes"] <= free_m:
                end = time + t["duration_ms"]
                running[n] = end
                pending.remove(n)
                free_c -= t["cores"]
                free_m -= t["memory_bytes"]
                schedule.append({"id": n, "start_ms": time, "end_ms": end,
                                 "cores": t["cores"],
                                 "memory_bytes": t["memory_bytes"]})
        if running:
            time = min(running.values())
        else:
            need(not pending, "NO_FEASIBLE_PROGRESS")
    work = sum(t["cores"] * t["duration_ms"] for t in tasks)
    critical = max(remaining_path.values())
    return {"requested_cores": requested_cores, "effective_cores": cores,
            "memory_budget_bytes": memory_bytes, "critical_path_ms": critical,
            "lower_bound_ms": max(critical, (work + cores - 1)//cores),
            "estimated_makespan_ms": time, "schedule": schedule,
            "classification": "ESTIMATE_ONLY",
            "dependency_completeness_verified": False, "proof_evidence": False}


def profile_checkpoints(boundaries):
    """Map elapsed 30s thresholds to caller-verified complete boundaries.

    Input is a sequential baseline trace, not overlapping parallel timings.
    The caller verifies source identity, boundary completeness, actual elapsed
    measurement and source byte offsets. Do not insert into certified source.
    """
    need(isinstance(boundaries, list) and len(boundaries) <= 100000,
         "BOUNDARY_COUNT")
    next_mark, last_end, result = 30000, 0, []
    for event in boundaries:
        need(isinstance(event, dict) and set(event) ==
             {"source_path", "source_sha256", "declaration",
              "end_byte", "elapsed_end_ms", "segment_id"}, "BOUNDARY_FIELDS")
        for key in ("source_path", "declaration"):
            need(isinstance(event[key], str) and event[key]
                 and len(event[key]) <= 1024, "BOUNDARY_IDENTITY")
        h = event["source_sha256"]
        need(isinstance(h, str) and re.fullmatch(r"[0-9a-f]{64}", h),
             "SOURCE_HASH")
        end, offset = event["elapsed_end_ms"], event["end_byte"]
        need(type(end) is int and last_end <= end <= 86400000
             and type(offset) is int and offset >= 0, "BOUNDARY_ORDER")
        segment = event["segment_id"]
        need(isinstance(segment, str) and ID.fullmatch(segment),
             "SEGMENT_ID")
        last_end = end
        if end >= next_mark:
            last_mark = (end // 30000) * 30000
            result.append({
                **event, "first_threshold_ms": next_mark,
                "last_threshold_ms": last_mark,
                "threshold_count": (last_mark - next_mark)//30000 + 1,
                "ascii_comment": (
                    f"-- SPINAL_PROFILE checkpoint_from={next_mark//1000}s "
                    f"checkpoint_to={last_mark//1000}s "
                    f"observed_end_ms={end} segment={segment}"
                ),
            })
            next_mark = last_mark + 30000
    return {"markers": result, "interval_ms": 30000,
            "classification": "ANNOTATION_VIEW_ONLY",
            "requires_verified_source_boundaries": True,
            "proof_evidence": False}
