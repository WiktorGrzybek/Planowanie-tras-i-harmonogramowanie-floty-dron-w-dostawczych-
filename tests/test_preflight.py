from dataclasses import replace

from drone_fleet_sim.configuration import load_experiment_protocol
from drone_fleet_sim.generation import generate_benchmark
from drone_fleet_sim.integrity import sha256_file
from drone_fleet_sim.preflight import run_preflight


def test_preflight_runs_diagnostic_flow_without_modifying_benchmark(tmp_path) -> None:
    base = load_experiment_protocol("config/experiment.json")
    protocol = replace(
        base,
        sizes=(10,),
        tuning_replicas=1,
        test_replicas=1,
        ga_repetitions=2,
    )
    scenarios = tmp_path / "scenarios"
    output = tmp_path / "preflight"
    generate_benchmark(protocol, scenarios)
    manifest_before = sha256_file(scenarios / "manifest.json")

    report = run_preflight(
        protocol=protocol,
        scenarios=scenarios,
        output=output,
    )

    assert report["diagnostic_only"] is True
    assert report["is_final_result"] is False
    assert report["data_split"] == "tuning"
    assert report["first_run"]["expected_rows"] == 6
    assert report["resume_check"]["passed"] is True
    assert report["analysis_status"] == "diagnostic_incomplete"
    assert sha256_file(scenarios / "manifest.json") == manifest_before
    assert (output / "preflight_report.json").exists()
    assert (output / "analysis" / "analysis_report.md").exists()
    assert (output / "analysis" / "feasibility_rates.png").exists()
