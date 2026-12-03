from node_agent.execution.runner import TaskRunner


def test_trusted_user_shell_and_python_execute_with_existing_limits(tmp_path, monkeypatch):
    monkeypatch.delenv("PAI_EXECUTION_HELPER", raising=False)
    monkeypatch.delenv("PAI_NODE_AGENT_REQUIRE_USER_HELPER", raising=False)
    runner = TaskRunner()

    ps = runner.execute(
        {
            "operation": "shell",
            "payload": {"command": "ps -eo pid,comm | head -n 2", "timeout": 10},
            "trusted_execution": True,
        }
    )
    assert ps["returncode"] == 0
    assert "PID" in ps["stdout"]

    memory = runner.execute(
        {
            "operation": "exec",
            "payload": {"argv": ["free", "-m"], "timeout": 10},
            "trusted_execution": True,
        }
    )
    assert memory["returncode"] == 0
    assert "Mem:" in memory["stdout"]

    python = runner.execute(
        {
            "operation": "exec",
            "payload": {"argv": ["python3", "-c", "print('trusted-python-ok')"]},
            "trusted_execution": True,
        }
    )
    assert python["returncode"] == 0
    assert "trusted-python-ok" in python["stdout"]

    target = tmp_path / "trusted-write.txt"
    write = runner.execute(
        {
            "operation": "exec",
            "payload": {
                "argv": [
                    "python3",
                    "-c",
                    f"from pathlib import Path; Path({str(target)!r}).write_text('created')",
                ]
            },
            "trusted_execution": True,
        }
    )
    assert write["returncode"] == 0
    assert target.read_text() == "created"


def test_untrusted_clients_keep_shell_and_sensitive_command_gates(monkeypatch):
    monkeypatch.delenv("PAI_EXECUTION_HELPER", raising=False)
    monkeypatch.delenv("PAI_NODE_AGENT_REQUIRE_USER_HELPER", raising=False)
    runner = TaskRunner()
    shell = runner.execute(
        {"operation": "shell", "payload": {"command": "echo no"}}
    )
    assert shell["returncode"] == 126
    assert "requires explicit approval" in shell["error"]

    python = runner.execute(
        {
            "operation": "exec",
            "payload": {"argv": ["python3", "-c", "print('no')"]},
        }
    )
    assert python["returncode"] == 1
    assert "without explicit approval" in python["error"]


def test_trusted_execution_still_cannot_escalate_privileges(monkeypatch):
    monkeypatch.delenv("PAI_EXECUTION_HELPER", raising=False)
    monkeypatch.delenv("PAI_NODE_AGENT_REQUIRE_USER_HELPER", raising=False)
    runner = TaskRunner()
    result = runner.execute(
        {
            "operation": "shell",
            "payload": {"command": "sudo systemctl restart personal-ai-api.service"},
            "trusted_execution": True,
        }
    )
    assert result["returncode"] == 1
    assert "privilege escalation is blocked" in result["error"]
