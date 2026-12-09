@echo off
REM Roda o Redragon Duo direto pelo Python (sem gerar .exe)
cd /d "%~dp0"
python -m pip install -q -r requirements.txt
python redragon_duo.py %*
