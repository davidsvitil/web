# Aktualizace katalogu

```bash
python3 tools/montana/full_scrape.py                    # stáhne CZ/CZK + EN/EUR data ze současného e-shopu
python3 tools/montana/build_catalog.py montana-cans     # vytvoří data/catalog.json a WebP fotky
python3 tools/montana/build_cutouts.py montana-cans     # výřezy + barvy pro pás produktů na úvodní stránce
```
Potřeba: Python 3, Pillow, curl.
