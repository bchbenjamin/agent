from personal_ai_api.routes.tasks import _approval_metadata

def test_approval_link_only_when_pending(monkeypatch):
    task={'task_id':'task_'+'a'*24,'status':'approval_required'}
    monkeypatch.setenv('PAI_OWNER_APPROVAL_URL','https://example.test/pi/auth/approvals')
    result=_approval_metadata(task)
    assert result['owner_approval_url'].endswith(task['task_id']+'&intent=approve')
    assert result['owner_action_required']
    assert 'owner_approval_url' not in task
    assert 'owner_approval_url' not in _approval_metadata({'status':'queued'})
    monkeypatch.delenv('PAI_OWNER_APPROVAL_URL')
    assert 'not configured' in _approval_metadata(task)['approval_message']
