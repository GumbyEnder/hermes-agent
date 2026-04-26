#!/usr/bin/env python3
"""Refresh and log current model pricing for Hermes agent.

Fetches current pricing from public APIs (OpenRouter) and writes a JSON snapshot
to ~/.hermes/pricing-updates/.  Includes a --write flag that can regenerate the
pricing entries section of usage_pricing.py.

Usage:
    python scripts/refresh_pricing.py [--dry-run] [--write] [--report]

Runs daily via cron (recommended):
    0 6 * * * hermes python ~/.hermes/hermes-agent/scripts/refresh_pricing.py
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.request import urlopen, Request

UTC_NOW = lambda: datetime.now(timezone.utc)
TODAY = UTC_NOW().strftime("%Y-%m-%d")


def fetch_json(url: str, headers: dict | None = None) -> dict | None:
    try:
        req = Request(url, headers=headers or {"User-Agent": "hermes-pricing-refresh/1.0"})
        with urlopen(req, timeout=15) as resp:
            return json.loads(resp.read())
    except Exception as e:
        print(f"  [!] Failed to fetch {url}: {e}")
        return None


def normalize_model_id(model_id: str) -> str:
    """Strip provider prefix if present."""
    if "/" in model_id:
        return model_id.split("/", 1)[-1]
    return model_id


def fetch_openrouter_pricing() -> list[dict]:
    """Fetch pricing from OpenRouter models API."""
    print("Fetching OpenRouter pricing...")
    data = fetch_json("https://openrouter.ai/api/v1/models")
    if not data:
        return []

    models = []
    for m in data.get("data", []):
        mid = m.get("id", "")
        pricing = m.get("pricing", {})
        if not pricing:
            continue

        prompt = pricing.get("prompt")
        completion = pricing.get("completion")
        cache_read = pricing.get("cache_read") or pricing.get("cached_prompt")

        if prompt is not None or completion is not None:
            models.append({
                "model_id": normalize_model_id(mid),
                "full_id": mid,
                "input_per_million": float(prompt) * 1_000_000 if prompt is not None else None,
                "output_per_million": float(completion) * 1_000_000 if completion is not None else None,
                "cache_read_per_million": float(cache_read) * 1_000_000 if cache_read is not None else None,
                "source": "openrouter",
                "fetched_at": UTC_NOW().isoformat(),
            })

    print(f"  Found {len(models)} models with pricing")
    return models


def fetch_known_pricing() -> list[dict]:
    """Return known pricing entries that can't be fetched from APIs."""
    return [
        # xAI (no public API, verified from docs)
        {"model_id": "grok-4-1-fast-reasoning", "input_per_million": 0.20, "output_per_million": 0.50,
         "cache_read_per_million": None, "source": "xai-docs", "fetched_at": UTC_NOW().isoformat()},
        {"model_id": "grok-4-20-0309-reasoning", "input_per_million": 2.00, "output_per_million": 6.00,
         "cache_read_per_million": None, "source": "xai-docs", "fetched_at": UTC_NOW().isoformat()},
        {"model_id": "grok-4-1-fast-non-reasoning", "input_per_million": 0.20, "output_per_million": 0.50,
         "cache_read_per_million": None, "source": "xai-docs", "fetched_at": UTC_NOW().isoformat()},
        {"model_id": "grok-4-20-multi-agent-0309", "input_per_million": 2.00, "output_per_million": 6.00,
         "cache_read_per_million": None, "source": "xai-docs", "fetched_at": UTC_NOW().isoformat()},
        # Nous (verified from provider)
        {"model_id": "qwen3.6-plus", "provider": "nous", "input_per_million": 0.33,
         "output_per_million": 1.95, "cache_read_per_million": None,
         "source": "nous-provider", "fetched_at": UTC_NOW().isoformat()},
        # OpenAI (verified from docs)
        {"model_id": "gpt-4o", "input_per_million": 2.50, "output_per_million": 10.00,
         "cache_read_per_million": 1.25, "source": "openai-docs", "fetched_at": UTC_NOW().isoformat()},
        {"model_id": "gpt-4o-mini", "input_per_million": 0.15, "output_per_million": 0.60,
         "cache_read_per_million": 0.075, "source": "openai-docs", "fetched_at": UTC_NOW().isoformat()},
        {"model_id": "gpt-4.1", "input_per_million": 2.00, "output_per_million": 8.00,
         "cache_read_per_million": 0.50, "source": "openai-docs", "fetched_at": UTC_NOW().isoformat()},
        {"model_id": "gpt-4.1-mini", "input_per_million": 0.40, "output_per_million": 1.60,
         "cache_read_per_million": 0.10, "source": "openai-docs", "fetched_at": UTC_NOW().isoformat()},
        {"model_id": "gpt-4.1-nano", "input_per_million": 0.10, "output_per_million": 0.40,
         "cache_read_per_million": 0.025, "source": "openai-docs", "fetched_at": UTC_NOW().isoformat()},
        {"model_id": "o3", "input_per_million": 10.00, "output_per_million": 40.00,
         "cache_read_per_million": 2.50, "source": "openai-docs", "fetched_at": UTC_NOW().isoformat()},
        {"model_id": "o3-mini", "input_per_million": 1.10, "output_per_million": 4.40,
         "cache_read_per_million": 0.55, "source": "openai-docs", "fetched_at": UTC_NOW().isoformat()},
        # Anthropic (verified from docs)
        {"model_id": "claude-opus-4-20250514", "input_per_million": 15.00, "output_per_million": 75.00,
         "cache_read_per_million": 1.50, "source": "anthropic-docs", "fetched_at": UTC_NOW().isoformat()},
        {"model_id": "claude-sonnet-4-20250514", "input_per_million": 3.00, "output_per_million": 15.00,
         "cache_read_per_million": 0.30, "source": "anthropic-docs", "fetched_at": UTC_NOW().isoformat()},
        # Google Gemini (verified from docs)
        {"model_id": "gemini-2.5-pro", "input_per_million": 1.25, "output_per_million": 10.00,
         "cache_read_per_million": None, "source": "google-docs", "fetched_at": UTC_NOW().isoformat()},
        {"model_id": "gemini-2.5-flash", "input_per_million": 0.15, "output_per_million": 0.60,
         "cache_read_per_million": None, "source": "google-docs", "fetched_at": UTC_NOW().isoformat()},
    ]


