melcom's FFmpeg Audio Normalizer v4.2.1 - Frostklang Edition

Renaming Files
--------------

Select one track in the file list and press F2, or right-click it and choose Rename. The dialog initially shows the name without its extension. Check Show extension to edit the complete file name. OK applies the rename; Cancel or Escape keeps the original name.

The file is renamed in its current folder. Audio data and title tags stay unchanged, and existing files are not overwritten. The queue and open Audio Properties follow the new path while retaining unsaved metadata edits. Changing the extension requires confirmation and does not convert the audio. Wait for processing, metadata saving or analysis in Audio Properties to finish before renaming.

Processing Profiles
-------------------

Save Profile suggests names such as "Normalization - MP3.json" and "Conversion - MP3.json". You can choose your own name. Normalization profiles store loudness, mastering, verification, encoder headroom and output settings. Conversion profiles store only the output format, sample rate and quality; loading one leaves your normalization settings unchanged. The profile itself selects Normalize or Convert, regardless of its file name or the interface language. Profiles from earlier versions without an action field load as normalization profiles.

Frostklang Theme
----------------

The frostklang theme combines deep blue backgrounds, frost-white text and icy cyan accents. It is activated once on the first start of the Frostklang Edition, including when settings from an earlier edition are reused. You can then select another theme in Options; your choice remains saved on later starts.

Metadata Editing and Copying
----------------------------

In Audio Properties, use Ctrl+Z to undo edits and Ctrl+Y (or Ctrl+Shift+Z) to redo them. Copy on the Details tab transfers all detail fields. Select another track and press Ctrl+V in its properties to fill the fields supported by that format. The Details tab opens automatically. Press Save to write the changes. Pasting all fields is one undoable action. Ordinary copied text goes only into the selected field; Ctrl+C copies only the selected text. Filename and artwork are not transferred.

File - Options includes Write program name to Encoded by, enabled by default. Normalization and conversion then write melcom's FFmpeg Audio Normalizer to the Encoded by field in WAV, MP3, FLAC, M4A and OGG output. Disable the option to retain the source attribution; if the source has no Encoded by value, none is added. The choice is saved globally and remains independent of audio profiles.

Select several tracks with Ctrl or Shift, then open Audio Properties with the information button or choose Edit Shared Album Details from the context menu. Common values are shown; differing values are marked. Only checked fields are saved to the editable tracks. Editing a value checks its field automatically. A checked empty field removes the tag. Titles, track numbers, disc details and BPM remain individual. Only fields supported by every editable file are available. Ctrl+V accepts the shared fields from a copied Details report, and Ctrl+Z undoes the complete paste. The file list shows saved, failed, unavailable and canceled files. Cancel stops after the current file.

Audio Conversion
----------------

Choose Convert under Processing, select the output format, sample rate and quality, then click Start Conversion. For example, an M4A file can be converted to MP3. Every queued file is processed; output files use the suffix -Converted, such as Track-Converted.mp3. Existing output files require confirmation before replacement. Your input files stay unchanged.

Selecting Convert disables loudness targets, mastering, the normalization mode, encoder headroom and output verification. Their values are retained and become available again when you select Normalize. Profiles save the selected action; older profiles open in Normalize.

Conversion applies no loudness normalization, mastering or encoder headroom. LUFS and True Peak targets, the normalization mode and Verify output files are used only by normalization. Metadata and artwork are copied when the output format supports them. MP3 output is limited to mono or stereo; multichannel sources are downmixed to stereo. Conversion is a new encoding pass; converting between lossy formats can reduce audio quality.

Progress, cancellation and completion are shown in the main window. Conversion uses its own conversion.log file, independently of analysis and normalization logs.

Analysis Results
----------------

