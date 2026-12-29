"""Command line: python -m app.cli <command>"""
import argparse, getpass, logging, secrets, sys
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
def main():
    p = argparse.ArgumentParser(); s = p.add_subparsers(dest="cmd", required=True)
    i = s.add_parser("import", help="import archives from data/raw"); i.add_argument("jobs", nargs="*")
    s.add_parser("live", help="refresh real-time feeds"); s.add_parser("seed", help="classical references and first hypotheses"); s.add_parser("evaluate", help="run every registered hypothesis")
    u = s.add_parser("create-user"); u.add_argument("email"); u.add_argument("name"); u.add_argument("role", choices=["admin", "principal", "researcher", "analyst", "viewer"]); u.add_argument("--password-stdin", action="store_true")
    a = p.parse_args()
    if a.cmd == "import": from .ingest import run_all; run_all(a.jobs or None)
    elif a.cmd == "live": from .live import refresh; refresh()
    elif a.cmd == "seed": from .seed import seed; seed()
    elif a.cmd == "evaluate": from .hypotheses import evaluate_all; evaluate_all()
    else:
        from .security import create_user
        pw = sys.stdin.readline().strip() if a.password_stdin else (getpass.getpass("Password (leave empty to generate one): ") if sys.stdin.isatty() else "")
        gen = not pw; pw = pw or secrets.token_urlsafe(14); create_user(a.email, a.name, a.role, pw, must_change=gen); print(f"Created {a.email} as {a.role}." + (f" Temporary password: {pw}" if gen else ""))
if __name__ == "__main__": main()
