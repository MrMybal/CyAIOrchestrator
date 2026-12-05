import sys
from pathlib import Path

if __name__ == "__main__":
    if getattr(sys,'frozen',False) and Path(sys.executable).stem=='CyAI-CLI':
        from cyai.__main__ import main
    else:
        from cyai.desktop import main
    main()
