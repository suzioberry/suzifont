# suzifont builder

## Prerequisites
- Android Debug Bridge (`adb`) installed and on your `PATH`.
- USB debugging enabled on your Samsung SM-S901W and the phone connected via USB.
- `Inter-Regular.ttf` copied into this directory alongside the scripts.

## Usage
Run the build and transfer workflow with:

```bash
bash finish_suzifont.sh
```

The script installs Python dependencies, builds `suzifont-Regular.ttf`, pushes it to `/sdcard/Download/`, and opens the Display settings screen over ADB.

## Notes
If the Samsung font settings page does not open automatically, navigate manually on the phone: **Settings → Display → Font size and style → Font style**, then select **suzifont**.
