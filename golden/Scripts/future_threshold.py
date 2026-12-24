# -*- coding: utf-8 -*-
"""Future gate helper for the golden server. Floor stays 0.77."""


def calculate_future_threshold(garch_vol=0.001, simulated_winrate=0.0,
                               base_gate=0.77, target=0.98):
    gate = max(float(base_gate or 0.77), 0.77)
    vol = float(garch_vol or 0.0)
    winrate = float(simulated_winrate or 0.0)
    if winrate >= 0.92 and vol > 0:
        climb = min(float(target), gate + max(0.0, (0.02 - vol) * 2.0))
        return max(gate, climb)
    return gate
