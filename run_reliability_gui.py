"""Launch the general-purpose survey reliability application."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / 'src'))
from reliability_gui import main

if __name__ == '__main__':
    main()
