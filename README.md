# Penetrator Bot

A Windows screen-based automation tool for the Penetrator arcade minigame in GTA Online.

[Русская документация](docs/README.ru.md)

## Results

**55,840 points** in a live, user-reported run, manually stopped without observed errors. This exceeds the 40,000-point target. All 30 automated tests passed locally.

## How it works

The tool captures the desktop, detects the red player and green targets using NumPy, tracks targets through their six growth stages, and sends standard Windows keyboard events. It does not read or modify game memory, inject DLLs, patch game files, or use network packets.

- Individual target tracking and prioritized shot planning.
- Multiple targets on the same lane handled independently.
- Movement locking and shot pacing to avoid unnecessary backtracking.
- Focus checking and emergency stop.
- Local numeric diagnostics only (no screenshots).

## Download for Windows

[Latest release](https://github.com/ntlzthm8/gta-online-penetrator/releases/latest) — download `PenetratorBot.exe` (Windows x64). No separate Python installation is needed. Place it in a writable folder and run it. The executable is unsigned.

## Requirements (running from source)

- Windows
- Python 3.10 or newer (including Tkinter)
- NumPy

## Getting started

```powershell
python -m pip install -r requirements.txt
python PenetratorBot.py
```

Alternatively, double-click `Start.bat` after installing the dependencies.

Open Penetrator in GTA Online (borderless window mode recommended), then switch focus back to the game. The default field calibration matches the tested 1920 × 1080 layout; recalibrate if necessary.

| Key | Action |
| --- | --- |
| F7 | Capture the screen for calibration; select the top-left and bottom-right corners of the red outer frame |
| F8 | Start or pause; movement direction is calibrated automatically at startup |
| F9 | Emergency stop |

Stop manually when you reach the desired score. The tool does not read the score or restart a finished game.

## Project structure

| File | Purpose |
| --- | --- |
| `PenetratorBot.py` | Tkinter interface and keyboard input |
| `planner.py` | Target tracking and action planning |
| `vision.py` | Color-based detection and geometry |
| `screen_capture.py` | Windows desktop capture |
| `tests/` | Planner, vision and mocked input tests |
| `Start.bat` | Windows launcher |

Run tests from the repository root:

```powershell
python -B -m unittest discover -s tests -v
```

## Limitations and notice

Detection depends on the screen layout and colors. Game updates, display settings or focus changes may require recalibration. The result above is a single reported live run, not a performance guarantee.

Automating gameplay may violate Rockstar Games' rules and may carry account risk, even without modifying the game. This is an independent project, not affiliated with or endorsed by Rockstar Games. No game assets or game source code are included.
