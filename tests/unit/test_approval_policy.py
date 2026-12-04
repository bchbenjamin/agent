import pytest
from control_plane.approval_policy import approval_level
from personal_ai_api.routes.tasks import _approval_metadata

@pytest.mark.parametrize("op,payload",[
    ("exec", {"argv":["hostname"]}),
    ("exec", {"argv":["git","status","--short"]}),
    ("service_status", {"service":"aiida-collector.service"}),
    ("shell", {"command":"cd ~/projects/AI_IDA; grep -nE 'mount|source' raspberry/raspberry_collector.py | tail -20"}),
    ("exec", {"argv":["ls","-la","~/projects"]}),
])
def test_routine(op,payload):
    assert approval_level({"operation":op,"payload":payload})=="routine"

@pytest.mark.parametrize("op,payload",[
    ("exec",{"argv":["rm","-rf","~/projects"]}),
    ("exec",{"argv":["python3","-c","print('x')"]}),
    ("exec",{"argv":["git","reset","--hard"]}),
    ("exec",{"argv":["git","-c","core.pager=evil","status"]}),
    ("shell",{"command":"ls; rm -rf ~/projects"}),
    ("shell",{"command":"ls > ~/.ssh/authorized_keys"}),
    ("shell",{"command":"grep -n mount $(hostname)"}),
    ("shell",{"command":"find . -name 'mount' -delete"}),
    ("shell",{"command":"npm run build"}),
    ("service_restart",{"service":"hermes-auth.service"}),
    ("owner_maintenance",{"action":"deploy_hermes_control_plane","release":"a"*40}),
    ("exec",{"argv":["hostname"],"approval_level":"routine"}),
    ("unknown",{}),
])
def test_critical_by_default(op,payload):
    assert approval_level({"operation":op,"payload":payload,"approval_level":"routine"})=="critical"

def test_risk_metadata_cannot_be_claimed_by_client():
    task={"task_id":"task_"+"a"*24,"status":"approval_required","operation":"exec","payload":{"argv":["rm","fixture"]},"approval_level":"routine"}
    assert _approval_metadata(task)["approval_level"]=="critical"
    assert task["approval_level"]=="routine"
