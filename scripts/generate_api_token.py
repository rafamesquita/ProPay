from hashlib import sha256
from pathlib import Path
from secrets import token_urlsafe
from tempfile import NamedTemporaryFile

destination = Path(__file__).resolve().parents[1] / ".secrets" / "api" / "bookflow_token.sha256"


def main() -> None:
    destination.parent.mkdir(mode=0o755, parents=True, exist_ok=True)
    token = token_urlsafe(32)
    with NamedTemporaryFile(mode="w", encoding="ascii", dir=destination.parent, delete=False) as file:
        temporary_path = Path(file.name)
        file.write(sha256(token.encode()).hexdigest() + "\n")
    try:
        # The non-root API user needs to read the hash through the Docker mount.
        temporary_path.chmod(0o644)
        temporary_path.replace(destination)
    finally:
        temporary_path.unlink(missing_ok=True)
    print(token)


if __name__ == "__main__":
    main()
