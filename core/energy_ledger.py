"""Pure-integer Thermodynamic Energy Ledger (delta == 0 forever). # [ALIFE-T013]"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass
class EnergyAuditResult:
    tick: int
    expected: int
    actual: int
    delta: int
    trimmed_amount: int = 0


class EnergyLedger:
    """Tracks E_cur == E_init + E_spawn - E_bmr - E_digest - E_evap using pure ints. # [ALIFE-T013]"""

    def __init__(self) -> None:
        self.e_init: int = 0
        self.e_spawn: int = 0
        self.bmr_base_cost: int = 0
        self.bmr_fatigue_cost: int = 0
        self.bmr_pher_tax: int = 0
        self.bmr_poison_loss: int = 0
        self.digest_transfer_loss: int = 0
        self.digest_overflow_loss: int = 0
        self.evap_ttl_loss: int = 0
        self.evap_decay_loss: int = 0
        self.evap_tamper_loss: int = 0
        self.evap_erosion_loss: int = 0

    @property
    def e_bmr(self) -> int:
        return self.bmr_base_cost + self.bmr_fatigue_cost + self.bmr_pher_tax + self.bmr_poison_loss

    @property
    def e_digest(self) -> int:
        return self.digest_transfer_loss + self.digest_overflow_loss

    @property
    def e_evap(self) -> int:
        return self.evap_ttl_loss + self.evap_decay_loss + self.evap_tamper_loss + self.evap_erosion_loss

    def record_init(self, amount: int) -> None:
        self.e_init += int(amount)

    def record_spawn(self, amount: int) -> None:
        self.e_spawn += int(amount)

    def record_bmr(self, amount: int) -> None:
        self.bmr_base_cost += int(amount)

    def record_fatigue(self, amount: int) -> None:
        self.bmr_fatigue_cost += int(amount)

    def record_pher_tax(self, amount: int) -> None:
        self.bmr_pher_tax += int(amount)

    def record_poison(self, amount: int) -> None:
        self.bmr_poison_loss += int(amount)

    def record_digest_loss(self, amount: int) -> None:
        self.digest_transfer_loss += int(amount)

    def record_overflow_loss(self, amount: int) -> None:
        self.digest_overflow_loss += int(amount)

    def record_ttl_evap(self, amount: int) -> None:
        self.evap_ttl_loss += int(amount)

    def record_decay_evap(self, amount: int) -> None:
        self.evap_decay_loss += int(amount)

    def record_tamper_evap(self, amount: int) -> None:
        self.evap_tamper_loss += int(amount)

    def record_erosion_evap(self, amount: int) -> None:
        self.evap_erosion_loss += int(amount)

    def expected_total(self) -> int:
        return self.e_init + self.e_spawn - self.e_bmr - self.e_digest - self.e_evap

    def compute_delta(self, actual_total: int) -> int:
        return int(actual_total) - self.expected_total()

    def audit(self, tick: int, actual_total: int) -> EnergyAuditResult:
        exp = self.expected_total()
        act = int(actual_total)
        return EnergyAuditResult(tick=int(tick), expected=exp, actual=act, delta=act - exp)

    def to_dict(self) -> dict[str, int]:
        return {
            "e_init": self.e_init,
            "e_spawn": self.e_spawn,
            "bmr_base_cost": self.bmr_base_cost,
            "bmr_fatigue_cost": self.bmr_fatigue_cost,
            "bmr_pher_tax": self.bmr_pher_tax,
            "bmr_poison_loss": self.bmr_poison_loss,
            "digest_transfer_loss": self.digest_transfer_loss,
            "digest_overflow_loss": self.digest_overflow_loss,
            "evap_ttl_loss": self.evap_ttl_loss,
            "evap_decay_loss": self.evap_decay_loss,
            "evap_tamper_loss": self.evap_tamper_loss,
            "evap_erosion_loss": self.evap_erosion_loss,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "EnergyLedger":
        ledger = cls()
        for key in ledger.__dict__:
            if key in data:
                setattr(ledger, key, int(data[key]))
        return ledger
