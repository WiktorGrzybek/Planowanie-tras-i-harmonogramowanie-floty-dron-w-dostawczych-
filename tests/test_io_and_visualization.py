from drone_fleet_sim.evaluation import evaluate_solution
from drone_fleet_sim.models import Delivery, Drone, Scenario
from drone_fleet_sim.reporting import save_comparison_csv, save_solution_json
from drone_fleet_sim.scenario_io import load_scenario, save_scenario
from drone_fleet_sim.visualization import plot_schedule_timeline


def scenario_with_two_trips() -> Scenario:
    return Scenario(
        name="io_visualization",
        depot_x=0.0,
        depot_y=0.0,
        deliveries=(
            Delivery("P1", 1.0, 0.0),
            Delivery("P2", -1.0, 0.0),
        ),
        drones=(
            Drone(
                "D1",
                60.0,
                10.0,
                1.0,
                1,
                turnaround_time_min=7.5,
            ),
        ),
    )


def test_json_roundtrip_preserves_turnaround_and_uses_lf(tmp_path) -> None:
    scenario = scenario_with_two_trips()
    path = tmp_path / "scenario.json"

    save_scenario(scenario, path)
    loaded = load_scenario(path)

    assert loaded == scenario
    assert loaded.drones[0].turnaround_time_min == 7.5
    assert b"\r\n" not in path.read_bytes()


def test_reports_use_stable_lf(tmp_path) -> None:
    scenario = scenario_with_two_trips()
    solution = evaluate_solution(
        scenario, {"D1": [["P1"], ["P2"]]}, [], "test"
    )
    json_path = tmp_path / "solution.json"
    csv_path = tmp_path / "comparison.csv"

    save_solution_json(solution, json_path)
    save_comparison_csv([solution], csv_path)

    assert b"\r\n" not in json_path.read_bytes()
    assert b"\r\n" not in csv_path.read_bytes()


def test_schedule_timeline_creates_nonempty_png(tmp_path) -> None:
    scenario = scenario_with_two_trips()
    solution = evaluate_solution(
        scenario, {"D1": [["P1"], ["P2"]]}, [], "test"
    )
    output = tmp_path / "schedule.png"

    plot_schedule_timeline(scenario, solution, output)

    assert output.exists()
    assert output.stat().st_size > 1_000
