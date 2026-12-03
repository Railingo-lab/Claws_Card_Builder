@echo off
rem Card Blank Builder window. Review only: writes to exports\_REVIEW\blank_builder_<time>.
rem Needs Python with Pillow, numpy and opencv-python. Never changes cards.json, masks or the live blanks.
cd /d "%~dp0"
where pythonw >nul 2>nul
if %errorlevel%==0 (
  start "" pythonw "blank_builder_gui.py"
  goto :eof
)
python "blank_builder_gui.py"
if errorlevel 1 pause
