# -*- coding: utf-8 -*-
"""Cau hinh chung: repo GitHub, ten tool, duong dan cai dat."""
import os
import json

APP_NAME = "MultiTool Ultimate"
AUTHOR = "Hari"

GITHUB_OWNER = "3DSixStudio"
GITHUB_REPO = "MultiTool"
GITHUB_BRANCH = "main"
RAW_BASE = "https://raw.githubusercontent.com/{0}/{1}/{2}/".format(
    GITHUB_OWNER, GITHUB_REPO, GITHUB_BRANCH)

PACKAGE_DIR = os.path.dirname(os.path.abspath(__file__))
LOCAL_VERSION_FILE = os.path.join(PACKAGE_DIR, "version.json")


def local_manifest():
    try:
        with open(LOCAL_VERSION_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {"version": "0.0.0", "files": []}


def local_version():
    return local_manifest().get("version", "0.0.0")
