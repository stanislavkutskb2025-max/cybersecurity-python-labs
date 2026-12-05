import json
import math
import re
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import pearsonr

VALID_GROUPS = {"group-1", "group-2", "group-3", "group-4"}
DATE_PATTERN = re.compile(r"^\d{4}-\d{2}-\d{2}$")
RAW_COLUMNS = [
    "source_file",
    "card_index",
    "record_id",
    "observed_at",
    "group",
    "x",
    "y",
]
GROUP_SUMMARY_COLUMNS = [
    "group",
    "rows",
    "known_y",
    "missing_y",
    "mean_y",
    "median_y",
    "above_count",
]


def _is_valid_date(value: str) -> bool:
    if not DATE_PATTERN.match(value):
        return False
    try:
        date.fromisoformat(value)
        return True
    except ValueError:
        return False


def _parse_non_negative_float(value: str) -> float | None:
    normalized = value.strip().replace(",", ".")
    if not normalized:
        return None
    try:
        num = float(normalized)
    except ValueError:
        return None
    if not math.isfinite(num) or num < 0:
        return None
    return num


def clean_records(
    raw_df: pd.DataFrame,
) -> tuple[pd.DataFrame, pd.DataFrame, dict[str, int]]:
    """Завдання 2: застосовує правила розділу 3.3, повертає (clean_df, rejected_df, quality)."""
    valid_rows: list[dict[str, object]] = []
    rejected_rows: list[dict[str, object]] = []

    for row in raw_df.to_dict(orient="records"):
        record_id = str(row.get("record_id", "")).strip()
        observed_at = str(row.get("observed_at", "")).strip()
        group = str(row.get("group", "")).strip()
        x_raw = str(row.get("x", "")).strip()
        y_raw = str(row.get("y", "")).strip()

        reason: str | None = None

        # 1. Перевірка обов'язкових полів
        if not record_id:
            reason = "Порожній record_id"
        elif not _is_valid_date(observed_at):
            reason = f"Некоректна дата observed_at: '{observed_at}'"
        elif group not in VALID_GROUPS:
            reason = f"Неприпустиме значення group: '{group}'"
        else:
            # 2. Перетворення x та відомих значень y
            x_num = _parse_non_negative_float(x_raw)
            if x_num is None:
                reason = f"Некоректне значення x: '{x_raw}'"
            elif y_raw in ("", "—"):
                y_num = float("nan")
            else:
                y_num = _parse_non_negative_float(y_raw)
                if y_num is None:
                    reason = f"Некоректне значення y: '{y_raw}'"

        # 3. Відхилення непридатних рядків
        if reason is not None:
            rejected_row = {col: row.get(col, "") for col in RAW_COLUMNS}
            rejected_row["reason"] = reason
            rejected_rows.append(rejected_row)
        else:
            valid_rows.append(
                {
                    "source_file": row["source_file"],
                    "card_index": int(row["card_index"]),
                    "record_id": record_id,
                    "observed_at": observed_at,
                    "group": group,
                    "x": x_num,
                    "y": y_num,
                }
            )

    rejected_df = pd.DataFrame(rejected_rows, columns=[*RAW_COLUMNS, "reason"])

    if valid_rows:
        valid_df = pd.DataFrame(valid_rows, columns=RAW_COLUMNS)
        valid_df["x"] = pd.to_numeric(valid_df["x"], errors="raise")
        valid_df["y"] = pd.to_numeric(valid_df["y"], errors="coerce")

        # 4. Видалення дублікатів за record_id (залишається перша поява)
        before_dedup = len(valid_df)
        clean_df = valid_df.drop_duplicates(subset=["record_id"], keep="first").copy()
        duplicate_count = before_dedup - len(clean_df)
    else:
        clean_df = pd.DataFrame(columns=RAW_COLUMNS)
        duplicate_count = 0

    raw_count = len(raw_df)
    rejected_count = len(rejected_df)
    clean_count = len(clean_df)
    missing_y_count = int(clean_df["y"].isna().sum()) if clean_count > 0 else 0

    if raw_count != rejected_count + duplicate_count + clean_count:
        raise RuntimeError(
            "Помилка контролю якості: "
            f"{raw_count} != {rejected_count} + {duplicate_count} + {clean_count}"
        )

    quality = {
        "raw_count": raw_count,
        "rejected_count": rejected_count,
        "duplicate_count": duplicate_count,
        "clean_count": clean_count,
        "missing_y_count": missing_y_count,
    }

    return clean_df, rejected_df, quality


def save_cleaning_results(
    clean_df: pd.DataFrame,
    rejected_df: pd.DataFrame,
    output_dir: Path,
) -> None:
    """Завдання 2: зберігає clean.csv та rejected.csv у UTF-8 без індексу."""
    clean_to_save = clean_df.copy()
    if not clean_to_save.empty:
        clean_to_save["observed_at"] = pd.to_datetime(
            clean_to_save["observed_at"]
        ).dt.strftime("%Y-%m-%d")

    clean_to_save.to_csv(
        output_dir / "clean.csv",
        index=False,
        encoding="utf-8",
        na_rep="",
    )
    rejected_df.to_csv(
        output_dir / "rejected.csv",
        index=False,
        encoding="utf-8",
    )


