"""Join pedal, adapter and strap resources by actual interface constraints."""
from . import availability, catalog, shortlist

REQUIRED = ("crank", "shoe_width_mm", "force_class", "depots")
OPTIONAL = ("limit", "prefer_depot")
EXCLUSIVE = True
FIELDS = ("id", "kind", "depot", "quality", "examined_at", "usable_until", "interface", "width_mm",
          "force_class", "count", "side")
MAX_EXAM_AGE = 30 * 86400


def normalize(row):
    catalog.exact(row, FIELDS)
    kind = row["kind"]
    if kind not in ("pedal", "adapter", "strap"):
        raise ValueError("kind must be pedal, adapter or strap")
    cooked = {"id": catalog.identifier(row["id"], "id"), "kind": kind,
              "depot": catalog.identifier(row["depot"], "depot").casefold(),
              "quality": catalog.integer(row["quality"], "quality", 1, 5),
              "width_mm": catalog.integer(row["width_mm"], "width_mm", 55, 180),
              "force_class": catalog.integer(row["force_class"], "force_class", 1, 5),
              "count": catalog.integer(row["count"], "count", 1, 2),
              "examined_at": availability.clock(row["examined_at"], "examined_at"),
              "usable_until": availability.clock(row["usable_until"], "usable_until")}
    if cooked["usable_until"] <= cooked["examined_at"]:
        raise ValueError("usable_until must follow examined_at")
    sides = ("left", "right", "both")
    if row["side"] not in sides:
        raise ValueError("side must be left, right or both")
    if (row["side"] == "both") != (cooked["count"] == 2):
        raise ValueError("A bilateral component must be recorded as one matched pair")
    cooked["side"] = row["side"]
    parts = row["interface"]
    required = ("crank", "socket") if kind == "adapter" else ("socket",)
    catalog.exact(parts, required)
    cooked["interface"] = {key: catalog.identifier(parts[key], key).casefold() for key in required}
    return cooked


def query(data):
    depots = catalog.words(data["depots"], "depots", 8)
    preferred = data.get("prefer_depot")
    if preferred is not None:
        preferred = catalog.identifier(preferred, "prefer_depot").casefold()
        if preferred not in depots:
            raise ValueError("The preferred pickup location must be an allowed depot")
    return {"crank": catalog.identifier(data["crank"], "crank").casefold(),
            "shoe_width_mm": catalog.integer(data["shoe_width_mm"], "shoe_width_mm", 55, 175),
            "force_class": catalog.integer(data["force_class"], "force_class", 1, 5),
            "depots": depots, "prefer_depot": preferred,
            "limit": catalog.integer(data.get("limit", 3), "limit", 1, 10)}


def exclude(item, request, span, as_of):
    if item["depot"] not in request["depots"]:
        return "unreachable_depot"
    if item["examined_at"] > as_of or as_of - item["examined_at"] > MAX_EXAM_AGE:
        return "stale_inspection"
    if item["usable_until"] < span.end:
        return "inspection_ends_before_return"
    if item["side"] != "both":
        return "matched_pair_required"
    if item["force_class"] < request["force_class"]:
        return "force_class"
    if item["kind"] == "adapter" and item["interface"]["crank"] != request["crank"]:
        return "wrong_crank"
    if item["kind"] != "adapter" and item["width_mm"] < request["shoe_width_mm"] + 5:
        return "insufficient_shoe_clearance"
    return None


def index_rows(candidates):
    pedals = []
    donors = {"adapter": {}, "strap": {}}
    for row in candidates:
        if row["kind"] == "pedal":
            pedals.append(row)
            continue
        key = row["depot"], row["interface"]["socket"]
        donors[row["kind"]].setdefault(key, []).append(row)
    return pedals, donors


def select_parts(pedal, donors, request):
    socket = pedal["interface"]["socket"]
    key = pedal["depot"], socket
    adapters = [None] if socket == request["crank"] else donors["adapter"].get(key, [])
    for strap in donors["strap"].get(key, []):
        width_gap = min(strap["width_mm"], pedal["width_mm"]) - request["shoe_width_mm"]
        if width_gap > 22:
            continue
        for adapter in adapters:
            if adapter and adapter["width_mm"] < pedal["width_mm"]:
                continue
            selected = [pedal, strap]
            if adapter:
                selected.append(adapter)
            yield selected, width_gap


def candidate(pedal, parts, gap, request):
    resources = [part["id"] for part in parts]
    weakest = min(part["quality"] for part in parts)
    borrowed_adapter = len(parts) > 2
    convenient = pedal["depot"] == request["prefer_depot"]
    score = weakest * 30 + 12 * convenient - 10 * borrowed_adapter - abs(9 - gap)
    evidence = {"depot": pedal["depot"], "clearance_mm": gap, "minimum_condition_grade": weakest,
                "adapter_required": borrowed_adapter, "socket": pedal["interface"]["socket"],
                "inspection_window_end": min(part["usable_until"] for part in parts)}
    expiry = min(part["examined_at"] + MAX_EXAM_AGE + 1 for part in parts)
    return shortlist.option("+".join(resources), resources, score, evidence, expiry=expiry)


def rank(rows, request, span, as_of):
    pedals, index = index_rows(rows)
    options = [candidate(pedal, parts, gap, request)
               for pedal in pedals for parts, gap in select_parts(pedal, index, request)]
    options.sort(key=lambda option: (-option["score"], len(option["resources"]), option["id"]))
    distinct = []
    used = set()
    for item in options:
        # Alternatives cannot all depend on the same scarce strap or adapter lot.
        if used.intersection(item["resources"]):
            continue
        distinct.append(item)
        used.update(item["resources"])
        if len(distinct) == request["limit"]:
            break
    return distinct


def interface_report(db, data):
    """List structural gaps in one depot before an adviser takes loan requests."""
    catalog.exact(data, ("depot", "crank"))
    depot = catalog.identifier(data["depot"], "depot").casefold()
    crank = catalog.identifier(data["crank"], "crank").casefold()
    active = catalog.current(db)
    pairs = [row for row in catalog.records(db, active["revision"]) if row["depot"] == depot and row["side"] == "both"]
    pedals, donors = index_rows(pairs)
    sockets = []
    for socket in sorted({pedal["interface"]["socket"] for pedal in pedals}):
        key = depot, socket
        adapters = [row["id"] for row in donors["adapter"].get(key, []) if row["interface"]["crank"] == crank]
        straps = [row["id"] for row in donors["strap"].get(key, [])]
        sockets.append({"socket": socket, "can_connect": socket == crank or bool(adapters),
                        "adapters": adapters, "straps": straps, "missing_strap": not straps})
    return active | {"depot": depot, "crank": crank, "sockets": sockets}


ACTIONS = {"inspect-depot-interfaces": interface_report}
