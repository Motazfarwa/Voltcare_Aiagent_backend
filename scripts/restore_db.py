"""
Restaure le dump pg_dump (format custom) dans la base PGDATABASE (voltcare par défaut).

  python -m scripts.restore_db           → restaure dans une base vide
  python -m scripts.restore_db --clean   → SUPPRIME puis recrée les objets existants (écrase les données !)
"""
import os
import subprocess
import sys
from pathlib import Path

from app.config import settings


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")  # console Windows (cp1252)
    dump = Path(settings.dump_file)
    exe = Path(settings.pg_bin) / ("pg_restore.exe" if os.name == "nt" else "pg_restore")
    if not dump.exists():
        print(f"Dump introuvable : {dump}")
        return 1
    if not exe.exists():
        print(f"pg_restore introuvable : {exe} (réglez PG_BIN)")
        return 1

    clean = "--clean" in sys.argv
    args = [str(exe), "--no-owner", "--no-privileges", "--exit-on-error",
            "-h", settings.pghost, "-p", str(settings.pgport), "-U", settings.pguser, "-d", settings.pgdatabase]
    if clean:
        args += ["--clean", "--if-exists"]
    args.append(str(dump))

    env = {**os.environ, "PGPASSWORD": settings.pgpassword}
    print(f"Restauration de {dump} → base « {settings.pgdatabase} »{' (avec --clean)' if clean else ''}…")
    res = subprocess.run(args, env=env)
    if res.returncode != 0:
        print("\nÉchec. Si les tables existent déjà, relancez avec : python -m scripts.restore_db --clean")
        return res.returncode
    print("Restauration terminée. Vérification : python -m scripts.check_db")
    return 0


if __name__ == "__main__":
    sys.exit(main())
