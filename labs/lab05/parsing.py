from bs4 import BeautifulSoup


def parse_page(html: str, source_file: str) -> list[dict[str, str | int]]:
    """Виділяє первинні записи з HTML-тексту однієї сторінки."""
    soup = BeautifulSoup(html, "html.parser")

    container = soup.select_one("main#measurements")
    if container is None:
        raise ValueError(
            f"Помилка структури сторінки '{source_file}': відсутній контейнер main#measurements."
        )

    cards = container.select("article.measurement")
    if not cards:
        raise ValueError(
            f"Помилка структури сторінки '{source_file}': у контейнері відсутні картки article.measurement."
        )

    records: list[dict[str, str | int]] = []
    for index, card in enumerate(cards, start=1):
        record_id = (card.get("data-id") or "").strip()

        time_tag = card.select_one("time")
        observed_at = (time_tag.get("datetime") or "").strip() if time_tag else ""

        group_tag = card.select_one(".group")
        group = group_tag.get_text(" ", strip=True) if group_tag else ""

        x_tag = card.select_one(".x")
        x_val = x_tag.get_text(" ", strip=True) if x_tag else ""

        y_tag = card.select_one(".y")
        y_val = y_tag.get_text(" ", strip=True) if y_tag else ""

        records.append(
            {
                "source_file": source_file,
                "card_index": index,
                "record_id": record_id,
                "observed_at": observed_at,
                "group": group,
                "x": x_val,
                "y": y_val,
            }
        )

    return records