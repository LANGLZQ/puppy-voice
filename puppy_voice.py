#!/usr/bin/env python3
import sys
from voicecore.cli import main
if __name__=="__main__":
    if len(sys.argv)>1: raise SystemExit(main(sys.argv[1:]))
    from voicecore.gui import run; run()
