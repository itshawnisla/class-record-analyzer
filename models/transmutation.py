"""Transmutation rules: how a raw score becomes a percentage grade."""

from abc import ABC, abstractmethod

from models.errors import ValidationError


class Transmuter(ABC):
    """Base class. Subclasses decide the formula by overriding _convert()."""

    key = ""
    label = ""

    def apply(self, earned: float, possible: float) -> float:
        """Check the raw score, then convert it with the subclass formula."""
        if possible <= 0:
            raise ValidationError("The highest possible score must be more than 0.")
        if not 0 <= earned <= possible:
            raise ValidationError(f"Score {earned:g} is outside 0 to {possible:g}.")
        return self._convert(earned / possible)

    @abstractmethod
    def _convert(self, ratio: float) -> float:
        """Turn a ratio from 0 to 1 into a percentage grade."""

    @abstractmethod
    def formula(self, earned: float, possible: float) -> str:
        """The computation as text, shown to students."""


class ZeroBased(Transmuter):
    key = "zero"
    label = "Zero-based (score / total × 100)"

    def _convert(self, ratio):
        return ratio * 100

    def formula(self, earned, possible):
        return f"{earned:g} / {possible:g} × 100"


class BasedTransmuter(Transmuter):
    """Shared formula for every rule whose lowest grade is above zero."""

    _base = 0

    def _convert(self, ratio):
        return ratio * (100 - self._base) + self._base

    def formula(self, earned, possible):
        return f"{earned:g} / {possible:g} × {100 - self._base} + {self._base}"


class Base50(BasedTransmuter):
    key = "base50"
    label = "Base-50 (score / total × 50 + 50)"
    _base = 50


class Base60(BasedTransmuter):
    key = "base60"
    label = "Base-60 (score / total × 40 + 60)"
    _base = 60


TRANSMUTERS = {rule.key: rule for rule in (Base50(), Base60(), ZeroBased())}


def get_transmuter(key: str) -> Transmuter:
    try:
        return TRANSMUTERS[key]
    except (KeyError, TypeError):
        choices = ", ".join(TRANSMUTERS)
        raise ValidationError(f"Transmutation must be one of: {choices}.") from None
