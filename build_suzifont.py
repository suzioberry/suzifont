#!/usr/bin/env python3
"""Merge Inter Regular with emoji PNGs into suzifont-Regular.ttf and push to phone."""

import io
import os
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Dict, Iterable, List, Tuple

from fontTools.ttLib import TTFont, newTable
from fontTools.ttLib.tables import _s_b_i_x
from fontTools.ttLib.tables._g_l_y_f import Glyph as GlyfGlyph
from PIL import Image

INTER_FONT_PATH = Path("Inter-Regular.ttf")
EMOJI_DIR = Path("emoji_images")
OUTPUT_FONT_PATH = Path("suzifont-Regular.ttf")
EXPECTED_EMOJI_COUNT = 2251
PRIVATE_USE_START = 0xE000
SBIX_PPEM = 128
SBIX_RESOLUTION_DPI = 72
TARGET_DESIGN_PX = 18
ADB_DESTINATION_PATH = "/sdcard/Download/"
REPO_URL = "https://github.com/cj1128/emoji-images"


def exit_with_message(message: str) -> None:
    """Exit the script with a helpful message."""
    sys.exit(message)


def ensure_base_font() -> None:
    """Confirm the Inter-Regular font file is present."""
    if not INTER_FONT_PATH.is_file():
        exit_with_message(
            "Missing Inter-Regular.ttf in the working directory. Place the base font next to build_suzifont.py."
        )


def ensure_emoji_assets() -> List[Path]:
    """Ensure the emoji_images repository is present and contains the expected PNGs."""
    if not EMOJI_DIR.is_dir():
        print("emoji_images/ not found. Cloning the emoji set ...")
        try:
            subprocess.run(
                [
                    "git",
                    "clone",
                    "--depth=1",
                    REPO_URL,
                    str(EMOJI_DIR),
                ],
                check=True,
            )
        except FileNotFoundError as exc:
            exit_with_message(f"git is required to clone the emoji assets: {exc}")
        except subprocess.CalledProcessError as exc:
            exit_with_message(f"Failed to clone emoji repository: {exc}")

    pngs = sorted(p for p in EMOJI_DIR.iterdir() if p.suffix.lower() == ".png")
    if len(pngs) != EXPECTED_EMOJI_COUNT:
        exit_with_message(
            f"Expected exactly {EXPECTED_EMOJI_COUNT} PNG files in {EMOJI_DIR}, found {len(pngs)}."
        )
    return pngs


def ensure_adb() -> str:
    """Return the adb executable path or exit if it is unavailable."""
    adb_path = shutil.which("adb")
    if not adb_path:
        exit_with_message(
            "adb is required but not found. Install Android Platform Tools and ensure adb is on your PATH."
        )
    return adb_path


def load_base_font() -> TTFont:
    """Load Inter-Regular.ttf using fontTools."""
    print("Loading Inter-Regular.ttf ...")
    try:
        return TTFont(str(INTER_FONT_PATH))
    except Exception as exc:  # pragma: no cover - catastrophic failure
        exit_with_message(f"Failed to load {INTER_FONT_PATH}: {exc}")


def create_sbix_table(font: TTFont) -> _s_b_i_x.table__s_b_i_x:
    """Create a fresh sbix table for embedding PNG glyphs."""
    if "sbix" in font:
        del font["sbix"]
    sbix_table = newTable("sbix")
    sbix_table.version = 1
    sbix_table.flags = 1
    sbix_table.strikes = {}
    font["sbix"] = sbix_table
    return sbix_table


def initialize_sbix_strike(font: TTFont) -> _s_b_i_x.Strike:
    """Create a single sbix strike at the specified resolution."""
    strike = _s_b_i_x.Strike(ppem=SBIX_PPEM, resolution=SBIX_RESOLUTION_DPI)
    strike.glyphs = {}
    font["sbix"].strikes[strike.ppem] = strike
    return strike


