@echo off
rem Lance le serveur ComfyUI en local (127.0.0.1:8188), sans ouvrir de navigateur.
rem A fermer (Ctrl+C) des que les maillages sont faits : il garde de la memoire video.
cd /d "%~dp0ComfyUI_windows_portable"
python_embeded\python.exe -s ComfyUI\main.py --windows-standalone-build --listen 127.0.0.1 --port 8188 --disable-auto-launch
