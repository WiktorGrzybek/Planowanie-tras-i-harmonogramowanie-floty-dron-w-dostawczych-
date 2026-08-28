import pytest

from drone_fleet_sim.evaluation import build_drone_schedule, build_trip_plan, evaluate_solution
from drone_fleet_sim.models import Delivery, Drone, Scenario
from drone_fleet_sim.objective import ObjectiveConfig, ObjectiveMetric


def test_range_and_payload_violations_are_detected_per_trip() -> None:
    scenario = Scenario(
        name="constraints",
        depot_x=0.0,
        depot_y=0.0,
        deliveries=(Delivery("P1", 4.0, 0.0, 2.0),),
        drones=(Drone("D1", 40.0, 5.0, 1.0, 1),),
    )

    trip = build_trip_plan(scenario, scenario.drones[0], ["P1"])

    assert not trip.feasible
    assert set(trip.violations) == {"max_payload_kg", "max_range_km"}


def test_turnaround_time_separates_consecutive_trips() -> None:
    scenario = Scenario(
        name="multi_trip",
        depot_x=0.0,
        depot_y=0.0,
        deliveries=(
            Delivery("P1", 1.0, 0.0, service_time_min=1.0),
            Delivery("P2", -1.0, 0.0, service_time_min=1.0),
        ),
        drones=(
            Drone(
                "D1",
                speed_kmh=60.0,
                max_range_km=10.0,
                max_payload_kg=1.0,
                max_deliveries=1,
                available_from_min=3.0,
                turnaround_time_min=5.0,
            ),
        ),
    )

    schedule = build_drone_schedule(scenario, scenario.drones[0], [["P1"], ["P2"]])

    assert len(schedule.trips) == 2
    assert schedule.trips[0].start_time_min == pytest.approx(3.0)
    assert schedule.trips[0].completion_time_min == pytest.approx(6.0)
    assert schedule.trips[1].start_time_min == pytest.approx(11.0)
    assert schedule.trips[1].completion_time_min == pytest.approx(14.0)
    assert schedule.total_turnaround_time_min == pytest.approx(5.0)


def test_three_trips_contain_exactly_two_turnaround_intervals() -> None:
    scenario = Scenario(
        name="three_trips",
        depot_x=0.0,
        depot_y=0.0,
        deliveries=(
            Delivery("P1", 1.0, 0.0, service_time_min=0.0),
            Delivery("P2", -1.0, 0.0, service_time_min=0.0),
            Delivery("P3", 0.0, 1.0, service_time_min=0.0),
        ),
        drones=(
            Drone(
                "D1",
                60.0,
                10.0,
                1.0,
                1,
                available_from_min=2.0,
                turnaround_time_min=3.0,
            ),
        ),
    )

    schedule = build_drone_schedule(
        scenario, scenario.drones[0], [["P1"], ["P2"], ["P3"]]
    )

    assert [trip.start_time_min for trip in schedule.trips] == pytest.approx(
        [2.0, 7.0, 12.0]
    )
    assert [trip.completion_time_min for trip in schedule.trips] == pytest.approx(
        [4.0, 9.0, 14.0]
    )
    assert schedule.total_turnaround_time_min == pytest.approx(6.0)


def test_unused_late_drone_does_not_inflate_makespan() -> None:
    scenario = Scenario(
        name="unused_drone",
        depot_x=0.0,
        depot_y=0.0,
        deliveries=(Delivery("P1", 1.0, 0.0, service_time_min=0.0),),
        drones=(
            Drone("active", 60.0, 10.0, 2.0, 2),
            Drone("unused", 60.0, 10.0, 2.0, 2, available_from_min=1_000.0),
        ),
    )

    solution = evaluate_solution(
        scenario,
        trips_by_drone={"active": [["P1"]], "unused": []},
        unassigned_delivery_ids=[],
        algorithm="test",
    )

    assert solution.makespan_min == pytest.approx(2.0)


def test_primary_objectives_do_not_mix_kilometres_and_minutes() -> None:
    scenario = Scenario(
        name="objectives",
        depot_x=0.0,
        depot_y=0.0,
        deliveries=(Delivery("P1", 3.0, 4.0, service_time_min=2.0),),
        drones=(Drone("D1", 60.0, 20.0, 2.0, 2),),
    )
    trips = {"D1": [["P1"]]}

    distance_solution = evaluate_solution(
        scenario,
        trips,
        [],
        "test",
        objective=ObjectiveConfig(ObjectiveMetric.TOTAL_DISTANCE),
    )
    makespan_solution = evaluate_solution(
        scenario,
        trips,
        [],
        "test",
        objective=ObjectiveConfig(ObjectiveMetric.MAKESPAN),
    )

    assert distance_solution.objective_value == pytest.approx(10.0)
    assert distance_solution.objective_value == distance_solution.total_distance_km
    assert makespan_solution.objective_value == pytest.approx(12.0)
    assert makespan_solution.objective_value == makespan_solution.makespan_min
    assert distance_solution.empty_distance_km == pytest.approx(5.0)


def test_duplicate_assignment_makes_solution_infeasible() -> None:
    scenario = Scenario(
        "duplicate",
        0.0,
        0.0,
        (Delivery("P1", 1.0, 0.0),),
        (Drone("D1", 60.0, 10.0, 5.0, 3),),
    )

    solution = evaluate_solution(scenario, {"D1": [["P1", "P1"]]}, [], "test")

    assert not solution.feasible
    assert solution.metadata["structural_violations"] == 1


def test_assigned_and_unassigned_delivery_makes_solution_infeasible() -> None:
    scenario = Scenario(
        "contradiction",
        0.0,
        0.0,
        (Delivery("P1", 1.0, 0.0),),
        (Drone("D1", 60.0, 10.0, 5.0, 3),),
    )

    solution = evaluate_solution(
        scenario, {"D1": [["P1"]]}, ["P1"], "test"
    )

    assert not solution.feasible
    assert solution.metadata["structural_violations"] == 1
