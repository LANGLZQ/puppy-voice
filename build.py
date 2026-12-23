#!/usr/bin/env python3
import subprocess, sys
cmd=[sys.executable,"-m","PyInstaller","--noconfirm","--onefile","--windowed","--name","puppy-voice","--collect-all","voicecore","puppy_voice.py"]
print("Running:"," ".join(cmd)); raise SystemExit(subprocess.call(cmd))
