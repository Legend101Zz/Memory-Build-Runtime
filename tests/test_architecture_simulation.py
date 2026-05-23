from __future__ import annotations

from pathlib import Path

from mbr.testing.architecture_simulation import SimulationConfig, run_simulation


def test_run_simulation_offline(tmp_path: Path) -> None:
    output = tmp_path / "sim.json"
    report = run_simulation(
        SimulationConfig(
            root=tmp_path / ".memory-sim",
            output=output,
            stress_events=20,
            stress_artifacts=3,
        )
    )
    assert report.scenario_a["event_count"] == 7
    assert "packet_current" in report.scenario_a
    assert report.scenario_b["first_active_count"] >= 0
    assert "deterministic_except_manifest" in report.scenario_c
    assert report.scenario_d["event_count"] == 20
    assert output.exists()
    assert output.stat().st_size > 0