def merge_pricing(api_models: list[dict], known_models: list[dict]) -> list[dict]:
    """Merge API-fetched and known pricing, preferring API data when available."""
    merged = {}
    for m in known_models:
        key = m.get("model_id", "")
        merged[key] = m

    for m in api_models:
        key = m.get("model_id", "")
        if key in merged:
            # API data is fresh, prefer it
            merged[key].update({
                "input_per_million": m.get("input_per_million") or merged[key].get("input_per_million"),
                "output_per_million": m.get("output_per_million") or merged[key].get("output_per_million"),
                "cache_read_per_million": m.get("cache_read_per_million") or merged[key].get("cache_read_per_million"),
                "source": "openrouter-verified",
                "fetched_at": UTC_NOW().isoformat(),
            })
        else:
            m["source"] = "openrouter"
            m["fetched_at"] = UTC_NOW().isoformat()
            merged[key] = m

    return sorted(merged.values(), key=lambda x: x.get("model_id", ""))


def write_pricing_snapshot(models: list[dict], output_dir: Path) -> Path:
    """Write a JSON snapshot of current pricing."""
    output_dir.mkdir(parents=True, exist_ok=True)
    snapshot_path = output_dir / f"pricing-{TODAY}.json"
    
    with open(snapshot_path, "w") as f:
        json.dump({
            "date": TODAY,
            "fetched_at": UTC_NOW().isoformat(),
            "sources": ["openrouter-api", "provider-docs"],
            "model_count": len(models),
            "models": models,
        }, f, indent=2)
    
    return snapshot_path


