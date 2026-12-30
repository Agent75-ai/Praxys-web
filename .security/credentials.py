"""Scan tracked sources, patches and commit messages. Never print matching data."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
CONFIG = ROOT / ".security" / "credentials.toml"
# This commit retired the legacy panel. Only the pre-removal occurrences of
# its specific assignment in the old file are classified as historical.
REMOVAL = "55ef77190442555d036d580236bebbe12b98b7fb"
QUIET = dict(cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)


def git(*args):
    return subprocess.run(["git", *args], check=True, **QUIET).stdout


def scan(binary, mode, *args, payload=None):
    # The runner removes the temporary report even when a check fails.
    with tempfile.TemporaryDirectory() as private:
        report = Path(private, "review.json")
        run = subprocess.run([
            binary, mode, "--config", str(CONFIG), "--no-banner", "--redact=100",
            "--ignore-gitleaks-allow", "--gitleaks-ignore-path", private,
            "--exit-code=23", "--report-format=json", "--report-path", str(report),
            "--log-level=error", *args,
        ], input=payload, cwd=ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        if run.returncode not in (0, 23):
            raise RuntimeError(f"Scanner could not finish {mode} (status {run.returncode})")
        data = json.loads(report.read_bytes()) if report.is_file() else []
        if data is None and run.returncode == 0:
            data = []
        if not isinstance(data, list) or bool(data) != (run.returncode == 23):
            raise RuntimeError("Scanner status and report disagree")
        return [(row["RuleID"], row.get("File", ""), row.get("Commit", "")) for row in data]


def retired(hit, history):
    rule, path, revision = hit
    return (rule == "praxys-admin-assignment" and path == "admin.js"
            and revision in history)


def main(binary):
    if git("rev-parse", "--is-shallow-repository").strip() != b"false":
        raise RuntimeError("Complete Git history required")
    history = set(git("rev-list", REMOVAL + "^").decode("ascii").splitlines())
    count = int(git("rev-list", "--count", "--all"))
    current = scan(binary, "dir", ".")
    changes = scan(binary, "git", "--log-opts=--all --full-history -m", ".")
    messages = scan(binary, "stdin", payload=git("log", "--all", "--format=%B"))
    old = sum(retired(hit, history) for hit in changes)
    review = len(changes) - old
    metrics = (f"Revisiones de Git incluidas: {count}. Coincidencias en archivos actuales: "
               f"{len(current)}. En mensajes: {len(messages)}. En la regla antigua retirada: "
               f"{old}. Otras coincidencias en el historial: {review}.")
    print(metrics, flush=True)
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as summary:
            summary.write("### Revisión de credenciales\n\n" + metrics + "\n")
    if old:
        print("::warning::Historical matches in retired code. Keep previously exposed credentials retired.")
    if current or messages or review:
        raise SystemExit("Credential review required. Inspect privately with redaction enabled.")


if __name__ == "__main__":
    main(sys.argv[1])
