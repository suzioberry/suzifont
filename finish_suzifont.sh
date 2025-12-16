#!/usr/bin/env bash
# Build the suzifont font, push it to a connected Android device, and guide the user.

set -euo pipefail

# Ensure python3 is available.
if ! command -v python3 >/dev/null 2>&1; then
  echo "Error: python3 is required but was not found in PATH." >&2
  exit 1
fi

# Record and show which python interpreter will be used.
PYTHON_BIN="$(command -v python3)"
echo "Using python: ${PYTHON_BIN}"

# Install required Python dependencies.
"${PYTHON_BIN}" -m pip install fonttools pillow

# Verify adb is available so the font can be pushed to the phone.
if ! command -v adb >/dev/null 2>&1; then
  echo "Error: adb not found. Install Android Platform Tools (e.g., brew install --cask android-platform-tools) and ensure adb is on your PATH." >&2
  exit 1
fi

# Clone the emoji assets if they are missing.
if [ ! -d emoji_images ]; then
  git clone --depth=1 https://github.com/cj1128/emoji-images emoji_images
fi

# Check that the base Inter Regular font is present.
if [ ! -f Inter-Regular.ttf ]; then
  echo "Error: Inter-Regular.ttf is missing from the current directory." >&2
  exit 1
fi

# Run the Python build script to create and push the font.
"${PYTHON_BIN}" build_suzifont.py

# Final instructions to the user after the build completes.
echo "Done. Font built and pushed to phone. On your phone: Settings → Display → Font size and style → Font style → select 'suzifont'."
