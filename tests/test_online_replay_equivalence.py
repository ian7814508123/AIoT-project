"""Online step-by-step vs. batch vectorized causal feature equivalence tests."""

from __future__ import annotations

import numpy as np
import pandas as pd

from aiot_engine.causal_features.pipeline import compute_causal_features, compute_step_features
from aiot_engine.contracts.schemas import SiteCapabilityManifest


def test_online_step_matches_batch_vectorized_features(
    tmr_df: pd.DataFrame,
    tmr_manifest: SiteCapabilityManifest,
) -> None:
    batch_feats = compute_causal_features(tmr_df, tmr_manifest)

    for idx in (200, 350, 500):
        history = tmr_df.iloc[:idx]
        row_t = tmr_df.iloc[idx]
        step_feats = compute_step_features(history, row_t, tmr_manifest)
        batch_row = batch_feats.iloc[idx].to_dict()

        assert set(step_feats.keys()) == set(batch_row.keys())
        for k in batch_row:
            v_batch = batch_row[k]
            v_step = step_feats[k]
            if isinstance(v_batch, (bool, np.bool_)):
                assert bool(v_batch) == bool(v_step), f"Mismatch on {k} at idx={idx}"
            elif pd.isna(v_batch):
                assert pd.isna(v_step), f"Expected NaN on {k} at idx={idx}"
            else:
                assert np.isclose(float(v_batch), float(v_step), rtol=1e-9, atol=1e-9), (
                    f"Mismatch on {k} at idx={idx}: {v_batch} vs {v_step}"
                )