def create_empty_glyph() -> GlyfGlyph:
    """Return a placeholder TrueType glyph for bitmap-only emoji."""
    glyph = GlyfGlyph()
    glyph.numberOfContours = 0
    glyph.xMin = glyph.yMin = glyph.xMax = glyph.yMax = 0
    return glyph


def ensure_glyph_metric_tables(font: TTFont) -> None:
    """Ensure required glyph tables exist for metric updates."""
    for table in ("glyf", "hmtx", "hhea", "maxp"):
        if table not in font:
            exit_with_message(f"Base font is missing required table: {table}")


def calculate_advance_width(units_per_em: int, image_width: int) -> int:
    """Derive an advance width based on the PNG width and desired design size."""
    advance = int(round(image_width / TARGET_DESIGN_PX * units_per_em))
    return max(advance, 1)


def embed_emoji_glyphs(
    font: TTFont,
    strike: _s_b_i_x.Strike,
    png_files: Iterable[Path],
    codepoints: Iterable[int],
) -> None:
    """Add PNG emojis to the font as sbix glyphs and populate cmap/hmtx/glyf entries."""
    glyph_order = font.getGlyphOrder()
    units_per_em = font["head"].unitsPerEm
    glyph_table = font["glyf"]
    hmtx_table = font["hmtx"].metrics

    for index, (png_path, codepoint) in enumerate(zip(png_files, codepoints), start=1):
        glyph_name = f"emoji_{index:04d}"
        if glyph_name in glyph_order:
            exit_with_message(f"Glyph name collision detected: {glyph_name}")

        with Image.open(png_path) as image:
            image = image.convert("RGBA")
            width, _ = image.size
            buffer = io.BytesIO()
            image.save(buffer, format="PNG")
            png_data = buffer.getvalue()

        glyph_order.append(glyph_name)
        glyph_table[glyph_name] = create_empty_glyph()
        hmtx_table[glyph_name] = (calculate_advance_width(units_per_em, width), 0)

        strike.glyphs[glyph_name] = _s_b_i_x.Glyph(
            glyphName=glyph_name,
            graphicType="png ",
            originOffsetX=0,
            originOffsetY=0,
            imageData=png_data,
        )

        for subtable in font["cmap"].tables:
            if subtable.platformID in (0, 3):
                subtable.cmap[codepoint] = glyph_name

        if index % 100 == 0 or index == EXPECTED_EMOJI_COUNT:
            print(f"Embedded {index}/{EXPECTED_EMOJI_COUNT} emoji glyphs")

    font.setGlyphOrder(glyph_order)
    font["maxp"].numGlyphs = len(glyph_order)
    font["hhea"].numberOfHMetrics = len(hmtx_table)


def update_name_records(font: TTFont) -> None:
    """Set the font family metadata to suzifont Regular."""
    name_table = font["name"]
    family = "suzifont"
    subfamily = "Regular"
    full_name = f"{family} {subfamily}"
    ps_name = f"{family}-{subfamily}".replace(" ", "")

    records: Dict[Tuple[int, int, int], str] = {
        (3, 1, 0x409): family,
        (3, 2, 0x409): subfamily,
        (3, 4, 0x409): full_name,
        (3, 6, 0x409): ps_name,
        (1, 1, 0): family,
        (1, 2, 0): subfamily,
        (1, 4, 0): full_name,
        (1, 6, 0): ps_name,
    }

    for (platform, name_id, lang), value in records.items():
        name_table.setName(value, name_id, platform, 1 if platform == 3 else 0, lang)


def normalize_post_table(font: TTFont) -> None:
    """Set the post table format to 3.0 for large glyph sets."""
    if "post" in font:
        font["post"].formatType = 3.0
        font["post"].extraNames = []


def allocate_codepoints(count: int) -> List[int]:
    """Allocate sequential Private Use Area codepoints."""
    return [PRIVATE_USE_START + i for i in range(count)]


def save_font(font: TTFont) -> None:
    """Write the merged font to disk."""
    print(f"Saving {OUTPUT_FONT_PATH} ...")
    try:
        font.save(str(OUTPUT_FONT_PATH))
    except Exception as exc:  # pragma: no cover - catastrophic failure
        exit_with_message(f"Failed to save {OUTPUT_FONT_PATH}: {exc}")


