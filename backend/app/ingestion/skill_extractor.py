"""Taxonomy-based skill extractor for job titles and descriptions."""

import json
import re
from dataclasses import dataclass
from pathlib import Path

from app.core.config import get_settings


@dataclass(frozen=True)
class ExtractedSkill:
    """Canonical skill detected inside a job posting."""

    name: str
    category: str
    confidence: float = 1.0


class SkillExtractor:
    """Extracts normalized technical skills from free text using a curated taxonomy."""

    def __init__(self, taxonomy_file: Path | None = None) -> None:
        settings = get_settings()
        self.taxonomy_file = taxonomy_file or (settings.data_dir / "skills_taxonomy.json")
        self._compiled_rules: list[tuple[str, str, re.Pattern[str]]] = []
        self._load_taxonomy()

    def _load_taxonomy(self) -> None:
        raw_entries = json.loads(self.taxonomy_file.read_text(encoding="utf-8"))
        for entry in raw_entries:
            canonical_name = entry["name"].strip().lower()
            category = entry["category"].strip().lower()
            aliases = entry.get("aliases") or [canonical_name]

            # Sort longer aliases first so multi-word phrases match cleanly
            escaped = [re.escape(alias.strip()) for alias in sorted(aliases, key=len, reverse=True)]
            # Lookarounds handle non-word characters like C++, C#, Node.js, CI/CD reliably
            pattern = re.compile(
                rf"(?<![A-Za-z0-9_])(?:{'|'.join(escaped)})(?![A-Za-z0-9_])",
                flags=re.IGNORECASE,
            )
            self._compiled_rules.append((canonical_name, category, pattern))

    def extract(self, title: str, description: str) -> list[ExtractedSkill]:
        """Return deduplicated skills detected in the job title and description."""
        title_text = title or ""
        desc_text = description or ""
        found: list[ExtractedSkill] = []

        for canonical_name, category, pattern in self._compiled_rules:
            in_title = bool(pattern.search(title_text))
            in_desc = bool(pattern.search(desc_text))
            if in_title or in_desc:
                # Higher confidence when explicitly highlighted in the title or both fields
                confidence = 1.0 if in_title else 0.9
                found.append(
                    ExtractedSkill(
                        name=canonical_name,
                        category=category,
                        confidence=confidence,
                    )
                )

        return found
