"""Contributors: Feki Aya (3BIS2); Ben Hamouda Fatma (3BIS2); Kebayer Takwa (3BIS2); Almia Nour (3BIS1); Tasnim Hsan (3BIS1)"""

try:
    from mcp.server.fastmcp import FastMCP
except ImportError:
    class FastMCP:
        """Lightweight fallback decorator shim when running outside the MCP venv."""
        def __init__(self, name: str):
            self.name = name

        def resource(self, uri: str):
            def decorator(fn):
                return fn
            return decorator

        def tool(self):
            def decorator(fn):
                return fn
            return decorator

        def prompt(self):
            def decorator(fn):
                return fn
            return decorator

        def run(self):
            print(
                f"[{self.name}] FastMCP Server initialized "
                "(install 'mcp' package for stdio/SSE transport)."
            )


mcp = FastMCP("TuniSovereign-MCP-Server")

GOVERNORATE_POLICIES = {
    "Kasserine": {
        "max_daily_quota": 4200.0,
        "critical_threshold": 35.0,
        "priority_tier": "Priority-A (Interior Aquifer)",
    },
    "Sidi_Bouzid": {
        "max_daily_quota": 4500.0,
        "critical_threshold": 33.0,
        "priority_tier": "Priority-A (Agricultural Basin)",
    },
    "Gafsa": {
        "max_daily_quota": 3800.0,
        "critical_threshold": 36.0,
        "priority_tier": "Priority-A (Mining & Oasis Basin)",
    },
    "Kairouan": {
        "max_daily_quota": 4400.0,
        "critical_threshold": 34.0,
        "priority_tier": "Priority-A (Central Plain)",
    },
    "Tozeur": {
        "max_daily_quota": 4000.0,
        "critical_threshold": 35.0,
        "priority_tier": "Priority-A (Southern Oasis / Solar)",
    },
    "Tunis": {
        "max_daily_quota": 5000.0,
        "critical_threshold": 30.0,
        "priority_tier": "Standard-Urban",
    },
}


@mcp.resource("tunisovereign://governorate/{governorate}/quota-policy")
def get_governorate_quota_policy(governorate: str) -> dict:
    """Expose quota rules and thresholds for one governorate."""
    return GOVERNORATE_POLICIES.get(
        governorate,
        {
            "max_daily_quota": 4000.0,
            "critical_threshold": 35.0,
            "priority_tier": "Standard",
        },
    )


@mcp.resource("tunisovereign://governorates")
def get_governorates_directory() -> dict:
    """Expose the complete directory of governorates and their quota policies."""
    return {
        "count": len(GOVERNORATE_POLICIES),
        "governorates": [
            {"name": name, **policy}
            for name, policy in sorted(GOVERNORATE_POLICIES.items())
        ],
    }


@mcp.tool()
def calculate_sovereign_quota_allocation(
    governorate: str,
    current_metric_value: float,
    ambient_temp_c: float = 31.0,
    requested_units: float = 1200.0,
) -> dict:
    """Calculate a deterministic resource allocation bounded by the daily quota."""
    policy = get_governorate_quota_policy(governorate)
    max_quota = policy["max_daily_quota"]
    critical_threshold = policy["critical_threshold"]

    stress_factor = (
        1.0
        + max(0.0, (critical_threshold - current_metric_value) / 100.0)
        + max(0.0, (ambient_temp_c - 28.0) / 100.0)
    )
    recommended_units = round(min(max_quota, requested_units * stress_factor), 2)

    return {
        "governorate": governorate,
        "priority_tier": policy["priority_tier"],
        "recommended_units": recommended_units,
        "max_daily_quota": max_quota,
        "within_quota": recommended_units <= max_quota,
        "utilization_ratio": round(recommended_units / max(1.0, max_quota), 4),
    }


@mcp.tool()
def validate_sovereign_quota_compliance(
    governorate: str,
    approved_units: float,
) -> dict:
    """Validate whether an approved allocation respects its governorate's daily quota."""
    if approved_units < 0:
        raise ValueError("approved_units must be greater than or equal to zero")

    policy = get_governorate_quota_policy(governorate)
    max_quota = policy["max_daily_quota"]
    compliant = approved_units <= max_quota
    excess_units = max(0.0, round(approved_units - max_quota, 2))

    return {
        "governorate": governorate,
        "approved_units": round(approved_units, 2),
        "max_daily_quota": max_quota,
        "is_compliant": compliant,
        "excess_units": excess_units,
        "status": "COMPLIANT" if compliant else "NON_COMPLIANT",
    }


@mcp.prompt()
def sovereign_auditor_system_prompt(track_name: str, governorate: str) -> str:
    """Return the standard system prompt for the TuniSovereign auditor agent."""
    return (
        f"You are the autonomous TuniSovereign-AI auditor for {track_name} in "
        f"{governorate}, Tunisia. Always verify telemetry anomalies via ML, "
        "check governorate quotas via MCP tools, and anchor privacy-preserving "
        "ZK commitments before authorizing physical actuation or fund release."
    )


if __name__ == "__main__":
    mcp.run()
