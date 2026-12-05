"""MongoDB connection helper.

Reads MONGODB_URI (and optionally MONGODB_DB_NAME) from the environment.
Loads .env and atlas-credentials.env if present, so either location works.
"""

from __future__ import annotations

import os
from functools import lru_cache

from dotenv import load_dotenv
from pymongo import MongoClient
from pymongo.database import Database

load_dotenv(".env")
load_dotenv("atlas-credentials.env")


@lru_cache(maxsize=1)
def get_client() -> MongoClient:
    uri = os.environ.get("MONGODB_URI")
    if not uri:
        raise RuntimeError(
            "MONGODB_URI is not set. Put it in .env or atlas-credentials.env."
        )
    return MongoClient(uri)


def get_db() -> Database:
    name = os.environ.get("MONGODB_DB_NAME", "agentdrift")
    return get_client()[name]


if __name__ == "__main__":
    client = get_client()
    client.admin.command("ping")
    print("Connected:", client.address)