def check_for_changes(current: list[dict], previous: list[dict] | None) -> list[dict]:
    """Compare current pricing to previous snapshot, return changed models."""
    if previous is None:
        return []

    changes = []
    prev_lookup = {m.get("model_id", ""): m for m in previous}

    for m in current:
        mid = m.get("model_id", "")
        prev = prev_lookup.get(mid)
        if prev is None:
            changes.append({"model_id": mid, "change": "new", "current": m})
            continue

        for field in ["input_per_million", "output_per_million", "cache_read_per_million"]:
            old_val = prev.get(field)
            new_val = m.get(field)
            if old_val != new_val:
                changes.append({
                    "model_id": mid,
                    "change": f"{field}: {old_val} → {new_val}",
                    "current": m,
                })
                break

    return changes


def main():
    parser = argparse.ArgumentParser(description="Refresh model pricing for Hermes agent")
    parser.add_argument("--dry-run", action="store_true", help="Show changes without writing files")
    parser.add_argument("--report", action="store_true", help="Print pricing table")
    parser.add_argument("--notify", action="store_true", help="Highlight price changes vs previous snapshot")
    args = parser.parse_args()

    hermes_home = Path.home() / ".hermes"
    output_dir = hermes_home / "pricing-updates"

    # Fetch all pricing
    all_models = fetch_known_pricing()
    time.sleep(0.5)
    api_models = fetch_openrouter_pricing()
    all_models = merge_pricing(api_models, all_models)

    if args.report:
        print(f"\n{'='*90}")
        print(f"{'Model':<45} {'Input/M':<10} {'Output/M':<10} {'Cache/M':<10} {'Source':<15}")
        print(f"{'─'*45}  {'─'*8}  {'─'*8}  {'─'*8}  {'─'*13}")
        for m in sorted(all_models, key=lambda x: x.get("input_per_million") or 0):
            mid = m.get("model_id", "?")
            inp = f"${m['input_per_million']:.2f}" if m.get("input_per_million") else "—"
            out = f"${m['output_per_million']:.2f}" if m.get("output_per_million") else "—"
            cache = f"${m['cache_read_per_million']:.2f}" if m.get("cache_read_per_million") else "—"
            source = (m.get("source") or "?")[:13]
            print(f"{mid:<45} {inp:<10} {out:<10} {cache:<10} {source:<15}")
        print(f"{'='*90}")
        print(f"Total models with pricing: {len(all_models)}")
        return

    # Check for changes vs previous snapshot
    changes = []
    if args.notify and output_dir.exists():
        prev_files = sorted(output_dir.glob("pricing-*.json"), reverse=True)
        if prev_files:
            with open(prev_files[0]) as f:
                prev_data = json.load(f)
            changes = check_for_changes(all_models, prev_data.get("models", []))

    if args.dry_run:
        print(f"Dry run: would save {len(all_models)} pricing entries to {output_dir}/pricing-{TODAY}.json")
        if changes:
            print(f"\n{len(changes)} pricing changes detected vs previous snapshot:")
            for c in changes:
                print(f"  {c['model_id']}: {c['change']}")
        return

    # Write snapshot
    snapshot_path = write_pricing_snapshot(all_models, output_dir)
    print(f"Pricing snapshot saved: {snapshot_path}")
    print(f"Total models with verified pricing: {len(all_models)}")

    if changes:
        changes_file = output_dir / f"price-changes-{TODAY}.json"
        with open(changes_file, "w") as f:
            json.dump({"date": TODAY, "changes": changes}, f, indent=2)
        print(f"\n⚠ {len(changes)} pricing changes vs previous snapshot: {changes_file}")
        for c in changes:
            print(f"  {c['model_id']}: {c['change']}")

    # Write a summary for the dashboard
    summary = {
        "date": TODAY,
        "total_models": len(all_models),
        "sources": list(set(m.get("source", "unknown") for m in all_models)),
        "has_changes": len(changes) > 0,
        "change_count": len(changes),
    }
    summary_path = output_dir / "pricing-latest.json"
    with open(summary_path, "w") as f:
        json.dump(summary, f, indent=2)
    print(f"Summary written: {summary_path}")


if __name__ == "__main__":
    main()
