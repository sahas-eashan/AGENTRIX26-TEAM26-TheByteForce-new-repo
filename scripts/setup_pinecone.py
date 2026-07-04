"""One-time dev setup: create the TripLoop commerce policy Pinecone index.

Run from the repo root after configuring PINECONE_API_KEY in .env:

    python scripts/setup_pinecone.py

Creates an integrated-embedding index (text in, server-side vectors) that matches
``commerce_clients.query_pinecone_policies`` and ``ingest_pinecone_policy``.

If an older dense-only index already exists, delete it in the Pinecone console and
run this script again.
"""

from __future__ import annotations

import os
import sys
import time
from pathlib import Path

from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parents[1] / ".env")

try:
    from pinecone import Pinecone
except ImportError:
    print("Error: Pinecone is not installed. Run 'pip install pinecone' first.")
    sys.exit(1)

INDEX_NAME = "triploop-commerce-policies"
EMBED_MODEL = "multilingual-e5-large"

api_key = os.getenv("PINECONE_API_KEY")
if not api_key or "replace" in api_key:
    print("Error: PINECONE_API_KEY is missing from your .env file.")
    sys.exit(1)

pc = Pinecone(api_key=api_key)
existing_indexes = {index.name for index in pc.list_indexes()}

if INDEX_NAME in existing_indexes:
    info = pc.describe_index(INDEX_NAME)
    spec = info.spec if hasattr(info, "spec") else {}
    embed = getattr(spec, "embed", None) if spec is not None else None
    if embed is None and isinstance(spec, dict):
        embed = spec.get("embed")
    if embed is None:
        print(
            f"Error: index '{INDEX_NAME}' exists but is not an integrated-embedding index.\n"
            "Delete it in the Pinecone console, then run this script again."
        )
        sys.exit(1)
    print(f"Index '{INDEX_NAME}' already exists with integrated inference.")
else:
    print(f"Creating integrated Pinecone index '{INDEX_NAME}'...")
    pc.create_index_for_model(
        name=INDEX_NAME,
        cloud="aws",
        region="us-east-1",
        embed={
            "model": EMBED_MODEL,
            "field_map": {"text": "text"},
        },
    )
    while not pc.describe_index(INDEX_NAME).status["ready"]:
        print("Waiting for index initialization...")
        time.sleep(2)
    print("Index created successfully!")

index_info = pc.describe_index(INDEX_NAME)
host_url = f"https://{index_info.host}"

print("\n" + "=" * 50)
print("SUCCESS! Your Pinecone Index Host is ready.")
print("=" * 50)
print("\nPlease update your .env file with these lines:")
print(f"PINECONE_INDEX_HOST={host_url}")
print(f"PINECONE_NAMESPACE={INDEX_NAME}")