Use Analyze to measure the files in the queue without changing or encoding the audio. The report opens automatically when the batch finishes and can be reopened with "Analysis results...". It lists loudness, True Peak, loudness range and PLR, with additional signal measurements for each file. The targets selected at analysis start are used only for comparison; signed differences are not a prediction of normalized output. Copy one result or all results, or export the complete report as CSV. Analysis and normalization reports are kept separately for the session; a new run replaces only the report of the same kind. Unmeasurable, failed and canceled files are labeled explicitly. If a file fails, analysis continues with the remaining files. Canceling keeps results already collected.

Output Verification and Results
-------------------------------

Normalization Results offers the same individual and complete clipboard reports and CSV export, including original, target and measured output values, status, processing mode and encoding details.

Both result windows open automatically after a completed analysis or normalization run. Hover over either result button for an explanation, including when it is disabled. After cancellation, collected results remain accessible through the corresponding button.

Loudness Range (LRA) describes variations in loudness over time. Sample Peak is the highest digital sample level; True Peak also accounts for estimated peaks between samples. DC Offset is the signal's DC component.

Loudness in the result tables means integrated loudness over the file, measured in LUFS. Relative Gate Threshold is the relative measurement gate reported by FFmpeg; it is not a compressor threshold or an audio noise gate. Min / Max Sample Value shows signed sample values, not levels in dBFS. Crest Factor compares Sample Peak with RMS; PLR compares True Peak with integrated loudness. LRA describes loudness variation and is not interchangeable with either ratio. The measured bit depth describes the decoded samples, not the bit depth of the file format.

PLR (Peak-to-Loudness Ratio)
PLR is the difference between the maximum True Peak and integrated loudness of the same file. It is shown in LU and complements LRA and crest factor. It is derived from the existing analysis without another measurement pass. Missing or nonfinite measurements are shown as N/A; PLR alone does not rate sound quality.

Window Layout
The default main window measures 1800 x 1100 pixels including its title bar and frame. Saved width and height refer to the complete window. Reset Window Layout asks for confirmation before restoring the default size and divider positions. Choose No to keep your current layout.

Drag the horizontal divider above the process log to change its height. Drag the vertical divider between the files and settings to change their widths. Settings can be scrolled when there is less space. Processing controls remain visible below the work areas.

Window size, divider positions, and maximized state are saved automatically in the Layout section of options.ini and restored at the next start. File - Reset Window Layout restores the built-in layout. Layout is independent of audio profiles and is preserved when changing output format, language, or theme.

After an interface layout update, older saved layouts are checked once at startup. When needed, the window size and dividers are adjusted within screen limits to make the current settings visible. Later layout changes remain saved. Settings remain scrollable on smaller screens.

MP3 and M4A now default explicitly to 320 kbps CBR, independently of the source bitrate. MP3 uses LAME algorithm quality 0. VBR is enabled only by choosing a VBR quality preset; M4A offers q2 and q1. OGG/Vorbis defaults to 320 kbps ABR, which is an average-rate target, not strict CBR. Its VBR quality presets remain explicit alternatives. Older lossy profiles with Original / Default load the new format default; the old Vorbis option labeled 320 kbps (CBR) maps to 320 kbps (ABR). Profiles store the explicit quality selection. Format guidance below Specs explains encoder headroom; the text wraps with the panel. Results and clipboard export include the encoding selection.

"Encoder Headroom (dB)" reserves 0 to 3 dB before MP3, M4A, or OGG encoding to allow for peaks introduced during lossy encoding. It lowers the internal True Peak limit by the specified value, down to FFmpeg's minimum of -9 dBTP. The selected loudness and final True Peak targets remain unchanged. A value of 0 disables the additional margin. The setting is available under Output Format and is stored in profiles. Older profiles default to 0. WAV and FLAC ignore this setting. Results and clipboard export show the requested and applied margin. Output verification measures the encoded file against the selected targets without changing it.

Enable "Verify output files" before starting normalization to measure the finished encoded files. This option is off by default and adds analysis time. File - Options saves the default; profiles can store the selection. Older profiles load with verification disabled.

After processing, open "Results..." to compare original, target, and measured output. Results belong to the most recent normalization batch and stay in memory until another normalization batch starts or the application closes. Copy the selected result for your records.

