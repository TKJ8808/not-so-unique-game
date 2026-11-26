# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-e8763d4668e8147c3900
"""
Neural Warfare — Live Log Viewer
==================================
A separate tkinter window that tails logs/server_commander.log in real-time.
Run alongside the server for full visibility into the AI Commander pipeline.

Usage:
    python server/log_viewer.py
"""

import os
import sys
import time
import threading
import tkinter as tk
from tkinter import scrolledtext
from collections import deque

# Path to log file
LOG_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), "data", "logs")
LOG_FILE = os.path.join(LOG_DIR, "server.jsonl")   # server v2 (server/app.py); legacy: logs/server_commander.log


class LogViewer:
    """Real-time log viewer with color-coded output and auto-scroll."""

    # Color scheme
    COLORS = {
        "DEBUG":    "#6c757d",   # gray
        "INFO":     "#00ff88",   # green
        "WARNING":  "#ffaa00",   # orange
        "ERROR":    "#ff4444",   # red
        "CRITICAL": "#ff0066",   # hot pink
    }

    EMOJI_COLORS = {
        "🟢": "#00ff88",
        "🔴": "#ff4444",
        "🧠": "#aa88ff",   # purple for LLM
        "🤖": "#00ccff",   # cyan for Qwen response
        "📋": "#ffdd44",   # yellow for parsed orders
        "📤": "#44ddff",   # light blue for sent orders
        "📡": "#88ff88",   # light green for telemetry
        "📢": "#ff8844",   # orange for broadcast
        "📚": "#88aaff",   # blue for RAG
        "🏗️": "#cccccc",
        "⚠️": "#ffaa00",
        "❌": "#ff4444",
        "❓": "#888888",
        "⏳": "#666666",
        "⏱️": "#aaaaaa",
        "🚀": "#ff6b35",
        "🏁": "#00ff88",
        "🎮": "#ff66cc",
    }

    def __init__(self):
        self.root = tk.Tk()
        self.root.title("🧠 Neural Warfare — AI Commander Log Viewer")
        self.root.geometry("1100x700")
        self.root.configure(bg="#0a0a1a")
        self.root.minsize(600, 400)

        # Try to set icon (won't crash if it fails)
        try:
            self.root.iconname("Neural Warfare Logs")
        except Exception:
            pass

        self._build_ui()
        self._file_pos = 0
        self._line_count = 0
        self._running = True
        self._auto_scroll = True

        # Start file watcher thread
        self._watcher = threading.Thread(target=self._watch_file, daemon=True)
        self._watcher.start()

        # Periodic UI update
        self.root.after(100, self._process_queue)

        # Queue for thread-safe log delivery
        self._queue: deque = deque(maxlen=5000)

    def _build_ui(self):
        # Header
        header_frame = tk.Frame(self.root, bg="#1a1a2e", pady=8)
        header_frame.pack(fill=tk.X)

        title = tk.Label(
            header_frame,
            text="🧠 NEURAL WARFARE — AI COMMANDER LOG VIEWER",
            font=("Consolas", 14, "bold"),
            fg="#ff6b35",
            bg="#1a1a2e",
        )
        title.pack(side=tk.LEFT, padx=15)

        # Status indicator
        self._status_label = tk.Label(
            header_frame,
            text="● WATCHING",
            font=("Consolas", 10),
            fg="#00ff88",
            bg="#1a1a2e",
        )
        self._status_label.pack(side=tk.RIGHT, padx=15)

        # Line count
        self._count_label = tk.Label(
            header_frame,
            text="Lines: 0",
            font=("Consolas", 10),
            fg="#888888",
            bg="#1a1a2e",
        )
        self._count_label.pack(side=tk.RIGHT, padx=15)

        # Log text area
        self.text_area = scrolledtext.ScrolledText(
            self.root,
            wrap=tk.WORD,
            font=("Consolas", 11),
            bg="#0a0a1a",
            fg="#e0e0e0",
            insertbackground="#ff6b35",
            selectbackground="#2a2a4e",
            borderwidth=0,
            highlightthickness=0,
            padx=10,
            pady=5,
        )
        self.text_area.pack(fill=tk.BOTH, expand=True, padx=5, pady=(0, 5))
        self.text_area.config(state=tk.DISABLED)

        # Configure color tags
        for level, color in self.COLORS.items():
            self.text_area.tag_configure(f"level_{level}", foreground=color)

        # Special tags for different log types
        self.text_area.tag_configure("timestamp", foreground="#555577")
        self.text_area.tag_configure("separator", foreground="#333355")
        self.text_area.tag_configure("highlight", foreground="#ff6b35", font=("Consolas", 11, "bold"))
        self.text_area.tag_configure("llm", foreground="#aa88ff")
        self.text_area.tag_configure("orders", foreground="#ffdd44")
        self.text_area.tag_configure("sent", foreground="#44ddff")
        self.text_area.tag_configure("telemetry", foreground="#88ff88")
        self.text_area.tag_configure("error", foreground="#ff4444", font=("Consolas", 11, "bold"))
        self.text_area.tag_configure("connected", foreground="#00ff88", font=("Consolas", 11, "bold"))
        self.text_area.tag_configure("disconnected", foreground="#ff4444", font=("Consolas", 11, "bold"))
        self.text_area.tag_configure("broadcast", foreground="#ff8844")
        self.text_area.tag_configure("startup", foreground="#ff6b35", font=("Consolas", 11, "bold"))

        # Bottom controls
        controls = tk.Frame(self.root, bg="#1a1a2e", pady=5)
        controls.pack(fill=tk.X)

        self._scroll_var = tk.BooleanVar(value=True)
        scroll_check = tk.Checkbutton(
            controls,
            text="Auto-scroll",
            variable=self._scroll_var,
            font=("Consolas", 10),
            fg="#aaaaaa",
            bg="#1a1a2e",
            selectcolor="#0a0a1a",
            activebackground="#1a1a2e",
            activeforeground="#ffffff",
            command=self._toggle_scroll,
        )
        scroll_check.pack(side=tk.LEFT, padx=15)

        clear_btn = tk.Button(
            controls,
            text="Clear",
            font=("Consolas", 10),
            fg="#ffffff",
            bg="#333355",
            activebackground="#444466",
            activeforeground="#ffffff",
            borderwidth=0,
            padx=12,
            pady=3,
            command=self._clear_logs,
        )
        clear_btn.pack(side=tk.RIGHT, padx=15)

        log_path_label = tk.Label(
            controls,
            text=f"📁 {LOG_FILE}",
            font=("Consolas", 9),
            fg="#555577",
            bg="#1a1a2e",
        )
        log_path_label.pack(side=tk.LEFT, padx=15)

    def _toggle_scroll(self):
        self._auto_scroll = self._scroll_var.get()

    def _clear_logs(self):
        self.text_area.config(state=tk.NORMAL)
        self.text_area.delete(1.0, tk.END)
        self.text_area.config(state=tk.DISABLED)
        self._line_count = 0
        self._count_label.config(text="Lines: 0")

    def _get_line_tag(self, line: str) -> str:
        """Determine the color tag for a log line based on content."""
        # Check log level
        if "| ERROR" in line or "| CRITICAL" in line or "❌" in line:
            return "error"
        if "Connected!" in line or "🟢" in line:
            return "connected"
        if "Disconnected" in line or "🔴" in line:
            return "disconnected"
        if "🧠" in line or "PROMPT>>>" in line:
            return "llm"
        if "🤖" in line or "RESPONSE>>>" in line:
            return "llm"
        if "📋" in line or "Parsed orders" in line:
            return "orders"
        if "📤" in line or "Sent" in line:
            return "sent"
        if "📡" in line or "Telemetry" in line:
            return "telemetry"
        if "📢" in line or "CMD:" in line:
            return "broadcast"
        if "🚀" in line or "====" in line:
            return "startup"
        if "⚠️" in line or "| WARNING" in line:
            return "level_WARNING"
        if "| DEBUG" in line or "⏳" in line:
            return "level_DEBUG"

        return "level_INFO"

    def _watch_file(self):
        """Background thread that tails the log file."""
        # Wait for log file to exist
        while self._running and not os.path.exists(LOG_FILE):
            self._queue.append(("[VIEWER] Waiting for log file to be created...\n", "level_DEBUG"))
            time.sleep(2.0)

        if not self._running:
            return

        self._queue.append(("[VIEWER] Log file found — streaming...\n\n", "connected"))

        try:
            with open(LOG_FILE, "r", encoding="utf-8", errors="replace") as f:
                # Read existing content first
                existing = f.read()
                if existing:
                    for line in existing.splitlines():
                        tag = self._get_line_tag(line)
                        self._queue.append((line + "\n", tag))

                # Now tail for new lines
                while self._running:
                    line = f.readline()
                    if line:
                        tag = self._get_line_tag(line)
                        self._queue.append((line, tag))
                    else:
                        time.sleep(0.2)  # Poll interval

        except Exception as e:
            self._queue.append((f"[VIEWER ERROR] {e}\n", "error"))

    def _process_queue(self):
        """Process queued log lines in the main thread (tkinter is not thread-safe)."""
        batch_size = 50  # Process up to 50 lines per tick to stay responsive
        lines_added = 0

        while self._queue and lines_added < batch_size:
            text, tag = self._queue.popleft()
            self.text_area.config(state=tk.NORMAL)
            self.text_area.insert(tk.END, text, tag)
            self.text_area.config(state=tk.DISABLED)
            self._line_count += 1
            lines_added += 1

        if lines_added > 0:
            self._count_label.config(text=f"Lines: {self._line_count}")
            if self._auto_scroll:
                self.text_area.see(tk.END)

        # Schedule next check
        if self._running:
            self.root.after(100, self._process_queue)

    def run(self):
        """Start the viewer."""
        # Initial message
        self._queue.append(("=" * 60 + "\n", "startup"))
        self._queue.append(("  🧠 NEURAL WARFARE — AI COMMANDER LOG VIEWER\n", "startup"))
        self._queue.append(("=" * 60 + "\n\n", "startup"))
        self._queue.append((f"  Log file: {LOG_FILE}\n", "level_DEBUG"))
        self._queue.append((f"  Started at: {time.strftime('%Y-%m-%d %H:%M:%S')}\n\n", "level_DEBUG"))

        try:
            self.root.mainloop()
        finally:
            self._running = False


def main():
    # Ensure logs directory exists
    os.makedirs(LOG_DIR, exist_ok=True)

    # Create and start viewer
    viewer = LogViewer()
    viewer.run()


if __name__ == "__main__":
    main()
