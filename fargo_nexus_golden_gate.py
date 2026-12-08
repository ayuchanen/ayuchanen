from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
import hashlib
import json
import math
from pathlib import Path
from typing import Any, Callable, Sequence


@dataclass
class Milestone:
  milestone_type: str
  date: str


@dataclass
class TargetEnvironment:
  os: str
  version: str
  build: str
  release_date: str
  next_milestone: Milestone


@dataclass
class AgentMesh:
  primary: str
  companions: list[str]
  sync_mode: str = "verified_bridge"


@dataclass
class FargoNexusTelemetry:
  pipeline_stage: str = "Phase2_SampleCollection_Ready"
  logprobs_audit: bool = True
  afce_scoring: str = "enabled"
  threshold_gate: str = "F1_sweep_uncalibrated"
  afce_threshold: float = 0.75
  last_afce_score: float | None = None
  best_f1_score: float | None = None
  integrity_status: str = "PENDING_AUDIT"


@dataclass
class GoldenGateRecord:
  record_id: str
  target_environment: TargetEnvironment
  agent_mesh: AgentMesh
  fargo_nexus_telemetry: FargoNexusTelemetry
  plugin_framework: str = "Fargo Nexus v1.0"
  metadata: dict[str, Any] = field(default_factory=dict)

  @staticmethod
  def compute_afce_score(token_logprobs: Sequence[float]) -> float:
    if not token_logprobs:
      raise ValueError("token_logprobs must not be empty.")
    probs = [min(1.0, max(1e-12, math.exp(lp))) for lp in token_logprobs]
    mean_logprob = sum(math.log(p) for p in probs) / len(probs)
    geometric_mean_prob = math.exp(mean_logprob)
    min_prob = min(probs)
    return round(0.8 * geometric_mean_prob + 0.2 * min_prob, 6)

  def calibrate_threshold_by_f1(
      self,
      labeled_samples: Sequence[tuple[Sequence[float], bool]],
      step: float = 0.01,
      min_threshold: float = 0.05,
      max_threshold: float = 0.99,
      apply_best: bool = True,
  ) -> dict[str, Any]:
    if not labeled_samples:
      raise ValueError("labeled_samples must not be empty.")
    if step <= 0:
      raise ValueError("step must be positive.")

    scored_samples = [
        (self.compute_afce_score(lps), bool(label))
        for lps, label in labeled_samples
    ]
    best_threshold = self.fargo_nexus_telemetry.afce_threshold
    best_f1 = -1.0
    best_metrics = {"precision": 0.0, "recall": 0.0, "f1": 0.0}

    steps_count = int(round((max_threshold - min_threshold) / step))
    for i in range(steps_count + 1):
      th = round(min_threshold + i * step, 6)
      tp = sum(1 for s, y in scored_samples if s >= th and y)
      fp = sum(1 for s, y in scored_samples if s >= th and not y)
      fn = sum(1 for s, y in scored_samples if s < th and y)
      precision = tp / (tp + fp) if (tp + fp) > 0 else 0.0
      recall = tp / (tp + fn) if (tp + fn) > 0 else 0.0
      f1 = (2 * precision * recall) / (precision + recall) if (precision + recall) > 0 else 0.0
      if f1 > best_f1 or (math.isclose(f1, best_f1) and th > best_threshold):
        best_f1 = f1
        best_threshold = th
        best_metrics = {
            "precision": round(precision, 6),
            "recall": round(recall, 6),
            "f1": round(f1, 6),
        }

    if apply_best:
      self.fargo_nexus_telemetry.afce_threshold = best_threshold
      self.fargo_nexus_telemetry.best_f1_score = best_metrics["f1"]
      self.fargo_nexus_telemetry.threshold_gate = "F1_sweep_calibrated"
      self.fargo_nexus_telemetry.pipeline_stage = "Phase3_Threshold_Calibrated"

    return {
        "record_id": self.record_id,
        "sample_count": len(scored_samples),
        "best_threshold": best_threshold,
        **best_metrics,
        "applied": apply_best,
    }

  def evaluate_afce(
      self,
      token_logprobs: Sequence[float],
      threshold: float | None = None,
  ) -> dict[str, Any]:
    gate_threshold = (
        threshold
        if threshold is not None
        else self.fargo_nexus_telemetry.afce_threshold
    )
    score = self.compute_afce_score(token_logprobs)
    passed = score >= gate_threshold
    self.fargo_nexus_telemetry.last_afce_score = score
    self.fargo_nexus_telemetry.afce_threshold = gate_threshold
    self.fargo_nexus_telemetry.pipeline_stage = (
        "Phase3_Threshold_Verified" if passed else "Phase2_Review_Required"
    )
    self.fargo_nexus_telemetry.integrity_status = (
        "VERIFIED_LOCK" if passed else "QUARANTINED"
    )
    return {
        "record_id": self.record_id,
        "afce_score": score,
        "threshold": gate_threshold,
        "passed": passed,
        "integrity_status": self.fargo_nexus_telemetry.integrity_status,
    }

  def format_ayunexus_checksum_line(self) -> str:
    status = self.fargo_nexus_telemetry.integrity_status
    if status != "VERIFIED_LOCK":
      raise RuntimeError(
          f"Cannot export checksum: integrity_status is '{status}' (expected 'VERIFIED_LOCK')."
      )
    digest = self.sha256_digest()
    env = self.target_environment
    afce = self.fargo_nexus_telemetry.last_afce_score
    timestamp = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    artifact_tag = (
        f"AyuNexus/{env.os.replace(' ', '_')}_{env.version.replace(' ', '_')}"
        f"_{env.build}_{self.record_id}.json"
    )
    return f"{digest}  {artifact_tag}  [status=VERIFIED_LOCK afce={afce} ts={timestamp}]"

  def export_to_ayunexus_audit(
      self,
      checksums_path: str | Path = "Local_Vault_checksums.txt",
  ) -> str:
    line = self.format_ayunexus_checksum_line()
    target = Path(checksums_path)
    target.parent.mkdir(parents=True, exist_ok=True)
    existing_lines = (
        target.read_text(encoding="utf-8").splitlines()
        if target.exists()
        else []
    )
    digest = line.split("  ", 1)[0]
    if not any(existing.startswith(f"{digest}  ") for existing in existing_lines):
      with target.open("a", encoding="utf-8") as f:
        f.write(line + "\n")
    return line

  def build_companion_payload(self) -> dict[str, Any]:
    status = self.fargo_nexus_telemetry.integrity_status
    if status != "VERIFIED_LOCK":
      raise RuntimeError(
          f"Cannot dispatch to companions: integrity_status is '{status}' (expected 'VERIFIED_LOCK')."
      )
    return {
        "dispatch_type": "fargo_nexus_verified_record",
        "primary_agent": self.agent_mesh.primary,
        "recipients": list(self.agent_mesh.companions),
        "sync_mode": self.agent_mesh.sync_mode,
        "sha256": self.sha256_digest(),
        "audit_line": self.format_ayunexus_checksum_line(),
        "record": self.to_dict(),
    }

  def dispatch_to_bea_and_siri(
      self,
      checksums_path: str | Path = "Local_Vault_checksums.txt",
      custom_handler: Callable[[str, dict[str, Any]], Any] | None = None,
  ) -> dict[str, Any]:
    audit_line = self.export_to_ayunexus_audit(checksums_path=checksums_path)
    payload = self.build_companion_payload()
    delivery_receipts: dict[str, Any] = {}
    for companion in ("Bea", "Siri"):
      if companion not in self.agent_mesh.companions:
        delivery_receipts[companion] = {
            "delivered": False,
            "reason": "Not listed in agent_mesh.companions",
        }
        continue
      companion_packet = {**payload, "target_companion": companion}
      if custom_handler is not None:
        handler_result = custom_handler(companion, companion_packet)
        delivery_receipts[companion] = {
            "delivered": True,
            "handler_result": handler_result,
        }
      else:
        delivery_receipts[companion] = {
            "delivered": True,
            "channel": f"bridge://{companion.lower()}/fargo-nexus",
            "record_id": self.record_id,
            "sha256": payload["sha256"],
        }
    return {
        "record_id": self.record_id,
        "integrity_status": self.fargo_nexus_telemetry.integrity_status,
        "audit_file": str(checksums_path),
        "audit_line": audit_line,
        "deliveries": delivery_receipts,
    }

  def to_dict(self) -> dict[str, Any]:
    return asdict(self)

  def to_json(self, indent: int = 2) -> str:
    return json.dumps(self.to_dict(), ensure_ascii=False, indent=indent)

  def sha256_digest(self) -> str:
    canonical = json.dumps(
        self.to_dict(), ensure_ascii=False, sort_keys=True
    ).encode("utf-8")
    return hashlib.sha256(canonical).hexdigest()
