"""Shared wire vocabulary. No extraction rules or filled-in interpretation here."""
from dataclasses import dataclass


@dataclass(frozen=True)
class Slot:
    span: tuple[int, int]          # half-open Unicode offsets, verbatim stem
    operator: str
    subject: str
    comparand: str
    entity: str
    unit_scale: str
    time_interval: str
    direction: str
    quantifier: str
    domain: str
    objective: str
    slot_index: int


class FidelityError(ValueError):
    def __init__(self, cause, message):
        self.cause = cause
        super().__init__(message)
