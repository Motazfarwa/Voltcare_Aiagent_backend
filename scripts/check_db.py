"""Vérifie la connexion et affiche le nombre de lignes par table.  Usage : python -m scripts.check_db"""
import sys

from sqlalchemy import inspect, text

from app.database import engine


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")  # console Windows (cp1252)
    try:
        with engine.connect() as conn:
            tables = inspect(conn).get_table_names(schema="public")
            if not tables:
                print("Connexion OK, mais aucune table : lancez « python -m scripts.restore_db ».")
                return 0
            for t in sorted(tables):
                n = conn.scalar(text(f'SELECT count(*) FROM public."{t}"'))
                print(f"{t:<24} {n}")
    except Exception as exc:
        print(f"Connexion impossible : {exc}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
