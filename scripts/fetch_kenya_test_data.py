"""
Fetch localized Kenyan procurement, supplier, and 3-way matching test fixtures
from Hugging Face, Kaggle, and GitHub into backend/tests/fixtures/kenya_datasets/.
"""
from __future__ import annotations

import csv
import io
import json
import zipfile
from pathlib import Path

import httpx

OUT_DIR = Path(__file__).resolve().parent.parent / "backend" / "tests" / "fixtures" / "kenya_datasets"


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    with httpx.Client(timeout=30.0, follow_redirects=True) as client:
        # 1. Hugging Face: Kenyan OGA 2024-2025 Procurement Plan
        r_hf_plan = client.get(
            "https://huggingface.co/datasets/Olive254/OGA_KE_ProcurementPlans/resolve/main/OGA%202024-2025%20procurement%20plan.csv"
        )
        r_hf_plan.raise_for_status()
        (OUT_DIR / "hf_oga_ke_procurement_plan_2024_2025.csv").write_bytes(r_hf_plan.content)
        print(f"[HF] Saved hf_oga_ke_procurement_plan_2024_2025.csv ({len(r_hf_plan.content)} bytes)")

        # 2. Hugging Face: 3-Way Matching benchmark cases (sample 25 diverse cases from test split)
        with client.stream(
            "GET",
            "https://huggingface.co/datasets/DevLCodes/three-way-matching-dataset/resolve/main/data/cases_test.jsonl",
        ) as r_hf_3way:
            r_hf_3way.raise_for_status()
            lines = []
            for line in r_hf_3way.iter_lines():
                if line:
                    lines.append(line)
                if len(lines) >= 25:
                    break
        (OUT_DIR / "hf_three_way_matching_sample.jsonl").write_text("\n".join(lines) + "\n", encoding="utf-8")
        print(f"[HF] Saved hf_three_way_matching_sample.jsonl ({len(lines)} cases)")

        # 3. GitHub: Kenyan OCDS tender releases (timmKal01/ke-tenders-audit)
        with client.stream(
            "GET",
            "https://raw.githubusercontent.com/timmKal01/ke-tenders-audit/main/data/clean/releases.jsonl",
        ) as r_gh:
            r_gh.raise_for_status()
            gh_lines = []
            for line in r_gh.iter_lines():
                if line:
                    gh_lines.append(line)
                if len(gh_lines) >= 30:
                    break
        (OUT_DIR / "github_ke_ocds_releases.jsonl").write_text("\n".join(gh_lines) + "\n", encoding="utf-8")
        print(f"[GitHub] Saved github_ke_ocds_releases.jsonl ({len(gh_lines)} releases)")

        # 4. Kaggle: World Bank Procurement Notices filtered to Kenya
        r_kg = client.get("https://www.kaggle.com/api/v1/datasets/download/theworldbank/procurement-notices")
        r_kg.raise_for_status()
        with zipfile.ZipFile(io.BytesIO(r_kg.content)) as zf:
            csv_name = next(n for n in zf.namelist() if n.lower().endswith(".csv"))
            with zf.open(csv_name) as f:
                text_stream = io.TextIOWrapper(f, encoding="utf-8", errors="replace")
                reader = csv.DictReader(text_stream)
                kenya_rows = []
                for row in reader:
                    country_val = (row.get("Country Name") or row.get("Country Code") or "").strip().lower()
                    if "kenya" in country_val or country_val == "ke":
                        kenya_rows.append(row)
                        if len(kenya_rows) >= 50:
                            break
                fieldnames = reader.fieldnames or []

        kg_out = OUT_DIR / "kaggle_worldbank_kenya_procurement.csv"
        with kg_out.open("w", encoding="utf-8", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=fieldnames)
            writer.writeheader()
            writer.writerows(kenya_rows)
        print(f"[Kaggle] Saved kaggle_worldbank_kenya_procurement.csv ({len(kenya_rows)} Kenya rows)")

        # Metadata provenance manifest
        manifest = {
            "sources": [
                {
                    "platform": "Hugging Face",
                    "dataset": "Olive254/OGA_KE_ProcurementPlans",
                    "file": "hf_oga_ke_procurement_plan_2024_2025.csv",
                },
                {
                    "platform": "Hugging Face",
                    "dataset": "DevLCodes/three-way-matching-dataset",
                    "file": "hf_three_way_matching_sample.jsonl",
                },
                {
                    "platform": "GitHub",
                    "dataset": "timmKal01/ke-tenders-audit",
                    "file": "github_ke_ocds_releases.jsonl",
                },
                {
                    "platform": "Kaggle",
                    "dataset": "theworldbank/procurement-notices (filtered Country=Kenya)",
                    "file": "kaggle_worldbank_kenya_procurement.csv",
                },
            ]
        }
        (OUT_DIR / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
