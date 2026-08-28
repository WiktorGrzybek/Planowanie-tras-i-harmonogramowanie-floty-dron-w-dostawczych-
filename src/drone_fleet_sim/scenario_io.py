from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from .models import Delivery, Drone, Scenario


def scenario_from_dict(data: dict[str, Any]) -> Scenario:
    depot = data["depot"]
    deliveries = tuple(Delivery(**item) for item in data.get("deliveries", []))
    drones = tuple(Drone(**item) for item in data["drones"])
    return Scenario(
        name=data["name"],
        depot_x=float(depot["x"]),
        depot_y=float(depot["y"]),
        deliveries=deliveries,
        drones=drones,
        metadata=dict(data.get("metadata", {})),
    )


def scenario_to_dict(scenario: Scenario) -> dict[str, Any]:
    return {
        "name": scenario.name,
        "depot": {"x": scenario.depot_x, "y": scenario.depot_y},
        "deliveries": [
            {
                "id": delivery.id,
                "x": delivery.x,
                "y": delivery.y,
                "demand_kg": delivery.demand_kg,
                "service_time_min": delivery.service_time_min,
                "priority": delivery.priority,
            }
            for delivery in scenario.deliveries
        ],
        "drones": [
            {
                "id": drone.id,
                "speed_kmh": drone.speed_kmh,
                "max_range_km": drone.max_range_km,
                "max_payload_kg": drone.max_payload_kg,
                "max_deliveries": drone.max_deliveries,
                "available_from_min": drone.available_from_min,
                "turnaround_time_min": drone.turnaround_time_min,
            }
            for drone in scenario.drones
        ],
        "metadata": scenario.metadata,
    }


def load_scenario(path: str | Path) -> Scenario:
    with Path(path).open("r", encoding="utf-8") as handle:
        return scenario_from_dict(json.load(handle))


def save_scenario(scenario: Scenario, path: str | Path) -> None:
    output = Path(path)
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("w", encoding="utf-8", newline="\n") as handle:
        json.dump(scenario_to_dict(scenario), handle, ensure_ascii=False, indent=2)
        handle.write("\n")
