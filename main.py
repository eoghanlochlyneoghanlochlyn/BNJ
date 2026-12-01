from __future__ import annotations

import argparse
import datetime as dt
from pathlib import Path

from config import IRAN_TIMEZONE
from fotmob import fetch_matches_for_iran_date, enrich_match_stages
from renderer import render_fixtures
from report_state import already_sent, load_state, mark_sent
from selector import select_fixtures
from telegram import send_photo, send_photos


def _collect_fixture_pages(output: Path) -> list[Path]:
    """Collect the complete rendered poster in page order.

    render_fixtures keeps page 1 at the requested output path and writes
    subsequent pages as <stem>-2.png, <stem>-3.png, etc.
    """
    if not output.is_file():
        raise FileNotFoundError(f"Fixture poster was not generated: {output}")

    suffix = output.suffix or ".png"
    prefix = f"{output.stem}-"
    numbered_pages: list[tuple[int, Path]] = []

    for candidate in output.parent.glob(f"{output.stem}-*{suffix}"):
        if not candidate.is_file() or not candidate.stem.startswith(prefix):
            continue

        page_text = candidate.stem[len(prefix):]
        if page_text.isdigit():
            numbered_pages.append((int(page_text), candidate))

    numbered_pages.sort(key=lambda item: item[0])
    page_numbers = [number for number, _ in numbered_pages]

    # The first page is stored at output, so numbered pages must begin at 2
    # and be consecutive. Do not silently publish an incomplete poster.
    if page_numbers:
        expected = list(range(2, page_numbers[-1] + 1))
        if page_numbers != expected:
            raise RuntimeError(
                "Fixture poster pages are incomplete: "
                f"found numbered pages {page_numbers}, expected {expected}."
            )

    return [output, *(path for _, path in numbered_pages)]


def _send_fixture_pages(output: Path, caption: str) -> int:
    """Send every rendered page, using an album when there is more than one."""
    pages = _collect_fixture_pages(output)

    if len(pages) == 1:
        send_photo(pages[0], caption)
    else:
        send_photos(pages, caption)

    return len(pages)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--date")
    parser.add_argument("--output", default="output/fixtures.png")
    parser.add_argument("--send-telegram", action="store_true")
    args = parser.parse_args()

    day = (
        dt.date.fromisoformat(args.date)
        if args.date
        else dt.datetime.now(IRAN_TIMEZONE).date()
    )

    matches = fetch_matches_for_iran_date(day)
    selected = select_fixtures(matches)

    print(f"Date (Iran): {day.isoformat()}")
    print(f"Fetched matches: {len(matches)}")
    print(f"Selected fixtures: {len(selected)}")

    # Never create/send a blank report. An empty result is a data-fetch
    # or selection problem and must fail visibly instead.
    if not selected:
        raise RuntimeError(
            f"No qualifying fixtures found for {day.isoformat()}; "
            "report will not be rendered or sent."
        )

    enrich_match_stages(selected)

    output = Path(args.output)
    render_fixtures(selected, day, output)
    print(f"Image written to {output}")

    if args.send_telegram:
        state = load_state()
        key = f"fixtures:{day.isoformat()}"

        if already_sent(state, key):
            print(f"Telegram report already sent: {key}")
            return

        caption = f"📅 مسابقات امروز | {day.isoformat()}"
        page_count = _send_fixture_pages(output, caption)
        mark_sent(state, key)
        print(
            "Telegram report sent successfully: "
            f"{page_count} page(s)."
        )


if __name__ == "__main__":
    main()
