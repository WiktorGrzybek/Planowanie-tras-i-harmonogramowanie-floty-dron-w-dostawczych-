import http.client
import json
import threading
from pathlib import Path

import pytest

from drone_fleet_sim.algorithms import solve_genetic, solve_nearest_neighbor
from drone_fleet_sim.gui import DEMO_GA, make_server, plan
from drone_fleet_sim.objective import ObjectiveConfig
from drone_fleet_sim.scenario_io import scenario_from_dict


EXAMPLES = Path(__file__).resolve().parents[1] / "data" / "scenarios"


@pytest.mark.parametrize(("objective", "expected"), [
    ("makespan", [(3, 42.65, 27.29), (3, 40.14, 22.86)]),
    ("total_distance", [(2, 37.65, 36.73), (2, 37.65, 33.11)]),
])
def test_gui_reproduces_eight_delivery_example_from_thesis(objective, expected):
    scenario = json.loads((EXAMPLES / "small.json").read_text(encoding="utf-8"))
    plans = plan({"scenario": scenario, "algorithm": "both", "objective": objective, "seed": 42})
    assert [p["algorithm"] for p in plans["solutions"]] == ["nearest_neighbor", "genetic"]
    for result, metrics in zip(plans["solutions"], expected, strict=True):
        assert result["feasible"]
        assert (
            result["trip_count"],
            round(result["total_distance_km"], 2),
            round(result["makespan_min"], 2),
        ) == metrics


@pytest.fixture
def payload():
    scenario = json.loads((EXAMPLES / "small.json").read_text(encoding="utf-8"))
    scenario["deliveries"] = scenario["deliveries"][:3]
    return {"scenario": scenario, "algorithm": "both", "objective": "makespan", "seed": 42}


@pytest.mark.parametrize("metric", ["makespan", "total_distance"])
def test_gui_matches_solver_outputs(payload, metric):
    payload["objective"] = metric
    scenario = scenario_from_dict(payload["scenario"])
    obj = ObjectiveConfig(metric=metric)
    expected = [solve_nearest_neighbor(scenario, obj), solve_genetic(scenario, DEMO_GA, obj).solution]
    for row, solution in zip(plan(payload)["solutions"], expected, strict=True):
        assert row["runtime_s"] >= 0
        assert row["schedules"] == solution.to_dict()["schedules"]
        assert row["objective_value"] == solution.objective_value
        assert row["feasible"] and not row["unassigned_delivery_ids"]


def test_gui_reports_unreachable_delivery(payload):
    payload["scenario"]["deliveries"][0]["demand_kg"] = 100
    for solution in plan(payload)["solutions"]:
        assert not solution["feasible"]
        assert solution["unassigned_delivery_ids"] == ("P01",)
        assert "udźwig każdego drona" in solution["unassigned_reasons"]["P01"]


def test_gui_checks_range_including_return(payload):
    payload["scenario"]["deliveries"][0].update(x=14, y=0)
    for row in plan(payload)["solutions"]:
        assert "powrotem do magazynu" in row["unassigned_reasons"]["P01"]


def test_gui_requires_both_limits_on_same_drone(payload):
    # D1 i D2 mają wystarczający zasięg, ale za mały udźwig. D3 odwrotnie.
    payload["scenario"]["deliveries"][0].update(x=11, y=0, demand_kg=4)
    payload["scenario"]["drones"][2]["max_payload_kg"] = 5
    for row in plan(payload)["solutions"]:
        assert "jednocześnie" in row["unassigned_reasons"]["P01"]


@pytest.mark.parametrize(("field", "value"), [("seed", -1), ("seed", True), ("objective", "???"),
                                              ("algorithm", "???"), ("scenario", {})])
def test_gui_rejects_bad_request(payload, field, value):
    with pytest.raises(ValueError):
        plan({**payload, field: value})


def test_gui_checks_scenario_directory_before_showing_an_invalid_example(payload, tmp_path):
    scenario = payload["scenario"]
    scenario["deliveries"] = [
        {**scenario["deliveries"][0], "id": str(i)} for i in range(31)
    ]
    (tmp_path / "duzy.json").write_text(json.dumps(scenario), encoding="utf-8")
    with pytest.raises(ValueError, match=r"duzy.json.*30 dostaw"):
        make_server(tmp_path)


def test_gui_accepts_unicode_example_name_and_windows_bom(payload, tmp_path):
    (tmp_path / "Mała mapa.json").write_text(json.dumps(payload["scenario"]), encoding="utf-8-sig")
    with make_server(tmp_path) as server:
        thread = threading.Thread(target=server.handle_request)
        thread.start()
        connection = http.client.HTTPConnection(*server.server_address, timeout=5)
        try:
            connection.request("GET", "/api/scenarios/Ma%C5%82a%20mapa")
            response = connection.getresponse()
            assert response.status == 200
            assert json.loads(response.read())["name"] == payload["scenario"]["name"]
        finally:
            connection.close()
            thread.join(timeout=5)


def test_local_gui_http_flow(payload):
    with make_server(EXAMPLES) as server:
        thread = threading.Thread(target=server.serve_forever)
        thread.start()
        try:
            connection = http.client.HTTPConnection(*server.server_address, timeout=5)

            def request(method, path, body=None, headers=None):
                connection.request(method, path, body, headers or {})
                response = connection.getresponse()
                return response.status, response.read()

            for path in ("/", "/app.js", "/style.css"):
                status, body = request("GET", path)
                assert status == 200 and body
            status, body = request("GET", "/api/scenarios")
            assert status == 200
            scenario_id = json.loads(body)["default_id"]
            status, body = request("GET", f"/api/scenarios/{scenario_id}")
            assert status == 200 and json.loads(body)["deliveries"]
            headers = {"Content-Type": "application/json"}
            status, body = request("POST", "/api/validate-scenario", json.dumps(payload), headers)
            assert status == 200 and json.loads(body)["scenario"]["deliveries"] == payload["scenario"]["deliveries"]
            assert request("POST", "/api/validate-scenario", '{"scenario":{}}', headers)[0] == 400
            status, body = request("POST", "/api/plan", json.dumps(payload), headers)
            assert status == 200
            assert len(json.loads(body)["solutions"]) == 2
            assert request("POST", "/api/plan", "{}", {**headers, "Origin": "https://example.com"})[0] == 403
            assert request("POST", "/api/plan", "{", headers)[0] == 400
            assert request("GET", "/api/scenarios/missing")[0] == 404
            connection.close()
        finally:
            server.shutdown()
            thread.join()
