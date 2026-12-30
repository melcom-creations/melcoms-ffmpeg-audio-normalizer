"""
gui.py
Tkinter application shell, queue management, and background task routing.
"""

import tkinter as tk
from tkinter import filedialog, messagebox, ttk
import os
import subprocess
import webbrowser
import datetime
import threading
import winsound
import re
import json
import random
from queue import Queue, Empty
from typing import Optional

from constants import *
import core
import i18n
import theme
from audio import FFMpegProcessor
import utils
import dialogs
import update_checker
from player import AudioPlayer
from widgets import TreeviewTooltip, HoverTooltip, AudioVisualizer
from profiles import save_profile, load_profile, reset_profile_to_defaults
from normalization_results import valid_targets, valid_encoder_headroom, NormalizationResult
from results_dialog import ResultsDialog
from analysis import parse_analysis
from analysis_results import AnalysisResult
from analysis_results_dialog import AnalysisResultsDialog
from file_renaming import InvalidFileName, rename_file, rename_target
from layout import (LayoutController, ScrollableSettings, ThemedPanedWindow, WindowLayout,
                    MIN_FILES_WIDTH, MIN_SETTINGS_WIDTH, MIN_TOP_HEIGHT, MIN_LOG_HEIGHT)

try:
    from tkinterdnd2 import DND_FILES
except Exception:
    DND_FILES = None

get_text = i18n.get_text
config = core.app_config


