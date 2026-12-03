"""Abstract base adapter interface for simulation backends."""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any

from stockscenario.config import Settings


class BaseAdapter(ABC):
    """Base contract for external or discrete-event simulation adapters."""

    def __init__(self) -> None:
        self.config: Settings = Settings()
        self._is_setup: bool = False

    def setup(self, config: Settings | None = None) -> None:
        """Configure the adapter prior to running simulations."""
        self.config = config or Settings()
        self._is_setup = True

    @abstractmethod
    def run_simulation(self, scenario: Any, state: Any, **kwargs: Any) -> dict[str, Any]:
        """Run a simulation for the provided scenario and ERP state."""

    @abstractmethod
    def get_name(self) -> str:
        """Return the unique identifier name of this adapter."""
