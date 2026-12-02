"""Résume les tests ratés (sortie de pytest) en annotations GitHub Actions :
elles s'affichent dans l'onglet « Summary » de l'exécution, lisibles sans
ouvrir les journaux.

    python packaging/report_tests.py pytest.log
"""
import re
import sys
from pathlib import Path

log = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("pytest.log")
if not log.exists():
    print("Pas de journal de tests.")
    sys.exit(0)
text = log.read_text(errors="replace")
failed = [ln.strip() for ln in text.splitlines() if ln.startswith(("FAILED ", "ERROR "))]
last = [ln for ln in text.splitlines() if re.search(r"\b(passed|failed|error)\b.* in [\d.]+s", ln)]
if last:
    print(f"::notice title=Tests::{last[-1].strip()}")
for ln in failed[:9]:
    msg = ln.replace("%", "%25").replace("\r", "%0D").replace("\n", "%0A")[:900]
    print(f"::error title=Test raté::{msg}")
if len(failed) > 9:
    print(f"::error title=Tests ratés::… et {len(failed) - 9} autre(s)")
