"""Mage transformer block: Clean raw NYC TLC trips and build BigQuery star schema."""

from __future__ import annotations

import importlib.util
import logging
import sys
from pathlib import Path
from typing import Any, Dict, Optional, Union

import pandas as pd


def _load_transform_fn() -> Any:
    """Import `transform_uber_data` safely even under Mage `exec()` or conflicting `src`."""
    candidates = []
    if "__file__" in globals():
        candidates.append(Path(__file__).resolve().parents[2])
    candidates.extend([Path.cwd(), Path.cwd().parent])
    try:
        from mage_ai.settings.repo import get_repo_path

        repo = Path(get_repo_path())
        candidates.extend([repo, repo.parent])
    except Exception:
        pass

    for root in candidates:
        transformer_path = root / "src" / "transform" / "transformer.py"
        if transformer_path.is_file():
            if str(root) not in sys.path:
                sys.path.insert(0, str(root))
            try:
                from src.transform.transformer import transform_uber_data

                return transform_uber_data
            except ImportError:
                spec = importlib.util.spec_from_file_location(
                    "uber_src_transform_transformer", transformer_path
                )
                assert spec and spec.loader
                mod = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(mod)
                return mod.transform_uber_data

    from src.transform.transformer import transform_uber_data

    return transform_uber_data


_PROJECT_ROOT = (
    Path(__file__).resolve().parents[2]
    if "__file__" in globals()
    else next(
        (c for c in [Path.cwd(), Path.cwd().parent] if (c / "data").is_dir()),
        Path.cwd(),
    )
)
transform_uber_data = _load_transform_fn()

if "transformer" not in globals():
    try:
        from mage_ai.data_preparation.decorators import transformer
    except ImportError:
        def transformer(func: Any) -> Any:
            return func

if "test" not in globals():
    try:
        from mage_ai.data_preparation.decorators import test
    except ImportError:
        def test(func: Any) -> Any:
            return func

logger = logging.getLogger("mage.transform_uber_data")


@transformer
def transform(
    data: Union[Dict[str, pd.DataFrame], pd.DataFrame],
    *args: Any,
    **kwargs: Any,
) -> Dict[str, pd.DataFrame]:
    """Transform raw trip data into 7 dimension tables and 1 fact table.

    Args:
        data: Output from `load_uber_from_gcs` (`{"trips": df, "zones": df}`)
            or a raw trip `pd.DataFrame`.

    Returns:
        Dictionary mapping each star-schema table name to its DataFrame.
    """
    if isinstance(data, dict):
        raw_df = data["trips"]
        zones_df: Optional[pd.DataFrame] = data.get("zones")
    else:
        raw_df = data
        zones_df = None

    if zones_df is None or zones_df.empty:
        default_zone_path = _PROJECT_ROOT / "data/taxi_zone_lookup.csv"
        if default_zone_path.is_file():
            zones_df = pd.read_csv(default_zone_path)

    max_bad_ratio = float(kwargs.get("max_bad_ratio", 0.05))
    logger.info("Running star-schema transformation (max_bad_ratio=%.2f)", max_bad_ratio)
    return transform_uber_data(
        raw_df=raw_df,
        zone_lookup_df=zones_df,
        max_bad_ratio=max_bad_ratio,
    )


@test
def test_output(output: Dict[str, pd.DataFrame], *args: Any) -> None:
    """Verify all expected star-schema tables are present and non-empty."""
    expected_tables = {
        "datetime_dim",
        "passenger_count_dim",
        "trip_distance_dim",
        "rate_code_dim",
        "payment_type_dim",
        "pickup_location_dim",
        "dropoff_location_dim",
        "fact_table",
    }
    assert output is not None, "Transformer output is None"
    assert expected_tables.issubset(output.keys()), (
        f"Missing tables: {expected_tables - set(output.keys())}"
    )
    assert len(output["fact_table"]) > 0, "fact_table is empty"
