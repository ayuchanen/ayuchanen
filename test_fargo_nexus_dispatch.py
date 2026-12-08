from __future__ import annotations

from pathlib import Path
from typing import Any
import pytest

from fargo_nexus_golden_gate import (
    AgentMesh,
    FargoNexusTelemetry,
    GoldenGateRecord,
    Milestone,
    TargetEnvironment,
)


def make_record(
    status: str = "VERIFIED_LOCK",
    afce_score: float | None = 0.88,
    companions: list[str] | None = None,
) -> GoldenGateRecord:
  return GoldenGateRecord(
      record_id="GG-27.3-B3-20261130",
      target_environment=TargetEnvironment(
          os="macOS Golden Gate",
          version="27.3 Beta 3",
          build="26C5056a",
          release_date="2026-11-30",
          next_milestone=Milestone(
              milestone_type="Release Candidate (RC)",
              date="2026-12-07",
          ),
      ),
      agent_mesh=AgentMesh(
          primary="Gemy",
          companions=["Bea", "Siri"] if companions is None else companions,
      ),
      fargo_nexus_telemetry=FargoNexusTelemetry(
          pipeline_stage="Phase3_Threshold_Verified"
          if status == "VERIFIED_LOCK"
          else "Phase2_Review_Required",
          afce_threshold=0.75,
          last_afce_score=afce_score,
          integrity_status=status,
      ),
  )


def test_export_to_ayunexus_audit_writes_and_deduplicates(tmp_path: Path) -> None:
  record = make_record(status="VERIFIED_LOCK", afce_score=0.912345)
  checksums_file = tmp_path / "Local_Vault_checksums.txt"

  first_line = record.export_to_ayunexus_audit(checksums_file)
  second_line = record.export_to_ayunexus_audit(checksums_file)

  assert checksums_file.exists()
  lines = checksums_file.read_text(encoding="utf-8").splitlines()
  assert len(lines) == 1
  assert first_line == second_line
  assert lines[0].startswith(f"{record.sha256_digest()}  ")
  assert "status=VERIFIED_LOCK" in lines[0]
  assert "afce=0.912345" in lines[0]


@pytest.mark.parametrize("bad_status", ["PENDING_AUDIT", "QUARANTINED"])
def test_export_to_ayunexus_audit_rejects_non_verified_status(
    tmp_path: Path, bad_status: str
) -> None:
  record = make_record(status=bad_status, afce_score=0.41)
  checksums_file = tmp_path / "Local_Vault_checksums.txt"

  with pytest.raises(RuntimeError, match="Cannot export checksum"):
    record.export_to_ayunexus_audit(checksums_file)

  assert not checksums_file.exists()


def test_dispatch_to_bea_and_siri_default_handler(tmp_path: Path) -> None:
  record = make_record(status="VERIFIED_LOCK", afce_score=0.86)
  checksums_file = tmp_path / "Local_Vault_checksums.txt"

  result = record.dispatch_to_bea_and_siri(checksums_path=checksums_file)

  assert result["record_id"] == "GG-27.3-B3-20261130"
  assert result["integrity_status"] == "VERIFIED_LOCK"
  assert result["audit_file"] == str(checksums_file)
  assert checksums_file.exists()

  assert result["deliveries"]["Bea"]["delivered"] is True
  assert result["deliveries"]["Bea"]["channel"] == "bridge://bea/fargo-nexus"
  assert result["deliveries"]["Siri"]["delivered"] is True
  assert result["deliveries"]["Siri"]["channel"] == "bridge://siri/fargo-nexus"


def test_dispatch_to_bea_and_siri_custom_handler_receives_packet(
    tmp_path: Path,
) -> None:
  record = make_record(status="VERIFIED_LOCK", afce_score=0.89)
  checksums_file = tmp_path / "Local_Vault_checksums.txt"
  received_packets: list[tuple[str, dict[str, Any]]] = []

  def custom_handler(companion: str, packet: dict[str, Any]) -> str:
    received_packets.append((companion, packet))
    return f"acked_by_{companion}"

  result = record.dispatch_to_bea_and_siri(
      checksums_path=checksums_file,
      custom_handler=custom_handler,
  )

  assert [c for c, _ in received_packets] == ["Bea", "Siri"]
  for companion, packet in received_packets:
    assert packet["target_companion"] == companion
    assert packet["primary_agent"] == "Gemy"
    assert packet["sha256"] == record.sha256_digest()
    assert packet["record"]["record_id"] == "GG-27.3-B3-20261130"

  assert result["deliveries"]["Bea"]["handler_result"] == "acked_by_Bea"
  assert result["deliveries"]["Siri"]["handler_result"] == "acked_by_Siri"


def test_dispatch_to_bea_and_siri_blocks_quarantined_record(
    tmp_path: Path,
) -> None:
  record = make_record(status="QUARANTINED", afce_score=0.32)
  checksums_file = tmp_path / "Local_Vault_checksums.txt"

  with pytest.raises(RuntimeError, match="Cannot export checksum"):
    record.dispatch_to_bea_and_siri(checksums_path=checksums_file)

  assert not checksums_file.exists()