class AudioNormalizerApp:
    """Main Tkinter controller for the audio normalizer interface, queue, playback, and background jobs."""
    def __init__(self, root):
        """Initializes the main application window and connects the core managers."""
        self.root = root
        
        icon_path = os.path.join(core.get_base_path(), "favicon", "melcom.ico")
        if not os.path.exists(icon_path):
            icon_path = os.path.join(core.get_base_path(), "custom", "favicon", "melcom.ico")
        if os.path.exists(icon_path):
            try:
                self.root.iconbitmap(icon_path)
            except Exception:
                pass

        self.file_list = []
        self.is_cancelled = False
        self.cancel_event = threading.Event()
        self.operation_var = tk.StringVar(value="normalize")
        self._controls_enabled = True
        self.normalization_results = []
        self.analysis_results = []
        self.results_window = None
        self.verify_output_var = tk.BooleanVar(value=config.verify_output)
        self.encoder_headroom_var = tk.StringVar(value=str(DEFAULT_ENCODER_HEADROOM_DB))

        self.gui_queue = Queue()
        self.player = AudioPlayer(config.ffmpeg_path, self.gui_queue)
        self.current_track_index = -1

        self.is_processing = False
        self.spinner_frames = ["⏳", "⌛"]
        self.spinner_idx = 0

        self.col_duration_visible = tk.BooleanVar(value=True)
        self.col_format_visible = tk.BooleanVar(value=True)
        self.col_samplerate_visible = tk.BooleanVar(value=True)

        self.current_norm_process: Optional[subprocess.Popen] = None
        self.task_generation = 0
        self.current_task_id = None
        self.current_task_type = None
        self.active_task_total = 0
        self.progress_mode_switched = False

        self.current_playback_file = ""
        self._playback_stop_requested = False
        self._playback_suppress_finish = False
        self._playback_error_received = False
        self._update_check_in_progress = False

        self._status_hover_active = False
        self._status_state = ("status_program_start_no_files", {})

        self.options_window = None
        self.about_window = None
        self.inspector_window = None
        self.album_metadata_window = None
        self.rename_window = None

        self.setup_styles()
        self.create_widgets()
        self.apply_language()
        self.process_gui_queue()
        self.root.after(UPDATE_CHECK_STARTUP_DELAY_MS, self._run_automatic_update_check)

    def setup_styles(self):
        """Applies the selected theme and refreshes dependent style state."""
        self.style = ttk.Style()
        self.style.theme_use('clam')

        theme_mode = getattr(config, "theme_mode", "light")
        if theme_mode not in THEME_MODES_LIST:
            theme_mode = DEFAULT_THEME_MODE
            config.theme_mode = theme_mode
            config.save_options()

        self.colors = theme.apply_theme(self.style, self.root, theme_mode)
        for name in ("workspace_panes", "top_panes"):
            if hasattr(self, name):
                getattr(self, name).set_colors(self.colors)
        if hasattr(self, "settings_scroll"):
            self.settings_scroll.set_colors(self.colors)

    def create_widgets(self):
        """Builds the main window layout and wires the primary controls."""
        self.root.title(f"{get_text('app_title')} v{VERSION} - {EDITION_NAME}")
        window_layout = config.window_layout.fitted(self.root.winfo_screenwidth(), self.root.winfo_screenheight())
        self.root.geometry(f"{window_layout.width}x{window_layout.height}")
        self.root.minsize(min(1200, window_layout.width), min(650, window_layout.height))

        self.root.bind("<F1>", self.open_help_file)

        self.main_frame = ttk.Frame(self.root, padding=GUI_PADY, style="TFrame")
        self.main_frame.pack(fill=tk.BOTH, expand=True)
        self.help_measure_label = ttk.Label(self.main_frame, style="TLabel")

        self.workspace_panes = ThemedPanedWindow(self.main_frame, orient=tk.VERTICAL, colors=self.colors)
        self.workspace_panes.pack(fill=tk.BOTH, expand=True, padx=GUI_PADX, pady=GUI_PADY)
        self.top_panes = ThemedPanedWindow(self.workspace_panes, orient=tk.HORIZONTAL, colors=self.colors)
        self.workspace_panes.add(self.top_panes, minsize=MIN_TOP_HEIGHT, stretch="always")
        top_frame = self.top_panes

        self.file_frame = ttk.LabelFrame(top_frame, text=get_text("file_selection_group"), style="TLabelframe")
        self.file_frame.configure(width=610)
        top_frame.add(self.file_frame, minsize=MIN_FILES_WIDTH, stretch="never", width=window_layout.files_width)
        self.file_frame.grid_propagate(False)
        self.file_frame.columnconfigure(0, weight=1)
        self.file_frame.rowconfigure(0, weight=1)

        self.file_listbox = ttk.Treeview(
            self.file_frame, 
            columns=("filename", "duration", "format", "samplerate"), 
            show="headings", 
            selectmode="extended", 
            height=6
        )
        self.file_listbox.heading("filename", text=get_text("file_list_header_filename"))
        self.file_listbox.heading("duration", text=get_text("file_list_header_duration"))
        self.file_listbox.heading("format", text=get_text("file_list_header_format"))
        self.file_listbox.heading("samplerate", text=get_text("file_list_header_samplerate"))

        self.file_listbox.column("filename", anchor="w", width=260)
        self.file_listbox.column("duration", anchor="center", width=90, stretch=False)
        self.file_listbox.column("format", anchor="center", width=80, stretch=False)
        self.file_listbox.column("samplerate", anchor="center", width=120, stretch=False)

        self.file_listbox.grid(row=0, column=0, columnspan=2, sticky="nsew", pady=(8, 10))

        self.empty_queue_label = tk.Label(
            self.file_frame,
            text=get_text("empty_queue_placeholder"),
            fg=self.colors["disabled_fg"],
            bg=self.colors["entry_bg"],
            font=("Segoe UI", 10, "italic")
        )
        self.empty_queue_label.place(relx=0.5, rely=0.42, anchor="center")

        self.file_listbox.bind("<Delete>", self.remove_selected_files)
        self.file_listbox.bind("<F2>", self.rename_selected_file)
        self.file_listbox.bind("<Control-a>", self.select_all_files)
        self.file_listbox.bind("<Control-d>", self.clear_file_selection)
        self.file_listbox.bind("<<TreeviewSelect>>", self.update_player_button_states)
        self.file_listbox.bind("<Button-3>", self.show_context_menu)
        self.file_listbox.bind("<Double-1>", self.open_inspector)
        self.file_tooltip = TreeviewTooltip(self.file_listbox)
        self.file_listbox.bind("<Motion>", self._on_treeview_hover)
        self.file_listbox.bind("<Leave>", lambda e: self.file_tooltip.hide())
        self.file_listbox.bind("<ButtonRelease-1>", self._on_treeview_release, add="+")
        self.file_listbox.bind("<Configure>", self._reset_treeview_layout, add="+")

        self._init_drag_and_drop()

        list_scrollbar = ttk.Scrollbar(self.file_frame, orient="vertical", command=self.file_listbox.yview)
        list_scrollbar.grid(row=0, column=2, sticky="ns", pady=(8, 10))
        self.file_listbox.config(yscrollcommand=list_scrollbar.set)

        file_button_frame = ttk.Frame(self.file_frame, style="TFrame")
        file_button_frame.grid(row=1, column=0, columnspan=2, sticky="ew")

        self.add_files_button = ttk.Button(file_button_frame, text=get_text("add_files_button"), command=self.add_files)
        self.add_folder_button = ttk.Button(file_button_frame, text=get_text("add_folder_button"), command=self.add_folder)
        self.remove_files_button = ttk.Button(file_button_frame, text=get_text("remove_files_button"), command=self.remove_selected_files)

        self.info_button = ttk.Button(file_button_frame, text="ℹ", command=self.open_inspector, width=4, state=tk.DISABLED)

        self.info_button.bind("<Enter>", self._on_info_button_enter)
        self.info_button.bind("<Motion>", self._on_info_button_motion)
        self.info_button.bind("<Leave>", self._on_info_button_leave)

        self.add_files_button.pack(side=tk.LEFT, expand=True, fill=tk.X, padx=2)
        self.add_folder_button.pack(side=tk.LEFT, expand=True, fill=tk.X, padx=2)
        self.remove_files_button.pack(side=tk.LEFT, expand=True, fill=tk.X, padx=2)
        self.info_button.pack(side=tk.LEFT, padx=2)

        ttk.Separator(self.file_frame, orient='horizontal').grid(row=2, column=0, columnspan=3, sticky='ew', pady=5)

        player_frame = ttk.Frame(self.file_frame, style="TFrame")
        player_frame.grid(row=3, column=0, columnspan=2, sticky='ew')
        player_frame.columnconfigure(0, weight=1)
        player_frame.columnconfigure(1, weight=1)
        player_frame.columnconfigure(2, weight=1)

        self.time_label_var = tk.StringVar(value="00:00:00 / 00:00:00")
        time_label = ttk.Label(player_frame, textvariable=self.time_label_var, font=("Courier", 10))
        time_label.grid(row=0, column=0, sticky='w', padx=5)

        controls_subframe = ttk.Frame(player_frame, style="TFrame")
        controls_subframe.grid(row=0, column=1)

        self.play_button = ttk.Button(controls_subframe, text="▶", command=self.play_audio, width=4)
        self.pause_button = ttk.Button(controls_subframe, text="⏸", command=self.pause_audio, width=4)
        self.stop_button = ttk.Button(controls_subframe, text="■", command=self.stop_audio, width=4)
        self.play_button.pack(side=tk.LEFT, padx=5)
        self.pause_button.pack(side=tk.LEFT, padx=5)
        self.stop_button.pack(side=tk.LEFT)

        nav_subframe = ttk.Frame(player_frame, style="TFrame")
        nav_subframe.grid(row=0, column=2, sticky='e')

        self.prev_button = ttk.Button(nav_subframe, text="«", command=self.play_previous, width=4)
        self.next_button = ttk.Button(nav_subframe, text="»", command=self.play_next, width=4)
        self.prev_button.pack(side=tk.LEFT, padx=5)
        self.next_button.pack(side=tk.LEFT)

        self.player_progress = ttk.Progressbar(player_frame, orient="horizontal", mode="determinate")
        self.player_progress.grid(row=1, column=0, columnspan=3, sticky="ew", pady=(8, 2), padx=5)

        self.player_progress.bind("<ButtonRelease-1>", self.seek_audio)
        self.player_progress.bind("<Enter>", lambda e: self.player_progress.config(cursor="hand2"))
        self.player_progress.bind("<Leave>", lambda e: self.player_progress.config(cursor=""))

        self.visualizer = AudioVisualizer(
            player_frame,
            num_bars=15,
            bar_width=3,
            bar_spacing=2,
            max_height=18,
            color=self.colors["accent"],
            bg_color=self.colors["bg"]
        )
        self.visualizer.grid(row=2, column=0, columnspan=3, sticky="e", pady=(4, 0), padx=5)
        self.visualizer_tooltip = HoverTooltip(self.visualizer)
        self.info_button_tooltip = HoverTooltip(self.info_button)
        self.visualizer.bind("<Button-1>", self.show_visualizer_joke)
        self.visualizer.bind("<Enter>", self._on_visualizer_enter)
        self.visualizer.bind("<Motion>", self._on_visualizer_motion)
        self.visualizer.bind("<Leave>", self._on_visualizer_leave)

        self.settings_scroll = ScrollableSettings(top_frame, self.colors)
        top_frame.add(self.settings_scroll, minsize=MIN_SETTINGS_WIDTH, stretch="always")
        settings_frame = self.settings_scroll.content
        settings_frame.columnconfigure(0, weight=1)

        self.operation_frame = ttk.LabelFrame(settings_frame, text=get_text("processing_action_group"), style="TLabelframe")
        self.operation_frame.pack(fill=tk.X, pady=(0, 6))
        operation_choices = ttk.Frame(self.operation_frame)
        operation_choices.pack(fill=tk.X, padx=GUI_PADX, pady=(GUI_PADY, 0))
        self.operation_normalize_radio = ttk.Radiobutton(operation_choices, text=get_text("normalize_action"),
                                                        variable=self.operation_var, value="normalize")
        self.operation_convert_radio = ttk.Radiobutton(operation_choices, text=get_text("convert_audio_button"),
                                                      variable=self.operation_var, value="convert")
        self.operation_normalize_radio.pack(side=tk.LEFT, padx=(0, GUI_PADX))
        self.operation_convert_radio.pack(side=tk.LEFT)
        self.operation_hint_label = ttk.Label(self.operation_frame, text="", style="TLabel", justify=tk.LEFT)
        self.operation_hint_label.pack(fill=tk.X, padx=GUI_PADX, pady=(GUI_PADY, GUI_PADY))
        self.operation_frame.bind("<Configure>", lambda event:
            self.operation_hint_label.configure(wraplength=max(120, event.width - 2 * GUI_PADX)))

        self.loudness_frame = ttk.LabelFrame(settings_frame, text=get_text("loudness_settings_group"), style="TLabelframe")
        self.loudness_frame.pack(fill=tk.X, pady=(0, 6))
        self.loudness_frame.columnconfigure(4, weight=1)

        self.lufs_preset_var = tk.StringVar()
        self.true_peak_preset_var = tk.StringVar()
        self.mastering_preset_var = tk.StringVar(value=DEFAULT_MASTERING_PRESET)

        self.lufs_preset_label = ttk.Label(self.loudness_frame, text=get_text("lufs_preset_label"), style="TLabel")
        self.lufs_preset_label.grid(row=0, column=0, sticky="w", padx=GUI_PADX, pady=GUI_PADY)
        self.lufs_combobox = ttk.Combobox(self.loudness_frame, textvariable=self.lufs_preset_var, state="readonly", width=GUI_COMBOBOX_WIDTH_LUFS_PRESET)
        self.lufs_combobox.grid(row=0, column=1, sticky="ew", padx=GUI_PADX, pady=GUI_PADY)
        self.lufs_combobox.bind("<<ComboboxSelected>>", self.update_entry_states)

        self.true_peak_preset_label = ttk.Label(self.loudness_frame, text=get_text("true_peak_preset_label"), style="TLabel")
        self.true_peak_preset_label.grid(row=1, column=0, sticky="w", padx=GUI_PADX, pady=GUI_PADY)
        self.tp_combobox = ttk.Combobox(self.loudness_frame, textvariable=self.true_peak_preset_var, state="readonly", width=GUI_COMBOBOX_WIDTH_TP_PRESET)
        self.tp_combobox.grid(row=1, column=1, sticky="ew", padx=GUI_PADX, pady=GUI_PADY)
        self.tp_combobox.bind("<<ComboboxSelected>>", self.update_entry_states)

        self.mastering_character_label = ttk.Label(self.loudness_frame, text=get_text("mastering_character_label"), style="TLabel")
        self.mastering_character_label.grid(row=2, column=0, sticky="w", padx=GUI_PADX, pady=GUI_PADY)
        self.mastering_combobox = ttk.Combobox(
            self.loudness_frame,
            textvariable=self.mastering_preset_var,
            values=i18n.MASTERING_PRESET_DISPLAY_NAMES,
            state="readonly",
            width=GUI_COMBOBOX_WIDTH_LUFS_PRESET,
        )
        self.mastering_combobox.grid(row=2, column=1, sticky="ew", padx=GUI_PADX, pady=GUI_PADY)
        self.mastering_combobox.bind("<<ComboboxSelected>>", self.update_mastering_help_text)

        self.mastering_help_frame = ttk.Frame(self.loudness_frame, style="TFrame", height=55)
        self.mastering_help_frame.grid(row=3, column=0, columnspan=5, sticky="ew", padx=GUI_PADX, pady=(0, GUI_PADY))
        self.mastering_help_frame.columnconfigure(0, weight=1)
        self.mastering_help_frame.grid_propagate(False)

        self.mastering_help_label = ttk.Label(
            self.mastering_help_frame, text="", style="TLabel", justify=tk.LEFT, wraplength=520, anchor="nw"
        )
        self.mastering_help_label.grid(row=0, column=0, sticky="nsew")
        self.mastering_help_frame.bind("<Configure>", self._wrap_mastering_help)

        self.lufs_entry_var = tk.StringVar()
        self.tp_entry_var = tk.StringVar()

        lufs_vcmd = (self.root.register(lambda P: self._validate_entry(self.lufs_entry, P, -70.0, -5.0)), '%P')
        tp_vcmd = (self.root.register(lambda P: self._validate_entry(self.tp_entry, P, -9.0, 0.0)), '%P')

        self.lufs_label = ttk.Label(self.loudness_frame, text=get_text("target_lufs_label_custom_short"), style="TLabel")
        self.lufs_entry = ttk.Entry(self.loudness_frame, textvariable=self.lufs_entry_var, width=GUI_ENTRY_WIDTH_LUFS_TP, validate="focusout", validatecommand=lufs_vcmd)
        self.tp_label = ttk.Label(self.loudness_frame, text=get_text("true_peak_label"), style="TLabel")
        self.tp_entry = ttk.Entry(self.loudness_frame, textvariable=self.tp_entry_var, width=GUI_ENTRY_WIDTH_LUFS_TP, validate="focusout", validatecommand=tp_vcmd)

        self.lufs_label.grid(row=0, column=2, padx=(GUI_PADX, 2), pady=GUI_PADY)
        self.lufs_entry.grid(row=0, column=3, padx=(0, GUI_PADX), pady=GUI_PADY)
        self.tp_label.grid(row=1, column=2, padx=(GUI_PADX, 2), pady=GUI_PADY)
        self.tp_entry.grid(row=1, column=3, padx=(0, GUI_PADX), pady=GUI_PADY)

        self.mode_frame = ttk.LabelFrame(settings_frame, text=get_text("mode_selection_group"), style="TLabelframe")
        self.mode_frame.pack(fill=tk.X, pady=(0, 6))

        self.mode_var = tk.StringVar(value="linear")
        self.radio_linear = ttk.Radiobutton(self.mode_frame, text=get_text("mode_linear"), variable=self.mode_var, value="linear")
        self.radio_dynamic = ttk.Radiobutton(self.mode_frame, text=get_text("mode_dynamic"), variable=self.mode_var, value="dynamic")
        self.radio_linear.pack(anchor=tk.W, padx=GUI_PADX, pady=(GUI_PADY, 0))
        self.radio_dynamic.pack(anchor=tk.W, padx=GUI_PADX, pady=GUI_PADY)
        self.mode_help_label = ttk.Label(self.mode_frame, text="", style="TLabel",
                                         justify=tk.LEFT, wraplength=520)
        self.mode_help_label.pack(fill=tk.X, padx=GUI_PADX, pady=(0, GUI_PADY))
        self.mode_frame.bind("<Configure>", lambda event:
            self.mode_help_label.configure(wraplength=max(120, event.width - 2 * GUI_PADX)))
        self.mode_var.trace_add("write", self.update_mode_help_text)

        self.output_frame = ttk.LabelFrame(settings_frame, text=get_text("output_format_group"), style="TLabelframe")
        self.output_frame.pack(fill=tk.X, pady=GUI_PADY)
        self.output_frame.columnconfigure(1, weight=1)

        self.output_format_var = tk.StringVar()
        self.output_format_label = ttk.Label(self.output_frame, text=get_text("output_format_file_format_label"), style="TLabel")
        self.output_format_label.grid(row=0, column=0, sticky="w", padx=GUI_PADX, pady=(GUI_PADY, 3))

        self.output_combobox = ttk.Combobox(self.output_frame, textvariable=self.output_format_var, values=OUTPUT_FORMATS_LIST, state="readonly", width=18)
        self.output_combobox.grid(row=0, column=1, sticky="w", padx=GUI_PADX, pady=(GUI_PADY, 3))
        self.output_combobox.set(OUTPUT_FORMATS_LIST[0])
        self.output_combobox.bind("<<ComboboxSelected>>", self.on_format_changed)

        self.output_samplerate_var = tk.StringVar()
        self.output_samplerate_label = ttk.Label(self.output_frame, text=get_text("output_format_samplerate_label"), style="TLabel")
        self.output_samplerate_label.grid(row=1, column=0, sticky="w", padx=GUI_PADX, pady=3)

        self.samplerate_combobox = ttk.Combobox(self.output_frame, textvariable=self.output_samplerate_var, state="readonly", width=24)
        self.samplerate_combobox.grid(row=1, column=1, sticky="w", padx=GUI_PADX, pady=3)
        self.samplerate_combobox.bind("<<ComboboxSelected>>", self.update_output_format_info)

        self.output_quality_var = tk.StringVar()
        self.output_quality_label = ttk.Label(self.output_frame, text=get_text("output_format_quality_label"), style="TLabel")
        self.output_quality_label.grid(row=2, column=0, sticky="w", padx=GUI_PADX, pady=3)

        self.quality_combobox = ttk.Combobox(self.output_frame, textvariable=self.output_quality_var, state="readonly", width=28)
        self.quality_combobox.grid(row=2, column=1, sticky="w", padx=GUI_PADX, pady=3)
        self.quality_combobox.bind("<<ComboboxSelected>>", self.update_output_format_info)

        self.encoder_headroom_label = ttk.Label(self.output_frame, text=get_text("encoder_headroom_label"))
        self.encoder_headroom_label.grid(row=3, column=0, sticky="w", padx=GUI_PADX, pady=3)
        self.encoder_headroom_spin = ttk.Spinbox(self.output_frame, from_=0, to=3, increment=0.1,
                                                width=8, textvariable=self.encoder_headroom_var)
        self.encoder_headroom_spin.grid(row=3, column=1, sticky="w", padx=GUI_PADX, pady=3)
        self.encoder_headroom_var.trace_add("write", self.update_headroom_validation)
        for widget in (self.encoder_headroom_label, self.encoder_headroom_spin):
            widget.bind("<Enter>", lambda event: self._show_status_hint("encoder_headroom_description"))
            widget.bind("<Leave>", lambda event: self._restore_status_bar())

        self.output_info_frame = ttk.Frame(self.output_frame, style="TFrame")
        self.output_info_frame.grid(row=4, column=0, columnspan=2, sticky="ew", padx=GUI_PADX, pady=(GUI_PADY, 0))
        self.output_info_frame.columnconfigure(0, weight=1)

        self.output_specs_label = ttk.Label(self.output_info_frame, text="", style="TLabel", justify=tk.LEFT)
        self.output_specs_label.grid(row=0, column=0, sticky="ew")

        ttk.Separator(self.output_info_frame, orient='horizontal').grid(row=1, column=0, sticky="ew", pady=3)

        self.output_desc_label = ttk.Label(
            self.output_info_frame,
            text="",
            style="TLabel",
            justify=tk.LEFT,
            anchor="w",
            wraplength=560
        )
        self.output_desc_label.grid(row=2, column=0, sticky="ew")
        self.encoder_headroom_help_label = ttk.Label(self.output_info_frame, text="", style="TLabel",
                                                     justify=tk.LEFT, anchor="w", wraplength=560)
        self.encoder_headroom_help_label.grid(row=3, column=0, sticky="ew", pady=(6, 0))
        self.output_info_frame.bind("<Configure>", self._wrap_output_format_info)

        bottom_frame = ttk.Frame(self.main_frame, style="TFrame")
        bottom_frame.pack(side=tk.BOTTOM, fill=tk.X, padx=GUI_PADX, pady=GUI_PADY)
        bottom_frame.columnconfigure(0, weight=1)

        self.info_frame = ttk.LabelFrame(self.workspace_panes, text=get_text("process_information_group"), style="TLabelframe")
        self.workspace_panes.add(self.info_frame, minsize=MIN_LOG_HEIGHT, stretch="never", height=window_layout.log_height)
        self.info_frame.rowconfigure(0, weight=1)
        self.info_frame.columnconfigure(0, weight=1)

        self.process_info = tk.Text(self.info_frame, wrap=tk.WORD, state=tk.DISABLED, height=12,
                                    bg=self.colors["info_bg"], fg=self.colors["fg"], 
                                    highlightthickness=0, relief=self.colors.get("text_relief", "sunken"), borderwidth=1)
        self.process_info.grid(row=0, column=0, sticky="nsew")
        info_scrollbar = ttk.Scrollbar(self.info_frame, orient="vertical", command=self.process_info.yview)
        info_scrollbar.grid(row=0, column=1, sticky="ns")
        self.process_info.config(yscrollcommand=info_scrollbar.set)

        self.log_context_menu = tk.Menu(self.root, tearoff=0)
        self.log_context_menu.add_command(label="Copy", command=self._copy_log)
        self.log_context_menu.add_separator()
        self.log_context_menu.add_command(label="Select All", command=self._select_all_log)

        self.process_info.bind("<Button-3>", self._show_log_context_menu)
        self.process_info.bind("<Control-a>", self._select_all_log)
        self.process_info.bind("<Control-A>", self._select_all_log)

        verification_frame = ttk.Frame(bottom_frame)
        verification_frame.grid(row=0, column=0, sticky="ew", pady=(8, 0))
        self.verify_checkbutton = ttk.Checkbutton(verification_frame, text=get_text("verify_output_option"),
                                                  variable=self.verify_output_var)
        self.verify_checkbutton.pack(side=tk.LEFT)
        self.results_button = ttk.Button(verification_frame, text=get_text("results_button"),
                                          command=self.show_results, state="disabled")
        self.results_button.pack(side=tk.RIGHT)
        self.analysis_results_button = ttk.Button(verification_frame, text=get_text("analysis_results_button"),
                                                  command=lambda: self.show_results("analyze"), state="disabled")
        self.analysis_results_button.pack(side=tk.RIGHT, padx=(0, 8))
        self.results_tooltips = {}
        for task_type, button in (("analyze", self.analysis_results_button), ("normalize", self.results_button)):
            self.results_tooltips[task_type] = HoverTooltip(button, wraplength=360)
            for event_name in ("<Enter>", "<Motion>"):
                button.bind(event_name, lambda event, kind=task_type: self._show_results_tooltip(kind, event), add="+")
            for event_name in ("<Leave>", "<ButtonPress-1>"):
                button.bind(event_name, lambda event: self._hide_results_tooltips(), add="+")
        control_frame = ttk.Frame(bottom_frame, style="TFrame")
        control_frame.grid(row=1, column=0, sticky="ew", pady=(12, 4))

        self.analyze_button = ttk.Button(control_frame, text=get_text("analyze_audio_button"), command=lambda: self.start_task("analyze"))
        self.start_button = ttk.Button(control_frame, text=get_text("start_normalization_button"),
                                       command=lambda: self.start_task(self.operation_var.get()), style="Accent.TButton")
        self.cancel_button = ttk.Button(control_frame, text=get_text("cancel_normalization_button"), command=self.cancel_task, state=tk.DISABLED)
        self.start_tooltip = HoverTooltip(self.start_button, wraplength=400)
        for event_name in ("<Enter>", "<Motion>"):
            self.start_button.bind(event_name, lambda event: self.start_tooltip.show(
                get_text("convert_audio_tooltip" if self.operation_var.get() == "convert" else "normalization_start_tooltip"),
                event.x_root, event.y_root), add="+")
        for event_name in ("<Leave>", "<ButtonPress-1>"):
            self.start_button.bind(event_name, lambda event: self.start_tooltip.hide(), add="+")
        self.analyze_button.pack(side=tk.LEFT, expand=True, fill=tk.X, padx=2)
        self.start_button.pack(side=tk.LEFT, expand=True, fill=tk.X, padx=2)
        self.cancel_button.pack(side=tk.LEFT, expand=True, fill=tk.X, padx=2)
        self.operation_var.trace_add("write", self._on_operation_changed)

        self.status_frame = ttk.Frame(self.main_frame, style="TFrame")
        self.status_frame.pack(side=tk.BOTTOM, fill=tk.X, padx=GUI_PADX)

        self.status_bar = ttk.Label(self.status_frame, text=get_text("status_program_start_no_files"), anchor=tk.W, style="TLabel")
        self.status_bar.pack(side=tk.LEFT, fill=tk.X, expand=True)

        self.spinner_label = ttk.Label(self.status_frame, text="", anchor=tk.E, style="TLabel")
        self.spinner_label.pack(side=tk.RIGHT, padx=(5, 0))

        self.window_sizegrip = ttk.Sizegrip(self.root, style="TSizegrip", cursor="size_nw_se")
        self.root.bind("<Configure>", self._update_window_sizegrip, add="+")
        self._update_window_sizegrip()

        self.progressbar = ttk.Progressbar(self.main_frame, mode='determinate')
        self.progressbar.pack(side=tk.BOTTOM, fill=tk.X, padx=GUI_PADX, pady=(0, GUI_PADY))

        # Keep processing controls outside the resizable work areas.
        self.status_frame.pack_configure(before=self.workspace_panes)
        self.progressbar.pack_configure(before=self.workspace_panes)
        bottom_frame.pack_configure(before=self.workspace_panes)

        self.settings_scroll.enable_mousewheel()
        self.layout_controller = LayoutController(self.root, self.workspace_panes, self.top_panes,
            self.file_frame, self.settings_scroll, self.info_frame, window_layout, self._save_window_layout)
        for pane in (self.workspace_panes, self.top_panes):
            pane.bind("<Enter>", lambda event: self._show_status_hint("layout_drag_hint"))
            pane.bind("<Leave>", lambda event: self._restore_status_bar())
            pane.divider.bind("<Enter>", lambda event: self._show_status_hint("layout_drag_hint"), add="+")
            pane.divider.bind("<Leave>", lambda event: self._restore_status_bar(), add="+")

        self.create_menu()
        self.update_output_format_info()
        self.update_player_button_states()
        self._schedule_empty_queue_placeholder_update()
        self.update_visible_columns()

        self.root.bind("<<ComboboxSelected>>", self._clear_combobox_focus, add="+")

    def _update_window_sizegrip(self, event=None):
        """Shows the native resize handle only while the window can be resized."""
        if event is not None and event.widget is not self.root:
            return
        if self.root.state() == "normal":
            self.window_sizegrip.place(relx=1.0, rely=1.0, anchor=tk.SE)
            self.window_sizegrip.lift()
        else:
            self.window_sizegrip.place_forget()

    def show_visualizer_joke(self, event=None):
        """Opens the small visualizer easter egg dialog."""
        self._hide_visualizer_tooltip()
        if self.player.is_playing and not self.player.is_paused:
            winsound.MessageBeep(winsound.MB_ICONASTERISK)

            joke_win = tk.Toplevel(self.root)
            utils.prepare_window(joke_win)
            joke_win.title(get_text("joke_eq_title"))
            joke_win.geometry("380x180")
            joke_win.configure(bg=self.colors["bg"])
            joke_win.transient(self.root)
            joke_win.resizable(False, False)

            frame = ttk.Frame(joke_win, padding=15)
            frame.pack(fill=tk.BOTH, expand=True)

            msg_font = ("Segoe UI Emoji", 10) if os.name == 'nt' else ("Segoe UI", 10)

            btn = ttk.Button(frame, text="OK", command=joke_win.destroy, width=10)
            btn.pack(side=tk.BOTTOM, pady=(10, 0))

            lbl = ttk.Label(
                frame, 
                text=get_text("joke_eq_message"), 
                justify=tk.CENTER, 
                wraplength=340, 
                font=msg_font
            )
            lbl.pack(side=tk.TOP, fill=tk.BOTH, expand=True)

            utils.center_window(joke_win)
            utils.show_prepared_window(joke_win)
            joke_win.grab_set()

    def _sync_visualizers(self):
        """Keeps both playback visualizers aligned with the current state."""
        if self.player.is_playing and not self.player.is_paused:
            self.visualizer.start()
        else:
            self.visualizer.stop()
            self._hide_visualizer_tooltip()

    def _is_visualizer_tooltip_allowed(self):
        """Returns whether the visualizer tooltip may be shown."""
        return self.player.is_playing and not self.player.is_paused and self.current_track_index != -1

    def _show_visualizer_tooltip(self, event=None):
        """Shows the visualizer tooltip near the pointer."""
        if event is None:
            x_root = self.visualizer.winfo_rootx()
            y_root = self.visualizer.winfo_rooty()
        else:
            x_root = event.x_root
            y_root = event.y_root

        tooltip_key = "fake_equalizer_tooltip_playing" if self._is_visualizer_tooltip_allowed() else "fake_equalizer_tooltip_idle"
        self.visualizer_tooltip.show(get_text(tooltip_key), x_root, y_root)

    def _hide_visualizer_tooltip(self):
        """Hides the visualizer tooltip if it is visible."""
        if hasattr(self, "visualizer_tooltip") and self.visualizer_tooltip is not None:
            self.visualizer_tooltip.hide()

    def _on_visualizer_enter(self, event):
        """Stores the pointer position when entering the visualizer."""
        self.visualizer.config(cursor="hand2")
        self._show_visualizer_tooltip(event)

    def _on_visualizer_motion(self, event):
        """Updates the tooltip anchor while the pointer moves."""
        self._show_visualizer_tooltip(event)

    def _on_visualizer_leave(self, event):
        """Closes the visualizer tooltip when the pointer leaves."""
        self.visualizer.config(cursor="")
        self._hide_visualizer_tooltip()

    def _clear_combobox_focus(self, event):
        """Clears keyboard focus from the active combobox."""
        self.root.focus_set()
        if hasattr(event.widget, 'selection_clear'):
            event.widget.after(10, event.widget.selection_clear)

    def _copy_log(self):
        """Copies the visible log text to the clipboard."""
        try:
            selected_text = self.process_info.get(tk.SEL_FIRST, tk.SEL_LAST)
            self.root.clipboard_clear()
            self.root.clipboard_append(selected_text)
        except tk.TclError:
            pass

    def _select_all_log(self, event=None):
        """Selects all text in the log view."""
        self.process_info.tag_add(tk.SEL, "1.0", tk.END)
        self.process_info.mark_set(tk.INSERT, "1.0")
        self.process_info.see(tk.INSERT)
        return "break"

    def _show_log_context_menu(self, event):
        """Shows the context menu for the log view."""
        copy_text = get_text("inspect_btn_copy")
        copy_text = "Copy" if copy_text.startswith("[") else copy_text
        sel_all_text = get_text("menu_context_select_all")
        sel_all_text = "Select All" if sel_all_text.startswith("[") else sel_all_text

        self.log_context_menu.entryconfig(0, label=copy_text)
        self.log_context_menu.entryconfig(2, label=sel_all_text)

        self.log_context_menu.post(event.x_root, event.y_root)

    def _animate_spinner(self):
        """Advances the loading spinner used during background work."""
        if self.is_processing:
            self.spinner_label.config(text=self.spinner_frames[self.spinner_idx])
            self.spinner_idx = (self.spinner_idx + 1) % len(self.spinner_frames)
            self.root.after(500, self._animate_spinner)
        else:
            self.spinner_label.config(text="")

    def on_closing(self):
        """Stops playback and background work before closing the app."""
        self._hide_visualizer_tooltip()
        self.player.stop()
        self.cancel_task()
        self.layout_controller.close()
        self.root.destroy()

    def reset_window_layout(self):
        """Confirm before replacing the user's window size and divider positions."""
        defaults = WindowLayout().fitted(self.root.winfo_screenwidth(), self.root.winfo_screenheight())
        if not messagebox.askyesno(get_text("menu_file_reset_layout"),
                                  get_text("reset_layout_confirmation", width=defaults.width, height=defaults.height),
                                  parent=self.root, default="no"):
            return False
        self.layout_controller.reset()
        return True

    def _save_window_layout(self, state):
        """Persist layout separately from the active audio-processing profile."""
        if state != config.window_layout:
            config.window_layout = state
            config.save_options()

    def _check_ffmpeg_path(self):
        """Validates the configured FFmpeg directory and updates the UI."""
        ffmpeg_file_path = os.path.join(config.ffmpeg_path, FFMPEG_EXECUTABLE_NAME)
        if not config.ffmpeg_path or not os.path.exists(ffmpeg_file_path):
            messagebox.showerror(
                get_text("options_error_ffmpeg_executable_title"),
                get_text("options_error_ffmpeg_executable_message") + "\n\n" + get_text("error_help_reference_msg"),
                parent=self.root
            )
            return False
        return True

    def create_menu(self):
        """Builds the main menu bar."""
        self.menubar = tk.Menu(self.root, tearoff=0)
        self.root.config(menu=self.menubar)

        file_menu = tk.Menu(self.menubar, tearoff=0)
        file_menu.add_command(label=get_text("menu_file_options"), command=self.show_options)
        file_menu.add_command(label=get_text("menu_file_reset_layout"), command=self.reset_window_layout)
        file_menu.add_separator()
        file_menu.add_command(label=get_text("menu_file_exit"), command=self.on_closing)
        self.menubar.add_cascade(label=get_text("menu_file"), menu=file_menu)

        profile_menu = tk.Menu(self.menubar, tearoff=0)
        profile_menu.add_command(label=get_text("menu_profile_save"), command=lambda: save_profile(self))
        profile_menu.add_command(label=get_text("menu_profile_load"), command=lambda: load_profile(self))
        profile_menu.add_separator()
        profile_menu.add_command(label=get_text("menu_profile_reset"), command=lambda: reset_profile_to_defaults(self))
        self.menubar.add_cascade(label=get_text("menu_profile"), menu=profile_menu)

        info_menu = tk.Menu(self.menubar, tearoff=0)
        info_menu.add_command(label=get_text("menu_info_help"), command=self.open_help_file)
        info_menu.add_command(label=get_text("menu_info_updates"), command=lambda: self.check_for_updates(manual=True))
        info_menu.add_separator()
        info_menu.add_command(label=get_text("menu_info_about"), command=self.show_about)
        self.menubar.add_cascade(label=get_text("menu_info"), menu=info_menu)
        self._menu_labels = (
            (self.menubar, 0, "menu_file"), (self.menubar, 1, "menu_profile"),
            (self.menubar, 2, "menu_info"), (file_menu, 0, "menu_file_options"),
            (file_menu, 1, "menu_file_reset_layout"), (file_menu, 3, "menu_file_exit"),
            (profile_menu, 0, "menu_profile_save"), (profile_menu, 1, "menu_profile_load"),
            (profile_menu, 3, "menu_profile_reset"), (info_menu, 0, "menu_info_help"),
            (info_menu, 1, "menu_info_updates"), (info_menu, 3, "menu_info_about"),
        )

    def refresh_menu_labels(self):
        """Relabel menus without changing the native window's client size."""
        for menu, index, key in self._menu_labels:
            menu.entryconfigure(index, label=get_text(key))

    def _run_automatic_update_check(self):
        """Starts the silent startup check when the preference is enabled."""
        if config.check_for_updates_automatically:
            self.check_for_updates(manual=False)

    def check_for_updates(self, manual=False):
        """Checks GitHub Releases without blocking the Tkinter event loop."""
        if self._update_check_in_progress:
            if manual:
                messagebox.showinfo(
                    get_text("update_check_in_progress_title"),
                    get_text("update_check_in_progress_message"),
                    parent=self.root
                )
            return

        self._update_check_in_progress = True

        def worker():
            result = update_checker.check_for_updates(
                VERSION,
                GITHUB_RELEASES_API,
                UPDATE_CHECK_TIMEOUT_SECONDS,
                include_prereleases=config.include_prerelease_updates
            )
            self.gui_queue.put(("update_check_result", (manual, result)))

        threading.Thread(target=worker, daemon=True).start()

    def _handle_update_check_result(self, manual, result):
        """Displays update results according to automatic or manual check behavior."""
        self._update_check_in_progress = False
        if result.status == "available":
            dialogs.UpdateAvailableDialog(
                self.root,
                self.colors,
                result.current_version,
                result.latest_version,
                result.release_url
            )
        elif result.status == "current" and manual:
            messagebox.showinfo(
                get_text("update_up_to_date_title"),
                get_text("update_up_to_date_message", current_version=VERSION),
                parent=self.root
            )
        elif result.status == "error" and manual:
            messagebox.showerror(
                get_text("update_check_failed_title"),
                get_text("update_check_failed_message"),
                parent=self.root
            )

    def apply_language(self):
        """Refreshes all visible text after a language change."""
        self.player.update_ffmpeg_path(config.ffmpeg_path)

        # Keep selection identity while replacing localized display labels.
        lufs_preset_index = max(0, self.lufs_combobox.current())
        tp_preset_index = max(0, self.tp_combobox.current())
        i18n.load_language(config.language)
        self.root.title(f"{get_text('app_title')} v{VERSION} - {EDITION_NAME}")
        self.refresh_menu_labels()

        self.file_frame.config(text=get_text("file_selection_group"))
        self.operation_frame.config(text=get_text("processing_action_group"))
        self.operation_normalize_radio.config(text=get_text("normalize_action"))
        self.operation_convert_radio.config(text=get_text("convert_audio_button"))
        self.loudness_frame.config(text=get_text("loudness_settings_group"))
        self.mode_frame.config(text=get_text("mode_selection_group"))
        self.output_frame.config(text=get_text("output_format_group"))
        self.info_frame.config(text=get_text("process_information_group"))

        self.add_files_button.config(text=get_text("add_files_button"))
        self.add_folder_button.config(text=get_text("add_folder_button"))
        self.remove_files_button.config(text=get_text("remove_files_button"))

        self.output_format_label.config(text=get_text("output_format_file_format_label"))
        self.output_samplerate_label.config(text=get_text("output_format_samplerate_label"))
        self.output_quality_label.config(text=get_text("output_format_quality_label"))
        self.encoder_headroom_label.config(text=get_text("encoder_headroom_label"))
        self.lufs_preset_label.config(text=get_text("lufs_preset_label"))
        self.true_peak_preset_label.config(text=get_text("true_peak_preset_label"))
        self.mastering_character_label.config(text=get_text("mastering_character_label"))

        self.lufs_combobox.config(values=i18n.LUFS_PRESET_NAMES)
        if i18n.LUFS_PRESET_NAMES:
            self.lufs_combobox.current(min(lufs_preset_index, len(i18n.LUFS_PRESET_NAMES) - 1))
        else:
            self.lufs_combobox.set("")

        self.tp_combobox.config(values=i18n.TRUE_PEAK_PRESET_NAMES)
        if i18n.TRUE_PEAK_PRESET_NAMES:
            self.tp_combobox.current(min(tp_preset_index, len(i18n.TRUE_PEAK_PRESET_NAMES) - 1))
        else:
            self.tp_combobox.set("")

        self.mastering_combobox.config(values=i18n.MASTERING_PRESET_DISPLAY_NAMES)
        self.mastering_combobox.set(i18n.get_mastering_preset_display_name(self.mastering_preset_var.get()))
        self.update_mastering_help_text()

        self.analyze_button.config(text=get_text("analyze_audio_button"))
        self.start_tooltip.hide()
        self.start_button.config(text=get_text("start_normalization_button"))
        self.cancel_button.config(text=get_text("cancel_normalization_button"))
        self.verify_checkbutton.config(text=get_text("verify_output_option"))
        self.results_button.config(text=get_text("results_button"))
        self.analysis_results_button.config(text=get_text("analysis_results_button"))
        self._hide_results_tooltips()
        self.update_status_bar_default()

        self.radio_linear.config(text=get_text("mode_linear"))
        self.radio_dynamic.config(text=get_text("mode_dynamic"))
        self.update_mode_help_text()

        self.file_listbox.heading("filename", text=get_text("file_list_header_filename"))
        self.file_listbox.heading("duration", text=get_text("file_list_header_duration"))
        self.file_listbox.heading("format", text=get_text("file_list_header_format"))
        self.file_listbox.heading("samplerate", text=get_text("file_list_header_samplerate"))

        self.play_button.config(text="▶")
        self.pause_button.config(text="⏸")
        self.stop_button.config(text="■")
        self.prev_button.config(text="«")
        self.next_button.config(text="»")

        if hasattr(self, "empty_queue_label"):
            self.empty_queue_label.config(text=get_text("empty_queue_placeholder"))

        sr_options = SAMPLE_RATES_LIST.copy()
        sr_options[0] = get_text("output_original_default")
        current_idx = self.samplerate_combobox.current()
        self.samplerate_combobox.config(values=sr_options)

        if not self.output_samplerate_var.get() or current_idx == 0:
            self.samplerate_combobox.current(0)

        self.update_entry_states()
        self.update_quality_options()
        self.update_output_format_info()

        for attr in ("inspector_window", "album_metadata_window", "about_window", "options_window", "results_window"):
            window = getattr(self, attr, None)
            if window is None:
                continue
            top = getattr(window, "win", None)
            if top is None:
                continue
            try:
                if top.winfo_exists():
                    refresh = getattr(window, "refresh_language", None)
                    if callable(refresh):
                        refresh()
            except Exception:
                pass

    def update_visible_columns(self):
        """Rebuilds the queue columns for the active output format."""
        display_cols = ["filename"]
        if self.col_duration_visible.get():
            display_cols.append("duration")
        if self.col_format_visible.get():
            display_cols.append("format")
        if self.col_samplerate_visible.get():
            display_cols.append("samplerate")
        self.file_listbox["displaycolumns"] = tuple(display_cols)

    def _insert_file_to_tree(self, filepath):
        """Adds a file entry to the queue tree."""
        if filepath in self.file_list:
            return
        self.file_list.append(filepath)
        item_id = self.file_listbox.insert("", tk.END, values=(os.path.basename(filepath), "⏳", "⏳", "⏳"))

        self._schedule_empty_queue_placeholder_update()
        threading.Thread(target=self._load_metadata_async, args=(filepath, item_id), daemon=True).start()

    def _load_metadata_async(self, filepath, item_id):
        """Loads file metadata on a worker thread and updates the queue row."""
        processor = FFMpegProcessor(config.ffmpeg_path, lambda msg: None)
        meta = processor.get_track_metadata(filepath)
        if meta:
            dur_str = utils.format_time(meta.get("duration", 0))

            raw_container = meta.get("container", "Unknown").upper()
            ext = os.path.splitext(filepath)[1].upper().replace(".", "")

            if "MP2/3" in raw_container or "MP3" in raw_container:
                fmt_str = "MP3"
            elif "QUICKTIME" in raw_container or "M4A" in raw_container or "MP4" in raw_container:
                fmt_str = "M4A"
            elif "FLAC" in raw_container:
                fmt_str = "FLAC"
            elif "OGG" in raw_container:
                fmt_str = "OGG"
            elif "ADTS" in raw_container or "AAC" in raw_container:
                fmt_str = "AAC"
            elif "WAV" in raw_container or "WAVE" in raw_container or "PCM" in raw_container:
                fmt_str = "WAV"
            else:
                fmt_str = ext if ext else raw_container.split("/")[0].strip()[:8]

            sr_val = meta.get("sample_rate", 0)
            sr_str = f"{sr_val // 1000} kHz" if sr_val > 0 else "N/A"
            self.gui_queue.put(("update_tree_item", (item_id, filepath, dur_str, fmt_str, sr_str)))
        else:
            self.gui_queue.put(("update_tree_item", (item_id, filepath, "N/A", "N/A", "N/A")))

    def _on_treeview_hover(self, event):
        """Tracks hover state for queue rows."""
        row_id = self.file_listbox.identify_row(event.y)
        column = self.file_listbox.identify_column(event.x)

        if not row_id or column != "#1":
            self.file_tooltip.hide()
            return

        values = self.file_listbox.item(row_id, "values")
        if not values:
            self.file_tooltip.hide()
            return

        self.file_tooltip.show(values[0], event.x_root, event.y_root)

    def _on_treeview_release(self, event=None):
        """Handles treeview clicks and selection changes."""
        self.root.after(10, self._reset_treeview_layout)

    def _reset_treeview_layout(self, event=None):
        """Restores the default queue tree layout."""
        if hasattr(self, "file_listbox") and self.file_listbox.winfo_exists():
            try:
                total_w = self.file_listbox.winfo_width()
                if total_w <= 1:
                    total_w = 590
                
                other_w = 0
                if self.col_duration_visible.get():
                    other_w += 90
                if self.col_format_visible.get():
                    other_w += 80
                if self.col_samplerate_visible.get():
                    other_w += 120
                    
                filename_w = max(150, total_w - other_w)
                
                self.file_listbox.column("filename", width=filename_w, stretch=True)
                self.file_listbox.column("duration", width=90, stretch=False)
                self.file_listbox.column("format", width=80, stretch=False)
                self.file_listbox.column("samplerate", width=120, stretch=False)
                
                self.update_visible_columns()
            except Exception:
                pass

    def on_format_changed(self, event=None):
        """Updates controls that depend on the selected output format."""
        self.samplerate_combobox.current(0)
        self.update_quality_options(reset=True)
        self.update_output_format_info()

    def update_quality_options(self, reset=False):
        """Refreshes the available output-quality presets."""
        selected_format = self.output_format_var.get()
        previous_index = self.quality_combobox.current()
        same_format = getattr(self, "_quality_format", None) == selected_format
        options = FORMAT_QUALITY_OPTIONS.get(selected_format, []).copy()

        if options and options[0] == "Original / Default":
            translated_options = [get_text("output_original_default")] + options[1:]
        else:
            translated_options = options

        self.quality_combobox.config(values=translated_options)
        if translated_options:
            index = previous_index if same_format and not reset and 0 <= previous_index < len(options) else 0
            self.quality_combobox.current(index)
        self._quality_format = selected_format

    def add_files(self):
        """Prompts the user to add one or more audio files."""
        if not self._check_ffmpeg_path():
            return
        filetypes = [(get_text("file_dialog_audio_files"), " ".join([ext for ext, _ in AUDIO_FILE_EXTENSIONS]))]
        files = filedialog.askopenfilenames(
            parent=self.root, title=get_text("file_dialog_title"), filetypes=filetypes,
            initialdir=config.get_input_directory())
        if files:
            config.remember_input_directory(os.path.dirname(files[0]))
        for f in files:
            self._insert_file_to_tree(f)
        self.update_status_bar()
        self.update_player_button_states()
        self._schedule_empty_queue_placeholder_update()

    def add_folder(self):
        """Adds supported audio files from a selected folder."""
        if not self._check_ffmpeg_path():
            return
        folder = filedialog.askdirectory(
            parent=self.root, title=get_text("folder_dialog_title"),
            initialdir=config.get_input_directory())
        if not folder: return
        config.remember_input_directory(folder)
        for root_dir, _, files in os.walk(folder):
            for f in files:
                if any(f.lower().endswith(ext) for ext, _ in AUDIO_FILE_EXTENSIONS):
                    self._insert_file_to_tree(os.path.join(root_dir, f))
        self.update_status_bar()
        self.update_player_button_states()
        self._schedule_empty_queue_placeholder_update()

    def _init_drag_and_drop(self):
        """Registers drag-and-drop handlers for the file queue."""
        if DND_FILES is None:
            return
        register_drop_target = getattr(self.file_listbox, "drop_target_register", None)
        bind_drop = getattr(self.file_listbox, "dnd_bind", None)
        if not callable(register_drop_target) or not callable(bind_drop):
            return
        try:
            register_drop_target(DND_FILES)
            bind_drop("<<Drop>>", self._on_drop_files)
        except Exception:
            pass

    def _add_path_to_queue(self, path):
        """Adds a filesystem path to the processing queue."""
        if os.path.isdir(path):
            for root_dir, _, files in os.walk(path):
                for filename in files:
                    if any(filename.lower().endswith(ext) for ext, _ in AUDIO_FILE_EXTENSIONS):
                        self._insert_file_to_tree(os.path.join(root_dir, filename))
            return

        if os.path.isfile(path) and any(path.lower().endswith(ext) for ext, _ in AUDIO_FILE_EXTENSIONS):
            self._insert_file_to_tree(path)

    def _on_drop_files(self, event):
        """Processes files and folders dropped onto the queue."""
        if not self._check_ffmpeg_path():
            return
        data = self.root.tk.splitlist(event.data)
        for item in data:
            self._add_path_to_queue(item)
        self.update_status_bar()
        self.update_player_button_states()
        self._schedule_empty_queue_placeholder_update()

    def select_all_files(self, event=None):
        """Selects every item in the queue."""
        items = self.file_listbox.get_children()
        if items:
            self.file_listbox.selection_set(items)
        return "break"

    def clear_file_selection(self, event=None):
        """Clears the current queue selection."""
        selection = self.file_listbox.selection()
        if selection:
            self.file_listbox.selection_remove(selection)
        self.update_player_button_states()
        return "break"

    def _rename_busy(self, file_path):
        """Keep captured write paths stable even after an editor window has closed."""
        if self.is_processing:
            return True
        album = self.album_metadata_window
        if album is not None and album.win.winfo_exists():
            return True
        if any(worker.name in ("Inspector-save", "AlbumMetadata-Write") and worker.is_alive()
               for worker in threading.enumerate()):
            return True
        inspector = self.inspector_window
        if (inspector is not None and not inspector._closed
                and os.path.normcase(os.path.abspath(inspector.file_path)) == os.path.normcase(os.path.abspath(file_path))):
            return inspector._save_context is not None or any(thread.is_alive() for _, thread, _ in inspector._worker_jobs)
        return False

    def rename_selected_file(self, event=None):
        """Capture one queue entry for both F2 and the context-menu command."""
        selection = self.file_listbox.selection()
        if not selection:
            return "break"
        if len(selection) != 1:
            messagebox.showinfo(get_text("rename_dialog_title"), get_text("rename_select_one"), parent=self.root)
            return "break"
        item_id = selection[0]
        file_path = self.file_list[self.file_listbox.index(item_id)]
        if self._rename_busy(file_path):
            messagebox.showinfo(get_text("rename_dialog_title"), get_text("rename_busy"), parent=self.root)
            return "break"
        if self.rename_window is not None and self.rename_window.win.winfo_exists():
            self.rename_window.win.lift()
            return "break"
        self.file_tooltip.hide()
        self.rename_window = dialogs.RenameFileDialog(self.root, file_path, self.colors,
            lambda name: self._rename_queued_file(item_id, file_path, name))
        return "break"

    def _rename_queued_file(self, item_id, file_path, name):
        """Commit the disk rename before updating queue and Inspector references."""
        parent = self.rename_window.win if self.rename_window is not None and self.rename_window.win.winfo_exists() else self.root
        try:
            if not self.file_listbox.exists(item_id):
                raise FileNotFoundError(file_path)
            index = self.file_listbox.index(item_id)
            source_key = os.path.normcase(os.path.abspath(file_path))
            if os.path.normcase(os.path.abspath(self.file_list[index])) != source_key:
                raise FileNotFoundError(file_path)
            if self._rename_busy(file_path):
                messagebox.showinfo(get_text("rename_dialog_title"), get_text("rename_busy"), parent=parent)
                return False
            target = rename_target(file_path, name)
            target_key = os.path.normcase(target)
            if any(i != index and os.path.normcase(os.path.abspath(path)) == target_key
                   for i, path in enumerate(self.file_list)):
                raise FileExistsError(target)
            if os.path.basename(file_path) == name:
                return True
            old_extension = os.path.splitext(file_path)[1]
            new_extension = os.path.splitext(name)[1]
            if old_extension.casefold() != new_extension.casefold():
                if not messagebox.askyesno(get_text("rename_extension_warning_title"),
                        get_text("rename_extension_warning", old=old_extension or get_text("rename_no_extension"),
                                 new=new_extension or get_text("rename_no_extension")), parent=parent, default="no"):
                    return False
            playing_key = os.path.normcase(os.path.abspath(self.current_playback_file)) if self.current_playback_file else ""
            if playing_key == source_key and (self.player.is_playing or self.player.is_paused):
                process = self.player.current_playback_process
                self.stop_audio(show_status=False)
                if process is not None:
                    process.wait(timeout=2)
            target = rename_file(file_path, name)
        except InvalidFileName:
            messagebox.showerror(get_text("rename_error_title"), get_text("rename_invalid_name"), parent=parent)
            return False
        except FileExistsError:
            messagebox.showerror(get_text("rename_error_title"), get_text("rename_name_exists"), parent=parent)
            return False
        except FileNotFoundError:
            messagebox.showerror(get_text("rename_error_title"), get_text("rename_missing_file"), parent=parent)
            return False
        except (OSError, subprocess.TimeoutExpired) as error:
            messagebox.showerror(get_text("rename_error_title"), get_text("rename_failed", error=str(error)), parent=parent)
            return False
        self.file_list[index] = target
        values = self.file_listbox.item(item_id, "values")
        self.file_listbox.item(item_id, values=(os.path.basename(target), *values[1:]))
        if self.current_playback_file and os.path.normcase(os.path.abspath(self.current_playback_file)) == source_key:
            self.current_playback_file = target
        inspector = self.inspector_window
        if inspector is not None and not inspector._closed and os.path.normcase(os.path.abspath(inspector.file_path)) == source_key:
            inspector.relocate_file(target)
        self.file_tooltip.hide()
        threading.Thread(target=self._load_metadata_async, args=(target, item_id), daemon=True).start()
        self.update_player_button_states()
        self._set_status_state("status_file_renamed", filename=os.path.basename(target))
        return True

    def remove_selected_files(self, event=None):
        """Removes the selected queue items."""
        selected_items = self.file_listbox.selection()
        if not selected_items: return

        indices_to_delete = sorted([self.file_listbox.index(i) for i in selected_items], reverse=True)

        stopped_due_to_removal = False
        if self.player.is_playing or self.player.is_paused:
            for index in indices_to_delete:
                if index == self.current_track_index:
                    self.stop_audio()
                    stopped_due_to_removal = True
                elif index < self.current_track_index:
                    self.current_track_index -= 1

        for index in indices_to_delete:
            del self.file_list[index]
        for item in selected_items:
            self.file_listbox.delete(item)

        self.update_status_bar()
        self.update_player_button_states()
        self._schedule_empty_queue_placeholder_update()

    def open_file_location(self, event=None):
        """Opens the selected file in the system file manager."""
        selection = self.file_listbox.selection()
        if not selection: return
        index = self.file_listbox.index(selection[0])
        file_path = self.file_list[index]

        if os.path.exists(file_path):
            if os.name == 'nt':
                subprocess.Popen(f'explorer /select,"{os.path.abspath(file_path)}"')
            else:
                webbrowser.open("file://" + os.path.dirname(os.path.abspath(file_path)))

    def _queue_item_count(self):
        """Returns the number of queue entries, excluding the placeholder."""
        if hasattr(self, "file_listbox"):
            try:
                return len(self.file_listbox.get_children())
            except Exception:
                pass
        return len(self.file_list)

    def _schedule_empty_queue_placeholder_update(self):
        """Schedules a deferred refresh of the empty-queue placeholder."""
        if hasattr(self, "root") and self.root is not None:
            try:
                self.root.after_idle(self.update_empty_queue_placeholder)
                return
            except Exception:
                pass
        try:
            self.update_empty_queue_placeholder()
        except Exception:
            pass

    def update_empty_queue_placeholder(self):
        """Shows or hides the empty-queue placeholder."""
        if not hasattr(self, "empty_queue_label"):
            return

        has_items = len(self.file_listbox.get_children()) > 0 if hasattr(self, "file_listbox") else len(self.file_list) > 0
        if has_items:
            self.empty_queue_label.place_forget()
            try:
                self.file_listbox.lift()
            except Exception:
                pass
        else:
            self.empty_queue_label.place(relx=0.5, rely=0.42, anchor="center")
            try:
                self.empty_queue_label.lift()
            except Exception:
                pass

    def _build_column_selector_menu(self, menu):
        """Builds the column visibility menu."""
        menu.add_checkbutton(
            label=get_text("file_list_header_duration"),
            variable=self.col_duration_visible,
            command=self.update_visible_columns
        )
        menu.add_checkbutton(
            label=get_text("file_list_header_format"),
            variable=self.col_format_visible,
            command=self.update_visible_columns
        )
        menu.add_checkbutton(
            label=get_text("file_list_header_samplerate"),
            variable=self.col_samplerate_visible,
            command=self.update_visible_columns
        )


    def _show_results_tooltip(self, task_type, event):
        """Explain report controls even while their buttons are disabled."""
        tooltip = self.results_tooltips[task_type]
        for other in self.results_tooltips.values():
            if other is not tooltip:
                other.hide()
        key = "analysis_results_tooltip" if task_type == "analyze" else "normalization_results_tooltip"
        results = self.analysis_results if task_type == "analyze" else self.normalization_results
        if self.is_processing:
            state_text = get_text("results_tooltip_busy")
        elif results:
            state_text = get_text("results_tooltip_ready")
        else:
            action = get_text("analyze_audio_button" if task_type == "analyze" else "start_normalization_button")
            state_text = get_text("results_tooltip_empty", action=action)
        tooltip.show(get_text(key) + "\n" + state_text, event.x_root, event.y_root)

    def _hide_results_tooltips(self):
        """Remove report hints before opening a window or starting a task."""
        for tooltip in getattr(self, "results_tooltips", {}).values():
            tooltip.hide()

    def _on_info_button_enter(self, event):
        """Shows tooltip and status hint for the information button."""
        if self.info_button.cget("state") == "disabled":
            return
        self._show_status_hint("menu_context_inspect")
        self.info_button_tooltip.show(get_text("album_menu" if len(self.file_listbox.selection()) > 1 else "info_button_tooltip"), event.x_root, event.y_root)

    def _on_info_button_motion(self, event):
        """Updates the information button tooltip position."""
        if self.info_button.cget("state") == "disabled":
            self.info_button_tooltip.hide()
            return
        self.info_button_tooltip.show(get_text("album_menu" if len(self.file_listbox.selection()) > 1 else "info_button_tooltip"), event.x_root, event.y_root)

    def _on_info_button_leave(self, event):
        """Hides the information button tooltip."""
        self.info_button_tooltip.hide()
        self.update_status_bar_default()

    def show_context_menu(self, event):
        """Shows the queue context menu."""
        item = self.file_listbox.identify_row(event.y)
        region = self.file_listbox.identify_region(event.x, event.y)

        menu = tk.Menu(self.root, tearoff=0)

        if region == "heading" or not item:
            self._build_column_selector_menu(menu)
        else:
            if item not in self.file_listbox.selection():
                self.file_listbox.selection_set(item)

            inspect_lbl = get_text("menu_context_inspect")
            if inspect_lbl.startswith("[") and inspect_lbl.endswith("]"):
                inspect_lbl = "Show Audio Information..."
            if len(self.file_listbox.selection()) > 1:
                inspect_lbl = get_text("album_menu")
            menu.add_command(label=inspect_lbl, command=self.open_inspector)

            prop_lbl = get_text("menu_context_properties")
            if prop_lbl.startswith("[") and prop_lbl.endswith("]"):
                prop_lbl = "Properties"
            menu.add_command(label=prop_lbl, command=self.show_file_properties)

            menu.add_separator()

            loc_lbl = get_text("menu_context_open_location")
            if loc_lbl.startswith("[") and loc_lbl.endswith("]"):
                loc_lbl = "Open file location"
            menu.add_command(label=loc_lbl, command=self.open_file_location)

            menu.add_command(label=get_text("menu_context_rename"), command=self.rename_selected_file,
                             accelerator="F2", state="normal" if len(self.file_listbox.selection()) == 1
                             and not self.is_processing else "disabled")

            menu.add_separator()

            cols_submenu = tk.Menu(menu, tearoff=0)
            self._build_column_selector_menu(cols_submenu)
            menu.add_cascade(label=get_text("menu_context_columns"), menu=cols_submenu)

            menu.add_separator()
            remove_lbl = get_text("remove_files_button")
            if remove_lbl.startswith("[") and remove_lbl.endswith("]"):
                remove_lbl = "Remove Selected"
            menu.add_command(label=remove_lbl, command=self.remove_selected_files)

        try:
            menu.post(event.x_root, event.y_root)
        finally:
            try:
                menu.grab_release()
            except Exception:
                pass

    def open_inspector(self, event=None):
        """Opens the audio inspector for the selected file."""
        selection = self.file_listbox.selection()
        if not selection:
            return
        if not self._check_ffmpeg_path():
            return
        if len(selection) > 1:
            current = self.album_metadata_window
            if current is not None and current.win.winfo_exists():
                current.win.lift()
                return
            if self.is_processing or (self.inspector_window is not None and self.inspector_window._save_context is not None):
                messagebox.showinfo(get_text("album_title"), get_text("album_busy"), parent=self.root)
                return
            if self.player.is_playing or self.player.is_paused:
                self.stop_audio()
            from album_dialog import AlbumMetadataDialog
            paths = tuple(self.file_list[self.file_listbox.index(item)] for item in selection)
            self.album_metadata_window = AlbumMetadataDialog(self.root, self, paths, self.colors, config.ffmpeg_path)
            return
        index = self.file_listbox.index(selection[0])
        file_path = self.file_list[index]

        if self.inspector_window is not None and self.inspector_window.win.winfo_exists():
            self.inspector_window.update_file(file_path)
            self.inspector_window.win.lift()
            self.inspector_window.win.focus_set()
        else:
            from inspector import AudioInspectorDialog
            self.inspector_window = AudioInspectorDialog(self.root, self, file_path, self.colors, config.ffmpeg_path)

    def open_help_file(self, event=None):
        """Opens the bundled help file if it exists."""
        base_path = core.get_base_path()
        lang_code = config.language
        help_file = os.path.join(base_path, "help", f"help_{lang_code}.html")
        if not os.path.exists(help_file):
            help_file = os.path.join(base_path, "help", "help_en_US.html")
        if not os.path.exists(help_file):
            help_file = os.path.join(base_path, f"help_{lang_code}.html")
        if not os.path.exists(help_file):
            help_file = os.path.join(base_path, "help_en_US.html")

        if os.path.exists(help_file):
            webbrowser.open("file://" + os.path.abspath(help_file))
        else:
            messagebox.showerror(
                get_text("error_help_not_found_title"),
                get_text("error_help_not_found_message")
            )

    def show_file_properties(self, event=None):
        """Displays the standard file properties for the selected item."""
        selection = self.file_listbox.selection()
        if not selection: return
        index = self.file_listbox.index(selection[0])
        file_path = self.file_list[index]

        if os.path.exists(file_path):
            if os.name == 'nt':
                try:
                    import ctypes
                    from ctypes import wintypes
                    class SHELLEXECUTEINFOW(ctypes.Structure):
                        _fields_ = [
                            ("cbSize", wintypes.DWORD),
                            ("fMask", ctypes.c_ulong),
                            ("hwnd", wintypes.HWND),
                            ("lpVerb", ctypes.c_wchar_p),
                            ("lpFile", ctypes.c_wchar_p),
                            ("lpParameters", ctypes.c_wchar_p),
                            ("lpDirectory", ctypes.c_wchar_p),
                            ("nShow", ctypes.c_int),
                            ("hInstApp", wintypes.HINSTANCE),
                            ("lpIDList", ctypes.c_void_p),
                            ("lpClass", ctypes.c_wchar_p),
                            ("hkeyClass", wintypes.HKEY),
                            ("dwHotKey", wintypes.DWORD),
                            ("hIconOrMonitor", wintypes.HANDLE),
                            ("hProcess", wintypes.HANDLE)
                        ]
                    info = SHELLEXECUTEINFOW()
                    info.cbSize = ctypes.sizeof(SHELLEXECUTEINFOW)
                    info.fMask = 0x0000000C 
                    info.lpVerb = "properties"
                    info.lpFile = os.path.abspath(file_path)
                    info.nShow = 5 
                    ctypes.windll.shell32.ShellExecuteExW(ctypes.byref(info))
                except Exception:
                    pass

    def _validate_entry(self, widget, new_value, min_val, max_val):
        """Validates a numeric entry field and applies its visual state."""
        if str(widget.cget('state')) == 'disabled':
            widget.config(style="TEntry")
            return True
        try:
            val = float(new_value)
            if min_val <= val <= max_val: widget.config(style="TEntry")
            else: widget.config(style="Error.TEntry")
        except (ValueError, TypeError):
            widget.config(style="Error.TEntry")
        return True

    def update_headroom_validation(self, *args):
        """Refresh the error state after edits, profile loads, or format changes."""
        enabled = not self.encoder_headroom_spin.instate(("disabled",))
        value = self.encoder_headroom_var.get().replace(",", ".")
        style = "Error.TSpinbox" if enabled and not valid_encoder_headroom(value) else "TSpinbox"
        self.encoder_headroom_spin.configure(style=style)

    def _on_operation_changed(self, *_args):
        """Preview the selected output action without changing its saved settings."""
        self.start_tooltip.hide()
        self.update_output_format_info()

    def _refresh_operation_controls(self):
        """Enable only settings used by the chosen action, including after profile changes."""
        enabled = self._controls_enabled
        normalize = enabled and self.operation_var.get() == "normalize"
        normal_state = "normal" if normalize else "disabled"
        self.operation_normalize_radio.configure(state="normal" if enabled else "disabled")
        self.operation_convert_radio.configure(state="normal" if enabled else "disabled")
        for combo in (self.lufs_combobox, self.tp_combobox, self.mastering_combobox):
            combo.configure(state="readonly" if normalize else "disabled")
        for widget in (self.lufs_preset_label, self.true_peak_preset_label, self.mastering_character_label,
                       self.mastering_help_label, self.radio_linear, self.radio_dynamic, self.mode_help_label):
            widget.configure(state=normal_state)
        self.loudness_frame.state(("!disabled",) if normalize else ("disabled",))
        self.mode_frame.state(("!disabled",) if normalize else ("disabled",))
        self.verify_checkbutton.configure(state=normal_state)
        headroom = normalize and self.output_format_var.get() in ("MP3", "M4A", "OGG")
        self.encoder_headroom_spin.configure(state="normal" if headroom else "disabled")
        self.encoder_headroom_label.configure(state="normal" if headroom else "disabled")
        self.update_headroom_validation()
        converting = self.operation_var.get() == "convert"
        self.start_button.configure(text=get_text("start_conversion_button" if converting else "start_normalization_button"))
        self.operation_hint_label.configure(text=get_text("conversion_action_hint" if converting else "normalization_action_hint"))
        self.update_entry_states()

    def update_entry_states(self, event=None):
        """Refreshes the preset entry states after a mode change."""
        targets_enabled = self._controls_enabled and self.operation_var.get() == "normalize"
        is_lufs_custom = self.lufs_preset_var.get() == get_text("preset_custom")
        is_tp_custom = self.true_peak_preset_var.get() == get_text("preset_custom")

        self.lufs_entry.config(state=tk.NORMAL if targets_enabled and is_lufs_custom else tk.DISABLED)
        self.lufs_label.config(state=tk.NORMAL if targets_enabled and is_lufs_custom else tk.DISABLED)
        self.tp_entry.config(state=tk.NORMAL if targets_enabled and is_tp_custom else tk.DISABLED)
        self.tp_label.config(state=tk.NORMAL if targets_enabled and is_tp_custom else tk.DISABLED)

        self.lufs_entry.config(style="TEntry")
        self.tp_entry.config(style="TEntry")

        if not is_lufs_custom: self.lufs_entry_var.set(i18n.LUFS_PRESETS.get(self.lufs_preset_var.get(), ""))
        if not is_tp_custom: self.tp_entry_var.set(i18n.TRUE_PEAK_PRESETS.get(self.true_peak_preset_var.get(), ""))

    def _set_status_state(self, key, **kwargs):
        """Applies the requested visual state to the status bar."""
        self._status_state = (key, kwargs)
        if not self._status_hover_active:
            self.status_bar.config(text=get_text(key, **kwargs))

    def _set_status_text(self, text):
        """Updates the status bar text."""
        self._status_state = ("__literal__", {"text": text})
        if not self._status_hover_active:
            self.status_bar.config(text=text)

    def _show_status_hint(self, key, **kwargs):
        """Shows a temporary hint in the status bar."""
        self._status_hover_active = True
        self.status_bar.config(text=get_text(key, **kwargs))

    def _restore_status_bar(self):
        """Restores the default status bar contents."""
        self._status_hover_active = False
        key, kwargs = self._status_state
        if key == "__literal__":
            self.status_bar.config(text=kwargs.get("text", ""))
        else:
            self.status_bar.config(text=get_text(key, **kwargs))

    def update_status_bar(self):
        """Refreshes the status bar with the current process information."""
        if self.is_processing or self.player.is_playing or self.player.is_paused:
            return
        if self.file_list:
            self._set_status_state("status_files_selected", count=len(self.file_list))
        else:
            self._set_status_state("status_program_start_no_files")

    def update_status_bar_default(self):
        """Restores the default status bar message."""
        self._restore_status_bar()

    def _apply_status_message(self, payload):
        """Applies a status message and optional timeout handling."""
        if isinstance(payload, tuple) and len(payload) == 2 and isinstance(payload[0], str):
            key, kwargs = payload
            if isinstance(kwargs, dict):
                self._set_status_state(key, **kwargs)
                return
        if isinstance(payload, str):
            self._set_status_text(payload)
        else:
            self._set_status_text(str(payload))

    def update_process_info(self, message):
        """Updates the process information label."""
        self.process_info.config(state=tk.NORMAL)
        self.process_info.insert(tk.END, message)
        self.process_info.see(tk.END)
        self.process_info.config(state=tk.DISABLED)

    def update_output_format_info(self, event=None):
        """Refreshes the output format summary text."""
        selected_format = self.output_format_var.get()
        self._refresh_operation_controls()
        details = i18n.language_data.get("output_format_details", {}).get(selected_format, None)
        if details:
            sr_choice = self.output_samplerate_var.get()
            quality_choice = self.output_quality_var.get()

            specs_parts = []

            if self.quality_combobox.current() == 0 and selected_format in ("WAV", "FLAC"):
                specs_parts.append(get_text("output_original_bitdepth"))
            else:
                specs_parts.append(quality_choice)

            if self.samplerate_combobox.current() == 0:
                specs_parts.append(get_text("output_original_samplerate"))
            else:
                specs_parts.append(sr_choice)

            if selected_format in ("WAV", "FLAC") or self.operation_var.get() == "convert":
                specs_parts.append(get_text("conversion_mp3_channels" if selected_format == "MP3" else "output_original_channels"))
            else:
                specs_parts.append(get_text("output_stereo_channels"))

            specs_str = f"{get_text('output_specs_header')} " + ", ".join(specs_parts)

            self.output_specs_label.config(text=specs_str)
            self.output_desc_label.config(text=details['description'])
            if selected_format in ("MP3", "M4A", "OGG") and self.operation_var.get() == "normalize":
                self.encoder_headroom_help_label.config(text=get_text("output_encoder_headroom_help"))
                self.encoder_headroom_help_label.grid()
            else:
                self.encoder_headroom_help_label.grid_remove()
            self.output_info_frame.grid()
        else:
            self.output_specs_label.config(text="")
            self.output_desc_label.config(text="")
            self.output_info_frame.grid_remove()

    def _wrap_output_format_info(self, event):
        """Keep format guidance readable when the settings panel is resized."""
        width = max(120, event.width)
        for label in (self.output_specs_label, self.output_desc_label, self.encoder_headroom_help_label):
            label.configure(wraplength=width)

    def update_mode_help_text(self, *_args):
        """Describe the selected mode, including profile-driven changes."""
        key = "mode_help_dynamic" if self.mode_var.get() == "dynamic" else "mode_help_linear"
        self.mode_help_label.configure(text=get_text(key))

    def update_mastering_help_text(self, event=None):
        """Refreshes the mastering help text for the active preset."""
        if not hasattr(self, "mastering_help_label"): return
        self.mastering_help_label.config(text=i18n.get_mastering_help_text(self.mastering_preset_var.get()))
        self._wrap_mastering_help()

    def _wrap_mastering_help(self, event=None):
        """Reserve enough lines for every preset at the current width and language."""
        width = max(120, self.mastering_help_frame.winfo_width())
        self.mastering_help_label.configure(wraplength=width)
        self.help_measure_label.configure(wraplength=width)
        heights = []
        for preset in MASTERING_PRESET_NAMES:
            self.help_measure_label.configure(text=i18n.get_mastering_help_text(preset))
            heights.append(self.help_measure_label.winfo_reqheight())
        height = max(heights)
        if int(self.mastering_help_frame.cget("height")) != height:
            self.mastering_help_frame.configure(height=height)

    def toggle_controls(self, enable=True, for_playback=False):
        """Enables or disables controls while a task is running."""
        self._controls_enabled = bool(enable)
        state = tk.NORMAL if enable else "disabled"
        readonly_state = "readonly" if enable else "disabled"

        queue_btn_state = tk.NORMAL if for_playback else state

        self.add_files_button.config(state=queue_btn_state)
        self.add_folder_button.config(state=queue_btn_state)
        self.remove_files_button.config(state=queue_btn_state)

        self.analyze_button.config(state=state)
        self.start_button.config(state=state)
        self.verify_checkbutton.config(state=state)
        headroom_state = state if self.output_format_var.get() in ("MP3", "M4A", "OGG") else "disabled"
        self.encoder_headroom_spin.config(state=headroom_state)
        self.encoder_headroom_label.config(state=headroom_state)
        self.update_headroom_validation()
        self.results_button.config(state="normal" if enable and self.normalization_results else "disabled")
        self.analysis_results_button.config(state="normal" if enable and self.analysis_results else "disabled")

        if for_playback:
            selection = self.file_listbox.selection()
            self.info_button.config(state="normal" if selection else "disabled")
        else:
            self.info_button.config(state=state)

        for combo in [self.lufs_combobox, self.tp_combobox, self.mastering_combobox, self.output_combobox, self.samplerate_combobox, self.quality_combobox]:
            combo.config(state=readonly_state)

        self.radio_linear.config(state=state)
        self.radio_dynamic.config(state=state)

        if not for_playback:
            self.cancel_button.config(state="normal" if not enable else "disabled")

        self._refresh_operation_controls()
        if enable:
            self.update_player_button_states()

    def update_player_button_states(self, event=None):
        """Synchronizes playback button states with the player."""
        selection = self.file_listbox.selection()
        if selection:
            index = self.file_listbox.index(selection[0])
            file_path = self.file_list[index]
            if self.inspector_window is not None and self.inspector_window.win.winfo_exists():
                self.inspector_window.update_file(file_path)

        if self.player.is_playing:
            if self.player.is_paused:
                self.play_button.config(state='normal')
                self.pause_button.config(state='normal')
                self.stop_button.config(state='normal')
            else:
                self.play_button.config(state='disabled')
                self.pause_button.config(state='normal')
                self.stop_button.config(state='normal')

            self.prev_button.config(state='disabled')
            self.next_button.config(state='disabled')

            self.info_button.config(state='normal' if selection else 'disabled')
            return

        play_state = 'normal' if selection else 'disabled'
        nav_state = 'normal' if len(self.file_list) > 1 else 'disabled'

        self.play_button.config(state=play_state)
        self.pause_button.config(state='disabled')
        self.stop_button.config(state='disabled')
        self.prev_button.config(state=nav_state)
        self.next_button.config(state=nav_state)
        self.info_button.config(state=play_state)

    def play_audio(self):
        """Starts playback of the current selection."""
        if self.player.is_paused:
            self.pause_audio()
            return

        if self.player.is_playing or not self.file_listbox.selection(): return
        selected_item = self.file_listbox.selection()[0]
        self.current_track_index = self.file_listbox.index(selected_item)
        self._start_playback(self.current_track_index)

    def pause_audio(self):
        """Toggles playback pause state."""
        if not self.player.is_playing: return
        paused = self.player.toggle_pause()
        if paused is not None:
            playback_file = os.path.basename(self.current_playback_file) if self.current_playback_file else ""
            self._set_status_state("status_playback_paused" if paused else "status_playback_started", file=playback_file)
            self.update_player_button_states()
            self._sync_visualizers()

    def stop_audio(self, show_status=True):
        """Stops playback."""
        self._playback_stop_requested = show_status
        self._playback_suppress_finish = not show_status
        self.player.stop()
        if show_status:
            playback_file = os.path.basename(self.current_playback_file) if self.current_playback_file else ""
            self._set_status_state("status_playback_stopped", file=playback_file)
        self.update_player_button_states()
        self.time_label_var.set("00:00:00 / 00:00:00")
        self.player_progress.config(value=0)
        self._sync_visualizers()

    def seek_audio(self, event):
        """Seeks playback to the requested position."""
        if not self.file_list or self.current_track_index == -1: return
        if self.player.total_duration_sec <= 0: return

        width = self.player_progress.winfo_width()
        if width <= 0: return

        percentage = max(0.0, min(1.0, event.x / width))
        target_sec = percentage * self.player.total_duration_sec

        self.stop_audio(show_status=False)
        self._start_playback(self.current_track_index, start_time_sec=target_sec)

    def play_next(self):
        """Moves playback to the next queue item."""
        if not self.file_list: return
        next_index = (self.current_track_index + 1) % len(self.file_list)
        self._start_playback(next_index)    

    def play_previous(self):
        """Moves playback to the previous queue item."""
        if not self.file_list: return
        prev_index = (self.current_track_index - 1 + len(self.file_list)) % len(self.file_list)
        self._start_playback(prev_index)

    def _start_playback(self, track_index: int, start_time_sec: float = 0.0):
        """Starts playback for the active queue item."""
        if self.player.is_playing: self.stop_audio(show_status=False)

        self.play_button.config(state='disabled')
        self.pause_button.config(state='disabled')
        self.stop_button.config(state='disabled')
        self.prev_button.config(state='disabled')
        self.next_button.config(state='disabled')

        self.current_track_index = track_index

        try:
            item_id = self.file_listbox.get_children()[track_index]
            self.file_listbox.selection_set(item_id)
            self.file_listbox.focus(item_id)
            self.file_listbox.see(item_id)
        except IndexError:
            return

        filepath = self.file_list[track_index]
        self.current_playback_file = filepath
        self._playback_stop_requested = False
        self._playback_suppress_finish = False
        self._playback_error_received = False
        self.player.play(filepath, start_time_sec)
        self._set_status_state("status_playback_started", file=os.path.basename(filepath))
        self._sync_visualizers()

    def show_about(self):
        """Opens the About dialog."""
        if self.about_window is not None and self.about_window.win.winfo_exists():
            self.about_window.win.lift()
            self.about_window.win.focus_set()
            return
        self.about_window = dialogs.AboutDialog(self.root, self.colors)

    def show_options(self):
        """Opens the Options dialog."""
        if self.options_window is not None and self.options_window.win.winfo_exists():
            self.options_window.win.lift()
            self.options_window.win.focus_set()
            return
        self.options_window = dialogs.OptionsDialog(self.root, self, self.colors)

    @staticmethod
    def _task_log_name(task_type):
        """Keep each action's latest log independent of the other actions."""
        return {"analyze": ANALYSIS_LOG_FILE_NAME, "normalize": LOG_FILE_NAME,
                "convert": CONVERSION_LOG_FILE_NAME}[task_type]

    def start_task(self, task_type):
        """Starts the selected processing task in the background."""
        if self.is_processing:
            return
        if task_type in ("normalize", "convert") and self.operation_var.get() != task_type:
            self.operation_var.set(task_type)
        if self.player.is_playing: self.stop_audio()

        if not self._check_ffmpeg_path():
            return

        if not self.file_list:
            messagebox.showwarning(get_text("error_no_files_title"), get_text("error_no_files_message"))
            return

        lufs, tp = None, None
        if task_type != "convert":
            try:
                lufs, tp = float(self.lufs_entry_var.get()), float(self.tp_entry_var.get())
                if not valid_targets(lufs, tp):
                    raise ValueError
            except (ValueError, TypeError):
                messagebox.showerror(get_text("normalization_invalid_lufs_error_title"), get_text("normalization_invalid_lufs_error_message"))
                return

        files_to_process = []
        encoder_headroom_db = 0.0
        if task_type == "normalize" and self.output_format_var.get() in ("MP3", "M4A", "OGG"):
            try:
                encoder_headroom_db = float(self.encoder_headroom_var.get().replace(",", "."))
                if not valid_encoder_headroom(encoder_headroom_db):
                    raise ValueError
            except (ValueError, TypeError):
                messagebox.showerror(get_text("normalization_invalid_lufs_error_title"),
                                     get_text("encoder_headroom_invalid"), parent=self.root)
                return
        if task_type in ("normalize", "convert"):
            suffix = "-Converted" if task_type == "convert" else "-Normalized"
            output_format = self.output_format_var.get()
            output_ext = next((ext for ext, name in AUDIO_FILE_EXTENSIONS if name == output_format), ".tmp")

            input_paths = {os.path.normcase(os.path.realpath(path)) for path in self.file_list}
            output_paths = set()
            for file_path in self.file_list:
                target = os.path.splitext(file_path)[0] + suffix + output_ext
                target_key = os.path.normcase(os.path.realpath(target))
                if target_key in output_paths or target_key in input_paths:
                    messagebox.showerror(get_text("normalization_overwrite_title"),
                                         get_text("processing_duplicate_output", file=target), parent=self.root)
                    return
                output_paths.add(target_key)

            for file_path in self.file_list:
                output_file = os.path.splitext(file_path)[0] + suffix + output_ext
                if os.path.exists(output_file):
                    if messagebox.askyesno(
                        title=get_text("normalization_overwrite_title"),
                        message=get_text("normalization_overwrite_message", file=os.path.basename(output_file)),
                        parent=self.root):
                        files_to_process.append(file_path)
                else:
                    files_to_process.append(file_path)
        else:
            files_to_process = self.file_list.copy()

        if not files_to_process:
            self.update_status_bar_default()
            return

        self.is_cancelled = False
        self.cancel_event = threading.Event()
        cancel_event = self.cancel_event
        if task_type == "normalize":
            self.normalization_results = []
        elif task_type == "analyze":
            self.analysis_results = []
        self.start_tooltip.hide()
        if self.results_window is not None:
            self.results_window.close()
        self._hide_results_tooltips()
        self.toggle_controls(enable=False)
        self.process_info.config(state=tk.NORMAL); self.process_info.delete("1.0", tk.END); self.process_info.config(state=tk.DISABLED)

        self.task_generation += 1
        task_id = self.task_generation
        self.current_task_id = task_id
        self.active_task_total = len(files_to_process)
        self.progress_mode_switched = False

        self.current_task_type = task_type
        self.is_processing = True
        self._animate_spinner()

        self._set_status_state({"analyze": "status_analysis_ready", "normalize": "status_normalization_ready",
                                "convert": "status_conversion_ready"}[task_type])

        self.progressbar.stop()

        self.progressbar.configure(
            mode='determinate',
            maximum=100,
            value=0
        )

        self.root.update_idletasks()

        self.progressbar.configure(
            mode='indeterminate'
        )

        self.progressbar.start(12)

        log_filename = self._task_log_name(task_type)

        if config.single_log_entry_enabled and core.app_logger:
            core.app_logger.log(log_filename, f"--- {datetime.datetime.now()} | {VERSION} | Starting {task_type} batch ---\n", "w")

        processor = FFMpegProcessor(
            config.ffmpeg_path, 
            update_callback=lambda msg, task_id=task_id: self.gui_queue.put(("task", task_id, "info", msg)),
            process_callback=lambda proc: self._track_process(proc, task_id),
            cancel_callback=cancel_event.is_set,
            stage_callback=lambda stage, path: self.gui_queue.put(("task", task_id, "status", (
                "status_verify_running" if stage == "verify" else f"status_{stage}_running",
                {"file": os.path.basename(path)})))
        )

        mode = self.mode_var.get()
        mastering_preset = i18n.get_mastering_preset_name_from_display(self.mastering_preset_var.get()) or DEFAULT_MASTERING_PRESET

        sr_index = self.samplerate_combobox.current()
        quality_index = self.quality_combobox.current()
        output_format = self.output_format_var.get()
        verify_output = self.verify_output_var.get()
        write_encoded_by = config.write_encoded_by

        task_thread = threading.Thread(
            target=self.task_runner,
            args=(task_type, files_to_process, processor, lufs, tp, mode, mastering_preset, task_id,
                  sr_index, quality_index, output_format, verify_output, encoder_headroom_db, write_encoded_by),
        )
        self.task_thread = task_thread
        task_thread.daemon = True
        task_thread.start()

    def show_results(self, task_type="normalize"):
        """Open either session report without discarding the other task's results."""
        results = self.analysis_results if task_type == "analyze" else self.normalization_results
        dialog_class = AnalysisResultsDialog if task_type == "analyze" else ResultsDialog
        if self.is_processing or not results:
            return
        self._hide_results_tooltips()
        if self.results_window is not None and self.results_window.win.winfo_exists():
            if type(self.results_window) is dialog_class:
                self.results_window.win.lift()
                return
            self.results_window.close()
        self.results_window = dialog_class(self.root, self, results, self.colors)

    def _track_process(self, process, task_id):
        if self.current_task_id == task_id:
            self.current_norm_process = process

    def task_runner(self, task_type, files, processor, lufs, tp, mode, mastering_preset,
                    task_id, sr_index, quality_index, output_format, verify_output, encoder_headroom_db=0.0,
                    write_encoded_by=DEFAULT_WRITE_ENCODED_BY):
        """Process immutable settings and publish results through the GUI queue."""
        was_cancelled = False
        had_analysis_errors = False
        for index, file_path in enumerate(files):
            if processor.cancel_callback():
                was_cancelled = True
                break
            base_name = os.path.basename(file_path)
            self.gui_queue.put(("task", task_id, "status", (f"status_{task_type}_running", {"file": base_name})))
            log_file = self._task_log_name(task_type)
            output_file = ""
            processor.last_result = None
            try:
                if task_type == "analyze":
                    return_code, stderr = processor.analyze(file_path)
                    result = AnalysisResult(file_path, lufs, tp)
                    if processor.cancel_callback():
                        result.status = "cancelled"
                    elif return_code == 0:
                        try:
                            result.measurements = parse_analysis(stderr)
                            result.status = "completed" if result.measurements.measurable else "unmeasurable"
                        except ValueError as error:
                            result.error_details = str(error)
                            return_code = -1
                    else:
                        result.error_details = stderr[-10000:]
                    self.gui_queue.put(("task", task_id, "analysis_result", result))
                elif task_type == "convert":
                    output_ext = next(ext for ext, name in AUDIO_FILE_EXTENSIONS if name == output_format)
                    output_file = os.path.splitext(file_path)[0] + "-Converted" + output_ext
                    return_code, stderr = processor.convert(file_path, output_file, output_format, sr_index, quality_index,
                                                            write_encoded_by=write_encoded_by)
                    if return_code == 0:
                        self.gui_queue.put(("task", task_id, "info", get_text("conversion_output_created", file=output_file)))
                else:
                    output_ext = next(ext for ext, name in AUDIO_FILE_EXTENSIONS if name == output_format)
                    output_file = os.path.splitext(file_path)[0] + "-Normalized" + output_ext
                    return_code, stderr = processor.normalize(
                        file_path, output_file, lufs, tp, output_format, sr_index,
                        quality_index, mode, mastering_preset, verify_output, encoder_headroom_db,
                        write_encoded_by=write_encoded_by)
                    if processor.last_result is not None:
                        self.gui_queue.put(("task", task_id, "result", processor.last_result))
            except Exception as error:
                return_code, stderr = -1, str(error)
                if task_type == "normalize":
                    result = processor.last_result or NormalizationResult(
                        file_path, output_file, lufs, tp, mode, mastering_preset, verify_output)
                    result.processing_status = "failed"
                    result.error_details = stderr
                    self.gui_queue.put(("task", task_id, "result", result))
                elif task_type == "analyze":
                    result = AnalysisResult(file_path, lufs, tp,
                                            status="cancelled" if processor.cancel_callback() else "failed",
                                            error_details=stderr)
                    self.gui_queue.put(("task", task_id, "analysis_result", result))

            self.gui_queue.put(("task", task_id, "log", (log_file, f"\n--- File: {file_path} ---\n{stderr}\n", "a")))
            if processor.cancel_callback():
                was_cancelled = True
                break
            if return_code != 0:
                if task_type == "analyze":
                    had_analysis_errors = True
                    self.gui_queue.put(("task", task_id, "progress", index + 1))
                    continue
                result = processor.last_result if task_type == "normalize" else None
                error_code = result.error_code if result is not None else getattr(processor, "last_error_code", "")
                if error_code:
                    error_msg = get_text(error_code)
                else:
                    error_msg = get_text("options_error_ffmpeg_executable_message") if "ffmpeg_not_found" in stderr else stderr
                self.gui_queue.put(("task", task_id, "error", (get_text(f"{task_type}_ffmpeg_error_title"), error_msg)))
                return
            self.gui_queue.put(("task", task_id, "progress", index + 1))
        status = "cancelled" if was_cancelled else "analysis_errors" if had_analysis_errors else "completed"
        self.gui_queue.put(("task", task_id, "finish", status))

    def cancel_task(self):
        """Requests cancellation of the active background task."""
        self.is_cancelled = True
        self.cancel_event.set()
        if self.current_norm_process and self.current_norm_process.poll() is None:
            try:
                self.current_norm_process.terminate()
            except Exception:
                pass
            if os.name == 'nt':
                try:
                    subprocess.run(['taskkill', '/F', '/T', '/PID', str(self.current_norm_process.pid)], creationflags=subprocess.CREATE_NO_WINDOW)
                except Exception:
                    pass
            self.update_process_info(get_text("normalization_cancel_process_message"))

    def process_gui_queue(self):
        """Processes pending GUI events from background workers."""
        try:
            count = 0
            while count < 30:
                message = self.gui_queue.get_nowait()
                if message[0] == "playback":
                    _, playback_id, event, data = message
                    # Delayed player events must not alter another track or a processing run.
                    if playback_id != self.player.current_playback_id or self.is_processing:
                        count += 1
                        continue
                    message = (event, data)
                task = message[0]
                if task == "task":
                    _, msg_task_id, msg_type, data = message
                    if msg_task_id != self.current_task_id:
                        continue

                    if msg_type == "info":
                        self.update_process_info(data)
                    elif msg_type == "status":
                        self._apply_status_message(data)
                    elif msg_type == "progress":
                        if not self.progress_mode_switched:
                            self.progressbar.stop()
                            self.progressbar.config(mode='determinate', maximum=max(1, self.active_task_total), value=0)
                            self.progress_mode_switched = True
                        self.progressbar.config(value=data)
                    elif msg_type == "log":
                        if core.app_logger:
                            core.app_logger.log(*data)
                    elif msg_type == "result":
                        self.normalization_results.append(data)
                    elif msg_type == "analysis_result":
                        self.analysis_results.append(data)
                    elif msg_type == "error":
                        self.task_finished(status="error", message=data)
                    elif msg_type == "finish":
                        self.task_finished(status=data)
                elif task == "info":
                    self.update_process_info(message[1])
                elif task == "status":
                    self._apply_status_message(message[1])
                elif task == "progress":
                    self.progressbar.config(value=message[1])
                elif task == "log":
                    if core.app_logger: core.app_logger.log(*message[1])
                elif task == "error":
                    if self.is_processing:
                        self.task_finished(status="error", message=message[1])
                    else:
                        self._playback_error_received = True
                        messagebox.showerror(message[1][0], message[1][1], parent=self.root)
                elif task == "finish": self.task_finished(status=message[1])
                elif task == "toggle_playback_controls":
                    self.toggle_controls(enable=message[1], for_playback=True)
                    self.update_player_button_states()
                elif task == "update_time":
                    current_sec, total_sec = message[1]
                    self.time_label_var.set(f"{utils.format_time(current_sec)} / {utils.format_time(total_sec)}")
                    if total_sec > 0:
                        self.player_progress.config(maximum=total_sec, value=current_sec)
                    else:
                        self.player_progress.config(maximum=100, value=0)
                elif task == "update_tree_item":
                    item_id, file_path, dur_str, fmt_str, sr_str = message[1]
                    try:
                        if self.file_listbox.exists(item_id):
                            index = self.file_listbox.index(item_id)
                            if (index >= len(self.file_list) or os.path.normcase(os.path.abspath(self.file_list[index]))
                                    != os.path.normcase(os.path.abspath(file_path))):
                                count += 1
                                continue
                            current_values = self.file_listbox.item(item_id, "values")
                            if current_values:
                                self.file_listbox.item(item_id, values=(current_values[0], dur_str, fmt_str, sr_str))
                    except Exception:
                        pass
                elif task == "update_check_result":
                    manual, result = message[1]
                    self._handle_update_check_result(manual, result)
                elif task == "playback_finished":
                    finished_id = message[1] if len(message) > 1 else 0
                    if finished_id == self.player.current_playback_id or finished_id == 0:
                        was_error = self._playback_error_received
                        was_stopped = self._playback_stop_requested
                        suppress_finish = self._playback_suppress_finish
                        self._playback_error_received = False
                        self._playback_stop_requested = False
                        self._playback_suppress_finish = False
                        self.player.is_playing = False
                        self.player.is_paused = False
                        self.toggle_controls(enable=True)
                        self.update_player_button_states()
                        self.time_label_var.set("00:00:00 / 00:00:00")
                        self.player_progress.config(value=0)
                        self._sync_visualizers()
                        if not was_error and not suppress_finish:
                            playback_file = os.path.basename(self.current_playback_file) if self.current_playback_file else ""
                            self._set_status_state("status_playback_stopped" if was_stopped else "status_playback_finished", file=playback_file)

                count += 1
        except Empty:
            pass
        except Exception as e:
            self.update_process_info(f"\n[GUI Queue Error]: {str(e)}\n")

        self.root.after(100, self.process_gui_queue)

    def task_finished(self, status, message=None):
        """Finalizes the UI after a task completes."""
        self.toggle_controls(enable=True)
        self.progressbar.stop()
        self.is_processing = False
        self.spinner_label.config(text="")

        completed_tasks = self.active_task_total

        if status in ("completed", "analysis_errors"):
            if completed_tasks > 1:
                self.progressbar.config(
                    mode='determinate',
                    maximum=max(1, completed_tasks),
                    value=completed_tasks
                )
            else:
                self.progressbar.config(mode='determinate', value=0)

            completed_key = ("status_analysis_with_errors" if status == "analysis_errors" else
                             "status_analysis_completed" if self.current_task_type == "analyze" else
                             "status_normalization_completed" if self.current_task_type == "normalize" else
                              "status_conversion_completed" if self.current_task_type == "convert" else "status_completed")
            self._set_status_state(completed_key)
            self.update_process_info(f"\n--- {get_text(completed_key)} ---")
            winsound.MessageBeep(winsound.MB_OK)
        elif status == "cancelled":
             self.progressbar.config(mode='determinate', value=0)
             self._set_status_state("status_cancelled")
             self.update_process_info(f"\n--- {get_text('status_cancelled')} ---")
        elif status == "error":
            self.progressbar.config(mode='determinate', value=0)
            self._set_status_state("status_error")
            if message: messagebox.showerror(message[0], message[1])
            winsound.MessageBeep(winsound.MB_ICONERROR)

        task_type = self.current_task_type
        results = self.analysis_results if task_type == "analyze" else self.normalization_results
        if task_type in ("analyze", "normalize") and results and status in ("completed", "analysis_errors"):
            generation = self.task_generation

            def show_finished_results():
                if self.task_generation == generation:
                    self.show_results(task_type)

            self.root.after_idle(show_finished_results)
        self.current_norm_process = None
        self.current_task_id = None
        self.current_task_type = None
        self.active_task_total = 0
        self.progress_mode_switched = False
