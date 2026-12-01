"""Send a clearly labeled two-image smoke test to the configured Telegram channel."""

from pathlib import Path

from PIL import Image, ImageDraw

from telegram import send_photos


def build_test_pages(output_dir: Path) -> list[Path]:
    output_dir.mkdir(parents=True, exist_ok=True)
    pages = []

    for page_number in (1, 2):
        image = Image.new("RGB", (1200, 675), "white")
        draw = ImageDraw.Draw(image)
        draw.rectangle((30, 30, 1170, 645), outline="black", width=5)
        draw.text((70, 90), "BNJ TELEGRAM ALBUM TEST", fill="black")
        draw.text(
            (70, 230),
            f"TEST PAGE {page_number} / 2",
            fill="black",
            stroke_width=1,
        )
        draw.text(
            (70, 520),
            "This is a test image, not a match report.",
            fill="black",
        )

        path = output_dir / f"telegram-test-page-{page_number}.png"
        image.save(path, format="PNG")
        pages.append(path)

    return pages


def main() -> None:
    pages = build_test_pages(Path("output/telegram-test"))
    send_photos(
        pages,
        "🧪 آزمون واقعی ارسال آلبوم چندصفحه‌ای BNJ — این دو تصویر صرفاً آزمایشی هستند.",
    )
    print(f"Telegram confirmed sending {len(pages)} test pages.")


if __name__ == "__main__":
    main()
