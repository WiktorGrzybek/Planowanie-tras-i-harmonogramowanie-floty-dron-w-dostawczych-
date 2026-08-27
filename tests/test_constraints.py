from drone_fleet_sim.evaluation import build_route_plan
from drone_fleet_sim.models import Delivery, Drone, Scenario


def test_range_and_payload_violations_are_detected() -> None:
    scenario = Scenario(
        name="constraints",
        depot_x=0.0,
        depot_y=0.0,
        deliveries=(Delivery("P1", 4.0, 0.0, 2.0),),
        drones=(Drone("D1", 40.0, 5.0, 1.0, 1),),
    )
    route = build_route_plan(scenario, scenario.drones[0], ["P1"])
    assert not route.feasible
    assert set(route.violations) == {"max_payload_kg", "max_range_km"}
