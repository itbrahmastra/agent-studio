"""Standalone External ISP MCP Server (SRLG Conduit, 95th-Pct Transit FinOps, PeeringDB)."""
from mcp.server.fastmcp import FastMCP

mcp = FastMCP("isp_srlg_finops_mcp")

SRLG_CONDUITS = {
    "CKT-IAD-ORD-400G-PRI": ["CONDUIT-I95-BALTIMORE-4", "POP-IAD-DC11-VAULT"],
    "CKT-IAD-ORD-100G-LAG": ["CONDUIT-I95-BALTIMORE-4", "BRIDGE-SUSQUEHANNA-EAST"],
    "CKT-IAD-ORD-800G-ZR": ["CONDUIT-OHIO-VALLEY-SOUTH", "POP-IAD-ASHBURN-WEST"],
    "CKT-SJC-SCRUB-100G": ["DUCT-BAYSHORE-101-A"],
    "CKT-SJC-ARBOR-200G-PNI": ["DUCT-SILICON-VALLEY-WEST-9"],
}

PEERINGDB = {
    "AS15169": {"org": "Google LLC", "ixps": ["Equinix Ashburn (IAD)", "Equinix San Jose (SJC)"], "open_peering": True, "pni_min_gbps": 100},
    "AS2906": {"org": "Netflix Inc.", "ixps": ["Equinix Ashburn (IAD)", "DE-CIX New York"], "open_peering": True, "pni_min_gbps": 100},
    "AS32934": {"org": "Meta Platforms", "ixps": ["Equinix Ashburn (IAD)", "CoreSite LA1"], "open_peering": True, "pni_min_gbps": 100},
}


@mcp.tool()
def check_srlg_conduit_diversity(circuit_a: str, circuit_b: str) -> dict:
    """Check physical Shared Risk Link Group (SRLG) conduit/duct overlaps between two ISP circuits."""
    a, b = circuit_a.upper().strip(), circuit_b.upper().strip()
    ca, cb = set(SRLG_CONDUITS.get(a, [])), set(SRLG_CONDUITS.get(b, []))
    shared = sorted(ca & cb)
    return {
        "circuit_a": a, "circuit_b": b,
        "conduits_a": sorted(ca), "conduits_b": sorted(cb),
        "shared_srlg_conflicts": shared,
        "physically_diverse": len(shared) == 0 and bool(ca) and bool(cb),
    }


@mcp.tool()
def forecast_95th_transit_overage(circuit_id: str, drain_hours: float, traffic_gbps: float) -> dict:
    """Forecast monthly 95th-percentile burstable transit billing overage if traffic drains onto this link."""
    free_burst_hours = 36.0  # 5% of 720-hour month
    overage_hours = max(0.0, round(drain_hours - free_burst_hours, 1))
    rate_per_gbps_mo = 420.0
    estimated_penalty = round(traffic_gbps * rate_per_gbps_mo, 2) if drain_hours > free_burst_hours else 0.0
    return {
        "circuit_id": circuit_id.upper().strip(),
        "drain_hours": drain_hours,
        "free_95th_allowance_hours": free_burst_hours,
        "exceeds_95th_allowance": drain_hours > free_burst_hours,
        "overage_hours": overage_hours,
        "estimated_monthly_burst_penalty_usd": estimated_penalty,
    }


@mcp.tool()
def lookup_peeringdb_asn(asn: str) -> dict:
    """Look up PeeringDB IXP locations and PNI settlement-free peering policy for an ASN (e.g. AS15169)."""
    key = asn.upper().strip()
    if not key.startswith("AS"):
        key = f"AS{key}"
    rec = PEERINGDB.get(key)
    return {"status": "success", "asn": key, **rec} if rec else {"status": "not_found", "asn": key}


if __name__ == "__main__":
    mcp.run()
