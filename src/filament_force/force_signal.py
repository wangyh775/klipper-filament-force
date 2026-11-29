# filament_force - Pause the print on filament runout or jam
#
# Copyright (C) 2026 Charlie Mayall
#
# This file may be distributed under the terms of the GNU GPLv3 license.

"""Pure signal processing and window aggregation.

Historical model/detector names are re-exported for compatibility.
New code should import from force_model or detection_policy directly.
"""
from .force_model import (
    DEFAULT_SPEED_BIN_EDGES as DEFAULT_SPEED_BIN_EDGES,
    MeanStdev as MeanStdev,
    normalise_speed_bin_edges as normalise_speed_bin_edges,
    speed_bin_count as speed_bin_count,
    speed_bin_index as speed_bin_index,
    expected_force_stats as expected_force_stats,
)
from .detection_policy import (
    AnomalyKind as AnomalyKind,
    TripKind as TripKind,
    BandResult as BandResult,
    score_level as score_level,
    ToolForceHistory as ToolForceHistory,
    ToolForceBook as ToolForceBook,
    observe_restored as observe_restored,
)

from .signal_core import (
    Sample as Sample,
    iter_load_cell_samples as iter_load_cell_samples,
    is_short_bead as is_short_bead,
    force_ref_from_idle_samples as force_ref_from_idle_samples,
    rolling_mean as rolling_mean,
    gate_unretract as gate_unretract,
    deretract_has_spike as deretract_has_spike,
    oh_shit_from_jam_peak as oh_shit_from_jam_peak,
    forward_e_for_test_runout as forward_e_for_test_runout,
    WindowLevel as WindowLevel,
    EWindowAccumulator as EWindowAccumulator,
)