def build_group_summary(clean_df: pd.DataFrame, threshold: float) -> pd.DataFrame:
    """Завдання 3: формує групове зведення за таблицею clean_df із порогом T."""
    if clean_df.empty:
        return pd.DataFrame(columns=GROUP_SUMMARY_COLUMNS)

    grouped = clean_df.groupby("group", sort=True)

    summary = grouped.agg(
        rows=("y", "size"),
        known_y=("y", "count"),
        mean_y=("y", "mean"),
        median_y=("y", "median"),
        above_count=("y", lambda s: int((s.dropna() >= threshold).sum())),
    ).reset_index()

    summary["missing_y"] = summary["rows"] - summary["known_y"]
    summary["above_count"] = summary["above_count"].astype(int)

    summary = summary.sort_values("group", ascending=True, kind="mergesort")
    return summary[GROUP_SUMMARY_COLUMNS].reset_index(drop=True)


def compute_numpy_summary(clean_df: pd.DataFrame) -> dict[str, float | None]:
    """Завдання 3: обчислює середнє та стандартне відхилення (ddof=0) для всіх відомих y."""
    known_y = clean_df["y"].dropna().to_numpy(dtype=float)

    if known_y.size == 0:
        return {"mean_y": None, "std_y": None}

    mean_val = float(np.mean(known_y))
    std_val = float(np.std(known_y, ddof=0))

    if not np.isfinite(mean_val) or not np.isfinite(std_val):
        raise ValueError(
            "Помилка обчислення NumPy: середнє або стандартне відхилення є NaN або нескінченністю."
        )

    return {
        "mean_y": mean_val,
        "std_y": std_val,
    }


def save_group_summary(group_summary_df: pd.DataFrame, output_dir: Path) -> None:
    """Завдання 3: зберігає group_summary.csv у UTF-8 без індексу."""
    group_summary_df.to_csv(
        output_dir / "group_summary.csv",
        index=False,
        encoding="utf-8",
        na_rep="",
    )

def _compute_pair_correlation(df: pd.DataFrame) -> dict[str, int | float | str | None]:
    """Обчислює коефіцієнт кореляції Пірсона для повних пар (x, y) заданого набору."""
    paired = df[["x", "y"]].dropna()
    pairs_count = int(len(paired))

    # 1. Спочатку перевіряємо кількість повних пар
    if pairs_count < 3:
        return {
            "pairs": pairs_count,
            "r": None,
            "status": "insufficient_data",
        }

    x_vals = paired["x"].to_numpy(dtype=float)
    y_vals = paired["y"].to_numpy(dtype=float)

    # 2. Потім перевіряємо сталість стовпців
    if np.ptp(x_vals) == 0.0 or np.ptp(y_vals) == 0.0:
        return {
            "pairs": pairs_count,
            "r": None,
            "status": "constant_input",
        }

    # 3. Обчислюємо кореляцію Пірсона та перевіряємо скінченність
    res = pearsonr(x_vals, y_vals)
    r_val = float(res.statistic)

    if not np.isfinite(r_val):
        raise ValueError(
            "Помилка обчислення кореляції: pearsonr повернув нескінченне або невизначене значення."
        )

    return {
        "pairs": pairs_count,
        "r": r_val,
        "status": "ok",
    }


def compute_correlations(clean_df: pd.DataFrame) -> dict[str, object]:
    """Обчислює кореляцію для всього набору (overall) та кожної групи (by_group)."""
    overall = _compute_pair_correlation(clean_df)

    by_group: dict[str, dict[str, int | float | str | None]] = {}
    if not clean_df.empty:
        for group_name in sorted(clean_df["group"].unique()):
            group_df = clean_df[clean_df["group"] == group_name]
            by_group[str(group_name)] = _compute_pair_correlation(group_df)

    return {
        "overall": overall,
        "by_group": by_group,
    }


def build_summary_payload(
    variant: int,
    threshold: int | float,
    quality: dict[str, int],
    numpy_summary: dict[str, float | None],
    correlation: dict[str, object],
) -> dict[str, object]:
    """Формує словник summary.json за структурою з розділу 6.2."""
    return {
        "variant": int(variant),
        "threshold": int(threshold) if isinstance(threshold, int) else float(threshold),
        "quality": {k: int(v) for k, v in quality.items()},
        "numpy_summary": {
            "mean_y": None
            if numpy_summary["mean_y"] is None
            else float(numpy_summary["mean_y"]),
            "std_y": None
            if numpy_summary["std_y"] is None
            else float(numpy_summary["std_y"]),
        },
        "correlation": correlation,
    }


def save_summary_json(summary_payload: dict[str, object], output_dir: Path) -> None:
    """Зберігає summary.json у UTF-8 із забороною NaN/Infinity."""
    output_path = output_dir / "summary.json"
    with output_path.open("w", encoding="utf-8") as f:
        json.dump(summary_payload, f, ensure_ascii=False, indent=2, allow_nan=False)