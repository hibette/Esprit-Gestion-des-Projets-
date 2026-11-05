from chatbot_service import ChatbotService, normalize

def test_normalize():
    text = "Bonjour "
    assert normalize(text) == "bonjour"

def test_chatbot_instance_singleton():
    s1 = ChatbotService.instance()
    s2 = ChatbotService.instance()
    assert s1 is s2

def test_unknown_role():
    service = ChatbotService.instance()
    result = service.ask("unknown", "test", "/tmp")
    assert "Accès refusé" in result["response"]

def test_greeting_response(base_dir):
    service = ChatbotService.instance()
    result = service.ask("stagiaire", "bonjour", base_dir)
    assert result["meta"]["mode"] == "greeting"