def list_adb_devices(adb_path: str) -> List[str]:
    """Return connected adb device serial numbers."""
    try:
        result = subprocess.run(
            [adb_path, "devices"],
            check=True,
            capture_output=True,
            text=True,
        )
    except subprocess.CalledProcessError as exc:
        exit_with_message(f"Unable to query adb devices: {exc}")

    serials: List[str] = []
    for line in result.stdout.splitlines()[1:]:
        if not line.strip():
            continue
        parts = line.split("\t")
        if len(parts) == 2 and parts[1] == "device":
            serials.append(parts[0])
    return serials


def run_adb_command(adb_path: str, args: List[str], env: Dict[str, str]) -> subprocess.CompletedProcess:
    """Run an adb command and return the completed process."""
    try:
        return subprocess.run([adb_path] + args, check=True, env=env, capture_output=True, text=True)
    except subprocess.CalledProcessError as exc:
        stderr = exc.stderr.strip() if exc.stderr else str(exc)
        exit_with_message(f"adb {' '.join(args)} failed: {stderr}")


def push_font_to_device(adb_path: str) -> bool:
    """Push the generated font to the connected Android device and launch settings."""
    serials = list_adb_devices(adb_path)
    if not serials:
        exit_with_message("No connected Android devices detected via adb. Connect the phone and try again.")

    if len(serials) > 1:
        print("Multiple devices detected. Using the first device. Set ANDROID_SERIAL to override.")

    env = os.environ.copy()
    env.setdefault("ANDROID_SERIAL", serials[0])

    destination = f"{ADB_DESTINATION_PATH}{OUTPUT_FONT_PATH.name}"
    print("If prompted on your phone, approve the USB debugging request to continue.")
    print(f"Pushing {OUTPUT_FONT_PATH.name} to {destination} ...")
    run_adb_command(adb_path, ["push", str(OUTPUT_FONT_PATH), destination], env)

    print("Triggering media scan ...")
    run_adb_command(
        adb_path,
        [
            "shell",
            "am",
            "broadcast",
            "-a",
            "android.intent.action.MEDIA_SCANNER_SCAN_FILE",
            "-d",
            f"file://{destination}",
        ],
        env,
    )

    print("Opening Display settings ...")
    run_adb_command(adb_path, ["shell", "am", "start", "-a", "android.settings.DISPLAY_SETTINGS"], env)

    print("Attempting to open Samsung Font settings ...")
    try:
        run_adb_command(
            adb_path,
            [
                "shell",
                "am",
                "start",
                "-n",
                "com.samsung.android.settings/com.samsung.android.settings.font.FontSettingsActivity",
            ],
            env,
        )
    except SystemExit:
        print("Samsung Font settings activity not available; open Font style manually if needed.")
    return True


def print_final_instructions() -> None:
    """Display final guidance for applying the font on the phone."""
    print("On the phone: Settings → Display → Font size and style → Font style → choose **suzifont**.")


def verify_success(push_completed: bool) -> None:
    """Confirm the font file exists and notify the user of success."""
    if push_completed and OUTPUT_FONT_PATH.is_file():
        print("Font build successful and pushed to phone")
    else:
        exit_with_message("Font build or transfer failed. suzifont-Regular.ttf was not confirmed on disk.")


def main() -> None:
    """Script entry point."""
    ensure_base_font()
    png_files = ensure_emoji_assets()
    adb_path = ensure_adb()

    font = load_base_font()
    ensure_glyph_metric_tables(font)
    create_sbix_table(font)
    strike = initialize_sbix_strike(font)

    codepoints = allocate_codepoints(len(png_files))
    embed_emoji_glyphs(font, strike, png_files, codepoints)

    update_name_records(font)
    normalize_post_table(font)

    save_font(font)

    push_completed = push_font_to_device(adb_path)
    print_final_instructions()
    verify_success(push_completed)


if __name__ == "__main__":
    main()
