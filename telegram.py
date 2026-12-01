from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path

import requests
from PIL import Image

API = "https://api.telegram.org"
MAX_PHOTO_DIMENSION_SUM = 10000
MAX_PHOTO_RATIO = 20
MAX_MEDIA_GROUP_SIZE = 10
CHANNEL_SIGNATURE = "@Hooshball"


def _append_channel_signature(caption: str) -> str:
    """Add the channel handle once at the end of a poster caption."""
    text = str(caption or "").rstrip()

    if not text:
        return CHANNEL_SIGNATURE

    if text.splitlines()[-1].strip() == CHANNEL_SIGNATURE:
        return text

    return f"{text}\n\n{CHANNEL_SIGNATURE}"


def _prepare_photo_parts(path: Path, temp_dir: Path) -> list[Path]:
    """Return Telegram-compatible photo parts without changing normal-sized images."""
    with Image.open(path) as image:
        width, height = image.size

        if (
            width + height <= MAX_PHOTO_DIMENSION_SUM
            and max(width / height, height / width) <= MAX_PHOTO_RATIO
        ):
            return [path]

        # Telegram limits the sum of width and height to 10000 and the
        # width/height ratio to 20 for photos. Split oversized posters along
        # their long axis so the original resolution and proportions are kept.
        long_is_height = height >= width
        short_side = width if long_is_height else height
        max_long_side = min(
            MAX_PHOTO_DIMENSION_SUM - short_side,
            int(short_side * MAX_PHOTO_RATIO),
        )
        if max_long_side <= 0:
            raise RuntimeError(f"Cannot prepare Telegram photo dimensions for {path}.")

        parts: list[Path] = []
        long_side = height if long_is_height else width
        start = 0
        part_index = 0

        while start < long_side:
            end = min(start + max_long_side, long_side)
            if long_is_height:
                box = (0, start, width, end)
            else:
                box = (start, 0, end, height)

            part = temp_dir / f"{path.stem}_part{part_index + 1}.png"
            image.crop(box).save(part, format="PNG")
            parts.append(part)

            start = end
            part_index += 1

        return parts


def _send_single_photo(path: Path, caption: str, token: str, chat_id: str) -> None:
    url = f"{API}/bot{token}/sendPhoto"
    with path.open("rb") as photo:
        response = requests.post(
            url,
            data={"chat_id": chat_id, "caption": caption},
            files={"photo": (path.name, photo, "image/png")},
            timeout=60,
        )

    if not response.ok:
        raise RuntimeError(
            f"Telegram send failed: HTTP {response.status_code}: {response.text[:500]}"
        )

    payload = response.json()
    if not payload.get("ok"):
        raise RuntimeError(f"Telegram API rejected the message: {payload}")


def _send_media_group(
    paths: list[Path],
    caption: str,
    token: str,
    chat_id: str,
) -> None:
    if not 2 <= len(paths) <= MAX_MEDIA_GROUP_SIZE:
        raise ValueError(
            f"Telegram media groups must contain 2-{MAX_MEDIA_GROUP_SIZE} photos."
        )

    url = f"{API}/bot{token}/sendMediaGroup"
    media = []
    files = {}
    handles = []

    try:
        for index, path in enumerate(paths):
            handle = path.open("rb")
            handles.append(handle)
            attach_name = f"photo{index}"
            item = {
                "type": "photo",
                "media": f"attach://{attach_name}",
            }
            if index == 0 and caption:
                item["caption"] = caption
            media.append(item)
            files[attach_name] = (path.name, handle, "image/png")

        response = requests.post(
            url,
            data={
                "chat_id": chat_id,
                "media": json.dumps(media),
            },
            files=files,
            timeout=120,
        )
    finally:
        for handle in handles:
            handle.close()

    if not response.ok:
        raise RuntimeError(
            f"Telegram media group send failed: HTTP {response.status_code}: {response.text[:500]}"
        )

    payload = response.json()
    if not payload.get("ok"):
        raise RuntimeError(f"Telegram API rejected the media group: {payload}")


def send_photo(path: Path, caption: str = "") -> None:
    token = os.environ.get("TELEGRAMBOT")
    chat_id = os.environ.get("TELEGRAMCHANNEL")
    if not token or not chat_id:
        raise RuntimeError("Missing TELEGRAMBOT or TELEGRAMCHANNEL GitHub secret.")

    caption = _append_channel_signature(caption)

    with tempfile.TemporaryDirectory(prefix="telegram-photo-") as temp:
        parts = _prepare_photo_parts(path, Path(temp))
        for index, part in enumerate(parts):
            _send_single_photo(
                part,
                caption if index == 0 else "",
                token,
                chat_id,
            )


def send_photos(paths: list[Path], caption: str = "") -> None:
    """Send photos in Telegram-compatible groups of 2-10, preserving order."""
    token = os.environ.get("TELEGRAMBOT")
    chat_id = os.environ.get("TELEGRAMCHANNEL")
    if not token or not chat_id:
        raise RuntimeError("Missing TELEGRAMBOT or TELEGRAMCHANNEL GitHub secret.")
    if not paths:
        raise ValueError("No photos to send.")

    caption = _append_channel_signature(caption)

    with tempfile.TemporaryDirectory(prefix="telegram-photos-") as temp:
        prepared: list[Path] = []
        for path in paths:
            prepared.extend(_prepare_photo_parts(path, Path(temp)))

        # Telegram accepts 2-10 photos per media group. If the final batch
        # contains one photo, send it as a normal photo instead of failing.
        for offset in range(0, len(prepared), MAX_MEDIA_GROUP_SIZE):
            batch = prepared[offset:offset + MAX_MEDIA_GROUP_SIZE]
            batch_caption = caption if offset == 0 else ""

            if len(batch) == 1:
                _send_single_photo(batch[0], batch_caption, token, chat_id)
            else:
                _send_media_group(batch, batch_caption, token, chat_id)
