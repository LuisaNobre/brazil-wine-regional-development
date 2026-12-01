"""Inventário dos arquivos locais sem carregar bases grandes em memória."""
import argparse
import json
from pathlib import Path


def inventory(root: Path) -> dict:
    data = root / "dados"
    if not data.is_dir():
        raise FileNotFoundError(f"Pasta de dados ausente: {data}")
    rows = [{"path": p.relative_to(root).as_posix(), "bytes": p.stat().st_size,
             "format": p.suffix.lower().lstrip(".")}
            for p in sorted(data.rglob("*")) if p.is_file()]
    return {"files": rows, "count": len(rows), "total_bytes": sum(r["bytes"] for r in rows)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["inventory"])
    parser.add_argument("--root", type=Path, default=Path.cwd())
    args = parser.parse_args()
    root = args.root.resolve()
    report = inventory(root)
    target = root / "artifacts" / "inventory.json"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Inventário: {report['count']} arquivos; {report['total_bytes'] / 1e9:.2f} GB. Relatório: {target}")


if __name__ == "__main__":
    main()
