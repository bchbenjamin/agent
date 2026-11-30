import pytest
from integrations.beeper.socket_bridge import command

def test_fixed_cli():
    assert command("get_accounts",{})[:2]==["accounts","list"]
    args=command("search_messages",{"query":"--debug","account":"telegram","limit":3})
    assert args[-2:]==["--","--debug"]
    assert "--read-only" in args and "--account=telegram" in args

@pytest.mark.parametrize("tool,args",[
    ("send_message",{}),("get_accounts",{"base_url":"http://example.com"}),
    ("list_messages",{"chatID":"a","limit":51}),
    ("search_messages",{"query":"a","limit":True}),
])
def test_reject_unapproved_arguments(tool,args):
    with pytest.raises(ValueError):command(tool,args)
