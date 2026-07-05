"""
Video to Picture Converter
---------------------------
A minimal, functional desktop app built with CustomTkinter that extracts
frames from a video using ffmpeg.

Requirements:
    pip install customtkinter
    ffmpeg must be installed and available on your system PATH
    (download: https://ffmpeg.org/download.html)

Run:
    python video_to_image_converter.py
"""

import os
import re
import shutil
import subprocess
import threading
from tkinter import filedialog, messagebox

import customtkinter as ctk

ctk.set_appearance_mode("system")
ctk.set_default_color_theme("blue")


class VideoToImageApp(ctk.CTk):
    def __init__(self):
        super().__init__()

        self.title("Video to Picture Converter")
        self.geometry("640x640")
        self.minsize(560, 560)

        self.video_path = ""
        self.output_dir = ""
        self.ffmpeg_process = None
        self.total_duration = None  # seconds, filled in after probing the video

        self._build_ui()
        self._check_ffmpeg()

    # ------------------------------------------------------------------ UI
    def _build_ui(self):
        pad = 12

        # ---- File selection -------------------------------------------------
        file_frame = ctk.CTkFrame(self)
        file_frame.pack(fill="x", padx=pad, pady=(pad, 6))

        ctk.CTkLabel(file_frame, text="Video file", font=ctk.CTkFont(weight="bold")).pack(
            anchor="w", padx=10, pady=(10, 0)
        )
        row = ctk.CTkFrame(file_frame, fg_color="transparent")
        row.pack(fill="x", padx=10, pady=(4, 10))
        self.video_entry = ctk.CTkEntry(row, placeholder_text="No file selected")
        self.video_entry.pack(side="left", fill="x", expand=True, padx=(0, 8))
        ctk.CTkButton(row, text="Browse", width=90, command=self.select_video).pack(side="left")

        # ---- Output folder ---------------------------------------------------
        out_row = ctk.CTkFrame(file_frame, fg_color="transparent")
        out_row.pack(fill="x", padx=10, pady=(0, 10))
        self.output_entry = ctk.CTkEntry(out_row, placeholder_text="Output folder (defaults next to video)")
        self.output_entry.pack(side="left", fill="x", expand=True, padx=(0, 8))
        ctk.CTkButton(out_row, text="Browse", width=90, command=self.select_output_dir).pack(side="left")

        # ---- Options panel ----------------------------------------------------
        options_frame = ctk.CTkFrame(self)
        options_frame.pack(fill="x", padx=pad, pady=6)

        ctk.CTkLabel(options_frame, text="Extraction options", font=ctk.CTkFont(weight="bold")).pack(
            anchor="w", padx=10, pady=(10, 6)
        )

        self.mode_var = ctk.StringVar(value="interval")
        modes = [
            ("Single frame at a timestamp", "single"),
            ("Every N seconds", "interval"),
            ("Every N frames", "frame_step"),
            ("All frames", "all"),
        ]
        mode_row = ctk.CTkFrame(options_frame, fg_color="transparent")
        mode_row.pack(fill="x", padx=10)
        for text, value in modes:
            ctk.CTkRadioButton(
                mode_row, text=text, variable=self.mode_var, value=value, command=self._refresh_mode_fields
            ).pack(anchor="w", pady=2)

        # dynamic sub-fields (timestamp / interval / frame step)
        self.dynamic_frame = ctk.CTkFrame(options_frame, fg_color="transparent")
        self.dynamic_frame.pack(fill="x", padx=10, pady=(8, 4))

        self.timestamp_entry = self._labeled_entry(self.dynamic_frame, "Timestamp (HH:MM:SS or seconds):", "00:00:05")
        self.interval_entry = self._labeled_entry(self.dynamic_frame, "Interval (seconds):", "1")
        self.frame_step_entry = self._labeled_entry(self.dynamic_frame, "Frame step (e.g. 30 = every 30th frame):", "30")

        # optional time range (applies to interval / frame_step / all modes)
        range_row = ctk.CTkFrame(options_frame, fg_color="transparent")
        range_row.pack(fill="x", padx=10, pady=(6, 4))
        self.range_enabled = ctk.CTkCheckBox(range_row, text="Limit to a time range", command=self._toggle_range)
        self.range_enabled.pack(anchor="w")
        self.range_fields = ctk.CTkFrame(range_row, fg_color="transparent")
        self.start_entry = self._labeled_entry(self.range_fields, "Start (HH:MM:SS):", "00:00:00", side="left")
        self.end_entry = self._labeled_entry(self.range_fields, "End (HH:MM:SS):", "00:00:10", side="left")

        # ---- Output settings ----------------------------------------------------
        out_settings = ctk.CTkFrame(self)
        out_settings.pack(fill="x", padx=pad, pady=6)
        ctk.CTkLabel(out_settings, text="Output settings", font=ctk.CTkFont(weight="bold")).pack(
            anchor="w", padx=10, pady=(10, 6)
        )

        fmt_row = ctk.CTkFrame(out_settings, fg_color="transparent")
        fmt_row.pack(fill="x", padx=10, pady=4)
        ctk.CTkLabel(fmt_row, text="Image format:").pack(side="left")
        self.format_var = ctk.StringVar(value="jpg")
        ctk.CTkOptionMenu(fmt_row, values=["jpg", "png", "bmp", "webp"], variable=self.format_var).pack(
            side="left", padx=(8, 20)
        )
        ctk.CTkLabel(fmt_row, text="JPEG quality (2=best, 31=worst):").pack(side="left")
        self.quality_entry = ctk.CTkEntry(fmt_row, width=50)
        self.quality_entry.insert(0, "3")
        self.quality_entry.pack(side="left", padx=8)

        size_row = ctk.CTkFrame(out_settings, fg_color="transparent")
        size_row.pack(fill="x", padx=10, pady=(0, 10))
        self.resize_enabled = ctk.CTkCheckBox(size_row, text="Resize output", command=self._toggle_resize)
        self.resize_enabled.pack(side="left")
        self.width_entry = ctk.CTkEntry(size_row, width=70, placeholder_text="Width")
        self.height_entry = ctk.CTkEntry(size_row, width=70, placeholder_text="Height (-1 = auto)")
        self.width_entry.pack(side="left", padx=(10, 4))
        self.height_entry.pack(side="left")
        self.width_entry.configure(state="disabled")
        self.height_entry.configure(state="disabled")

        # ---- Progress + actions ----------------------------------------------------
        action_frame = ctk.CTkFrame(self)
        action_frame.pack(fill="x", padx=pad, pady=6)

        self.progress_bar = ctk.CTkProgressBar(action_frame)
        self.progress_bar.set(0)
        self.progress_bar.pack(fill="x", padx=10, pady=(10, 6))

        btn_row = ctk.CTkFrame(action_frame, fg_color="transparent")
        btn_row.pack(fill="x", padx=10, pady=(0, 10))
        self.convert_btn = ctk.CTkButton(btn_row, text="Convert", command=self.start_conversion)
        self.convert_btn.pack(side="left")
        self.cancel_btn = ctk.CTkButton(
            btn_row, text="Cancel", fg_color="#a83232", hover_color="#7a2424",
            command=self.cancel_conversion, state="disabled"
        )
        self.cancel_btn.pack(side="left", padx=8)
        self.open_folder_btn = ctk.CTkButton(btn_row, text="Open output folder", command=self.open_output_folder)
        self.open_folder_btn.pack(side="right")

        # ---- Log ----------------------------------------------------
        self.log_box = ctk.CTkTextbox(self, height=140)
        self.log_box.pack(fill="both", expand=True, padx=pad, pady=(6, pad))
        self.log_box.configure(state="disabled")

        self._refresh_mode_fields()

    def _labeled_entry(self, parent, label, placeholder, side="top"):
        frame = ctk.CTkFrame(parent, fg_color="transparent")
        frame.pack(side=side, fill="x" if side == "top" else "y", padx=(0, 10) if side == "left" else 0, pady=2)
        ctk.CTkLabel(frame, text=label).pack(anchor="w")
        entry = ctk.CTkEntry(frame, placeholder_text=placeholder)
        entry.pack(fill="x")
        return entry

    def _refresh_mode_fields(self):
        mode = self.mode_var.get()
        self.timestamp_entry.master.pack_forget()
        self.interval_entry.master.pack_forget()
        self.frame_step_entry.master.pack_forget()
        if mode == "single":
            self.timestamp_entry.master.pack(fill="x")
        elif mode == "interval":
            self.interval_entry.master.pack(fill="x")
        elif mode == "frame_step":
            self.frame_step_entry.master.pack(fill="x")
        # "all" mode has no extra field

    def _toggle_range(self):
        if self.range_enabled.get():
            self.range_fields.pack(fill="x", pady=(4, 0))
        else:
            self.range_fields.pack_forget()

    def _toggle_resize(self):
        state = "normal" if self.resize_enabled.get() else "disabled"
        self.width_entry.configure(state=state)
        self.height_entry.configure(state=state)

    # ------------------------------------------------------------ actions
    def _check_ffmpeg(self):
        if shutil.which("ffmpeg") is None:
            self.log("WARNING: ffmpeg was not found on your system PATH.")
            self.log("Install it from https://ffmpeg.org/download.html and restart the app.")

    def select_video(self):
        path = filedialog.askopenfilename(
            title="Select a video file",
            filetypes=[("Video files", "*.mp4 *.mov *.mkv *.avi *.webm *.flv *.wmv"), ("All files", "*.*")],
        )
        if path:
            self.video_path = path
            self.video_entry.delete(0, "end")
            self.video_entry.insert(0, path)

    def select_output_dir(self):
        path = filedialog.askdirectory(title="Select output folder")
        if path:
            self.output_dir = path
            self.output_entry.delete(0, "end")
            self.output_entry.insert(0, path)

    def open_output_folder(self):
        target = self.output_dir or (os.path.dirname(self.video_path) if self.video_path else "")
        if not target or not os.path.isdir(target):
            messagebox.showinfo("No folder yet", "Pick a video and run a conversion first.")
            return
        if os.name == "nt":
            os.startfile(target)  # noqa: E501  (Windows-only convenience call)
        elif shutil.which("open"):
            subprocess.Popen(["open", target])
        elif shutil.which("xdg-open"):
            subprocess.Popen(["xdg-open", target])

    def log(self, message):
        self.log_box.configure(state="normal")
        self.log_box.insert("end", message + "\n")
        self.log_box.see("end")
        self.log_box.configure(state="disabled")

    # ---------------------------------------------------------- conversion
    def start_conversion(self):
        if not self.video_path:
            messagebox.showwarning("No video selected", "Please choose a video file first.")
            return
        if not os.path.isfile(self.video_path):
            messagebox.showerror("File not found", "The selected video file no longer exists.")
            return
        if shutil.which("ffmpeg") is None:
            messagebox.showerror("ffmpeg not found", "ffmpeg must be installed and on your PATH.")
            return

        out_dir = self.output_entry.get().strip() or os.path.join(
            os.path.dirname(self.video_path),
            os.path.splitext(os.path.basename(self.video_path))[0] + "_frames",
        )
        os.makedirs(out_dir, exist_ok=True)
        self.output_dir = out_dir

        try:
            cmd = self._build_ffmpeg_command(out_dir)
        except ValueError as e:
            messagebox.showerror("Invalid options", str(e))
            return

        self.log("Running: " + " ".join(cmd))
        self.progress_bar.set(0)
        self.convert_btn.configure(state="disabled")
        self.cancel_btn.configure(state="normal")

        thread = threading.Thread(target=self._run_ffmpeg, args=(cmd,), daemon=True)
        thread.start()

    def _build_ffmpeg_command(self, out_dir):
        mode = self.mode_var.get()
        fmt = self.format_var.get()
        cmd = ["ffmpeg", "-y", "-hide_banner"]

        # time range trimming (applies before the -i for fast seek when possible)
        if self.range_enabled.get():
            start = self.start_entry.get().strip()
            if start:
                cmd += ["-ss", start]

        cmd += ["-i", self.video_path]

        if self.range_enabled.get():
            end = self.end_entry.get().strip()
            if end:
                cmd += ["-to", end]

        vf_filters = []

        if mode == "single":
            ts = self.timestamp_entry.get().strip() or "00:00:05"
            # single frame: re-seek precisely and grab exactly one frame
            cmd = ["ffmpeg", "-y", "-hide_banner", "-ss", ts, "-i", self.video_path, "-frames:v", "1"]
        elif mode == "interval":
            interval = self.interval_entry.get().strip() or "1"
            try:
                interval_val = float(interval)
                if interval_val <= 0:
                    raise ValueError
            except ValueError:
                raise ValueError("Interval must be a positive number of seconds.")
            vf_filters.append(f"fps=1/{interval_val}")
        elif mode == "frame_step":
            step = self.frame_step_entry.get().strip() or "30"
            if not step.isdigit() or int(step) <= 0:
                raise ValueError("Frame step must be a positive whole number.")
            vf_filters.append(f"select='not(mod(n\\,{step}))'")
            cmd += ["-vsync", "vfr"]
        # "all" mode needs no extra filter

        if self.resize_enabled.get():
            width = self.width_entry.get().strip() or "-1"
            height = self.height_entry.get().strip() or "-1"
            if not (self._is_int(width) and self._is_int(height)):
                raise ValueError("Width/height must be whole numbers (use -1 to keep aspect ratio).")
            vf_filters.append(f"scale={width}:{height}")

        if vf_filters:
            cmd += ["-vf", ",".join(vf_filters)]

        if fmt == "jpg":
            quality = self.quality_entry.get().strip() or "3"
            if not quality.isdigit() or not (1 <= int(quality) <= 31):
                raise ValueError("JPEG quality must be a whole number between 2 and 31.")
            cmd += ["-q:v", quality]

        pattern = "frame_%05d." + fmt
        cmd.append(os.path.join(out_dir, pattern))
        return cmd

    @staticmethod
    def _is_int(value):
        try:
            int(value)
            return True
        except ValueError:
            return False

    def _run_ffmpeg(self, cmd):
        try:
            self.ffmpeg_process = subprocess.Popen(
                cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                text=True, bufsize=1, universal_newlines=True,
            )
            duration = None
            for line in self.ffmpeg_process.stdout:
                line = line.strip()
                if not line:
                    continue
                if duration is None:
                    dur_match = re.search(r"Duration:\s*(\d+):(\d+):(\d+\.\d+)", line)
                    if dur_match:
                        h, m, s = dur_match.groups()
                        duration = int(h) * 3600 + int(m) * 60 + float(s)
                time_match = re.search(r"time=(\d+):(\d+):(\d+\.\d+)", line)
                if time_match and duration:
                    h, m, s = time_match.groups()
                    current = int(h) * 3600 + int(m) * 60 + float(s)
                    self.after(0, self.progress_bar.set, min(current / duration, 1.0))
                if "frame=" in line or "error" in line.lower():
                    self.after(0, self.log, line)

            self.ffmpeg_process.wait()
            success = self.ffmpeg_process.returncode == 0
            self.after(0, self._on_conversion_done, success)
        except Exception as exc:
            self.after(0, self.log, f"Error: {exc}")
            self.after(0, self._on_conversion_done, False)

    def _on_conversion_done(self, success):
        self.convert_btn.configure(state="normal")
        self.cancel_btn.configure(state="disabled")
        self.ffmpeg_process = None
        if success:
            self.progress_bar.set(1)
            self.log("Done! Frames saved to: " + self.output_dir)
            messagebox.showinfo("Conversion complete", f"Frames saved to:\n{self.output_dir}")
        else:
            self.log("Conversion failed or was cancelled.")

    def cancel_conversion(self):
        if self.ffmpeg_process and self.ffmpeg_process.poll() is None:
            self.ffmpeg_process.terminate()
            self.log("Cancelling...")


if __name__ == "__main__":
    app = VideoToImageApp()
    app.mainloop()
