# filament_force - Pause the print on filament runout or jam
#
# Copyright (C) 2026 Charlie Mayall
#
# This file may be distributed under the terms of the GNU GPLv3 license.

"""Independent consecutive-window confirmation state (no model or IO)."""
from dataclasses import dataclass
from .band_detection import AnomalyKind


@dataclass
class ConfirmationState:
    anomalous_streak: int = 0
    healthy_streak: int = 0
    suspect: bool = False

    def reset(self) -> None:
        self.anomalous_streak = 0
        self.healthy_streak = 0
        self.suspect = False

    def note(self, kind: AnomalyKind, confirm_windows: int,
             recover_windows: int) -> AnomalyKind | None:
        """Apply the existing confirmation rule to an eligible classification."""
        if kind is AnomalyKind.NONE:
            self.healthy_streak += 1
            self.anomalous_streak = 0
            if self.suspect and self.healthy_streak >= recover_windows:
                self.suspect = False
                self.healthy_streak = 0
            return None
        self.suspect = True
        self.healthy_streak = 0
        self.anomalous_streak += 1
        if self.anomalous_streak >= confirm_windows:
            self.anomalous_streak = 0
            self.suspect = False
            return kind
        return None
