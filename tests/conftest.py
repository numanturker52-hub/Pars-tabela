from __future__ import annotations

import pytest
from agent.config import load_config
from agent.orchestrator import AgentOrchestrator


@pytest.fixture
def cfg(tmp_path):
    """Her test icin gecici veritabani ve log dosyasi."""
    config = load_config()
    config["database"] = str(tmp_path / "test.db")
    config["log_file"] = str(tmp_path / "test.log")
    config["audit_log"] = str(tmp_path / "audit.jsonl")
    config["code_project"] = str(tmp_path / "code")
    config["allowed_roots"] = ["*"]
    config["notifications"] = False
    return config


@pytest.fixture
def agent(cfg):
    return AgentOrchestrator(cfg, auto_yes=True)
