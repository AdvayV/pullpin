import sys

if sys.version_info < (3, 11):  # before any import that an old Python can't read
    sys.exit(f"Pullpin needs Python 3.11 or newer. This is {sys.version.split()[0]}, from {sys.executable}")

from pullpin.cli import main  # noqa: E402

sys.exit(main())
