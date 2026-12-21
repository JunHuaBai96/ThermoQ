"""CLI: python -m trist --folder ... --out ..."""

import matplotlib
matplotlib.use('Agg')

from trist.pipeline import main

if __name__ == '__main__':
    raise SystemExit(main())
