# Video to Picture Converter

A minimal desktop app (CustomTkinter + ffmpeg) that extracts frames from a video.

## Setup

1. Install ffmpeg and make sure it's on your PATH:
   - **Windows**: https://ffmpeg.org/download.html (or `winget install ffmpeg`)
   - **macOS**: `brew install ffmpeg`
   - **Linux**: `sudo apt install ffmpeg`
2. Install the Python dependency:
   ```bash
   pip install customtkinter
   ```
3. Run the app:
   ```bash
   python video_to_image_converter.py
   ```

## Using it

1. **Browse** to pick your video file.
2. Optionally pick an output folder (defaults to a `<video_name>_frames` folder next to the video).
3. Choose an extraction mode:
   - **Single frame at a timestamp** — grab one exact frame (e.g. for a thumbnail)
   - **Every N seconds** — e.g. one frame every 2 seconds
   - **Every N frames** — e.g. every 30th frame
   - **All frames** — every single frame in the video
4. Optionally limit to a time range, resize the output, and set image format/quality.
5. Click **Convert**. Progress and ffmpeg logs show live; you can **Cancel** mid-run.
6. Click **Open output folder** when done.

## Notes
- JPEG quality: 2 = best/largest files, 31 = worst/smallest files (ffmpeg's `-q:v` scale).
- "Every N frames" uses ffmpeg's `select` filter, which decodes every frame (slower on long videos) — "Every N seconds" is much faster for sparse sampling.
