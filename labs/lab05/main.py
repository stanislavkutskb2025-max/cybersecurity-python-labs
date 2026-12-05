import argparse
import sys
from pathlib import Path

import pandas as pd

from labs.lab05.analysis import (
    RAW_COLUMNS,
    build_group_summary,
    build_summary_payload,
    clean_records,
    compute_correlations,
    compute_numpy_summary,
    save_cleaning_results,
    save_group_summary,
    save_summary_json,
)
from labs.lab05.parsing import parse_page
from shared.student import VARIANT_NUMBER

EXPECTED_VARIANT = 2
THRESHOLD_Y = 20000
INPUT_FILES = ("page_1.html", "page_2.html")


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Аналіз та парсинг HTML-даних (Лабораторна робота №5, варіант 2)."
    )
    parser.add_argument(
        "--input-dir",
        type=Path,
        required=True,
        help="Шлях до каталогу з page_1.html та page_2.html",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        required=True,
        help="Шлях до нового або порожнього каталогу для збереження результатів",
    )
    return parser.parse_args(argv)


def run_pipeline(input_dir: Path, output_dir: Path) -> None:
    if int(VARIANT_NUMBER) != EXPECTED_VARIANT:
        raise ValueError(
            f"Невідповідність варіанта: у shared/student.py вказано {VARIANT_NUMBER}, "
            f"очікується варіант {EXPECTED_VARIANT}."
        )

    if not input_dir.exists() or not input_dir.is_dir():
        raise FileNotFoundError(f"Каталог вхідних даних не існує: '{input_dir}'")

    # Перевірка цільового каталогу до початку обробки
    if output_dir.exists():
        if not output_dir.is_dir():
            raise OSError(f"Цільовий шлях не є каталогом: '{output_dir}'")
        if any(output_dir.iterdir()):
            raise FileExistsError(
                f"Цільовий каталог '{output_dir}' не порожній. Перезапис заборонено."
            )

    # 1. Читання UTF-8 файлів у визначеному порядку та парсинг HTML
    raw_records: list[dict[str, str | int]] = []
    for filename in INPUT_FILES:
        file_path = input_dir / filename
        if not file_path.is_file():
            raise FileNotFoundError(f"Відсутній вхідний файл: '{file_path}'")

        try:
            html_text = file_path.read_text(encoding="utf-8")
        except UnicodeDecodeError as exc:
            raise ValueError(
                f"Неправильне кодування UTF-8 у файлі: '{file_path}'"
            ) from exc

        page_records = parse_page(html_text, filename)
        raw_records.extend(page_records)

    raw_df = pd.DataFrame(raw_records, columns=RAW_COLUMNS)

    # 2. Очищення та контроль якості
    clean_df, rejected_df, quality = clean_records(raw_df)
    if clean_df.empty:
        raise ValueError(
            f"Після очищення даних із '{input_dir}' не залишилося жодного придатного рядка."
        )

    # 3. Групове зведення та обчислення NumPy
    group_summary_df = build_group_summary(clean_df, threshold=THRESHOLD_Y)
    numpy_summary = compute_numpy_summary(clean_df)

    # 4. Кореляція Пірсона та підготовка summary.json
    correlation = compute_correlations(clean_df)
    summary_payload = build_summary_payload(
        variant=EXPECTED_VARIANT,
        threshold=THRESHOLD_Y,
        quality=quality,
        numpy_summary=numpy_summary,
        correlation=correlation,
    )

    # 5. Створення каталогу результатів та запис усіх чотирьох файлів
    try:
        output_dir.mkdir(parents=True, exist_ok=True)
        save_cleaning_results(clean_df, rejected_df, output_dir)
        save_group_summary(group_summary_df, output_dir)
        save_summary_json(summary_payload, output_dir)
    except OSError as exc:
        raise OSError(
            f"Помилка запису у каталог '{output_dir}': {exc}. Результат неповний."
        ) from exc


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    try:
        run_pipeline(args.input_dir, args.output_dir)
    except Exception as exc:
        print(f"Помилка виконання: {exc}", file=sys.stderr)
        return 1

    print(f"Успішно сформовано 4 вихідні файли у каталозі: '{args.output_dir}'")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())