File creation and verification have separate outcomes. A failed or canceled verification does not discard a successfully created file. Loudness is checked within +/- 0.2 LU; True Peak may exceed the selected limit by at most 0.1 dB for a passing check. LRA is displayed as information without a target test. These are application tolerances, not a certification.

Measures first and requests a fixed gain. FFmpeg can switch to dynamic processing if True Peak or loudness-range limits prevent linear processing. The mastering preset processes the audio before normalization and can change dynamics even when FFmpeg reports Linear. When analysis cannot establish loudness, the two-pass loudness adjustment is skipped and verification cannot pass. Silence and very short files are examples.

Pass counts refer to normalization. Output verification adds a measurement of the encoded file; mastering may also require a separate original-file measurement.

Valid targets are -70 to -5 LUFS and -9 to 0 dBTP. Original / Default preserves supported WAV bit depths, including 64-bit float. Standard lossy encoder settings are used when the source bitrate is incompatible with the output codec. Conflicting output paths are rejected before processing.

Open-source audio normalization using FFmpeg with LUFS and True Peak support.

With this application, you can easily normalize the loudness of your audio files - individually or in batches - using FFmpeg. The processed files are automatically saved in the same folder as the original files.


========================================
QUICK START
========================================

1. Install the FFmpeg Suite

This application requires the following free command-line tools:

- ffmpeg.exe
- ffplay.exe
- ffprobe.exe

Recommended download source:
https://github.com/BtbN/FFmpeg-Builds/releases

For Windows users, the "essentials" or "full" builds are recommended.
Look for a file similar to:

ffmpeg-master-latest-win64-gpl.zip

Extract the archive to any location on your computer.


2. Start the Program and Configure the FFmpeg Path

- Launch AudioNormalizer.exe
- Open: File -> Options
- Select the folder containing ffmpeg.exe, ffplay.exe, and ffprobe.exe

Important:
The application will not function correctly without a valid FFmpeg path.


3. Normalize Your Audio Files

- Use "Add Files" or "Add Folder"
- Choose your preferred LUFS preset
- Select the desired output format
- Click "Start Normalization"

The batch processing progress is displayed live.
Normalized files are created automatically.


4. Audio Preview

- Select a file from the list
- Press the "Play" button

Use the "Previous" and "Next" buttons to navigate through your playlist.


5. Options and Settings

Under:
File -> Options

you can:

- change the FFmpeg path
- switch the program language
- switch the App theme
- configure log file settings
- enable or disable automatic update checks
- optionally include pre-release updates

The update checker only displays a notification and a link to the matching GitHub release. It never downloads or installs updates automatically. A manual check is available under Info -> Check for Updates.


========================================
MASTERING CHARACTER PRESETS
========================================

These names describe the intended sound character, not standardized measurements. The audible result depends on the source material. Compression and soft clipping are applied before loudness normalization; they can reduce peaks as well as change attack and density.

Transparent
Loudness normalization without additional mastering filters. Dynamic normalization can still change dynamics.

Cohesive
Gentle compression and soft clipping for a more cohesive mix. Can reduce dynamics even in Linear mode.

Punchy
Compression and soft clipping aimed at a punchier sound. Can change transients and dynamics even in Linear mode.

Aggressive
Stronger compression and soft clipping for a denser sound. Can reduce dynamics even in Linear mode.


========================================
IMPORTANT NOTES
========================================

FFmpeg Path
Make sure the path to ffmpeg.exe, ffplay.exe, and ffprobe.exe is configured correctly.

ffprobe.exe
This file is used for the time display in the audio player.
Playback will still work without it, but without duration information.

LUFS Presets
The presets help you choose suitable loudness targets for different platforms.
Custom values can also be entered manually.

Output Format
The info box below the format selection displays technical details about the currently selected output format.


========================================
LICENSE
========================================

This software is Open-Source and released under the MIT License.
See:

LICENSE

for additional details.


Enjoy melcom's FFmpeg Audio Normalizer!

Sincerely
melcom
