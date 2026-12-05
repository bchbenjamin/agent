from personal_ai_api.routes.tasks import _approval_metadata
from control_plane.owner_maintenance import owner_message

def test_approval_metadata_points_to_single_click_telegram():
    task={'task_id':'task_'+'a'*24,'status':'approval_required','operation':'shell'}
    result=_approval_metadata(task)
    assert 'owner_approval_url' not in result
    assert result['owner_action_required'] is False
    assert 'Telegram' in result['approval_message']
    assert 'No authenticator code or browser step' in result['approval_message']
    assert 'owner_approval_url' not in _approval_metadata({'status':'queued'})

def test_legacy_owner_action_required_explains_fresh_telegram_request():
    task={'task_id':'task_'+'b'*24,'status':'owner_action_required','operation':'owner_maintenance'}
    result=_approval_metadata(task)
    assert result['owner_action_required'] is True
    assert 'cannot be executed or approved in place' in result['approval_message']
    assert 'fresh request' in result['approval_message']
    assert 'Telegram' in result['approval_message']
    assert 'browser' not in result['approval_message'].lower()
    assert 'authenticator' not in result['approval_message'].lower()

def test_owner_maintenance_instructions_use_installed_executor():
    from pai_mcp.instructions import BRAIN_INSTRUCTIONS
    assert 'constrained Oracle maintenance executor' in BRAIN_INSTRUCTIONS
    assert 'owner-local installer' not in BRAIN_INSTRUCTIONS
    assert 'Report the approval link' not in BRAIN_INSTRUCTIONS
