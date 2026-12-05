from personal_ai_api.routes.tasks import _approval_metadata

def test_approval_metadata_points_to_single_click_telegram():
    task={'task_id':'task_'+'a'*24,'status':'approval_required','operation':'shell'}
    result=_approval_metadata(task)
    assert 'owner_approval_url' not in result
    assert result['owner_action_required'] is False
    assert 'Telegram' in result['approval_message']
    assert 'No authenticator code or browser step' in result['approval_message']
    assert 'owner_approval_url' not in _approval_metadata({'status':'queued'})
