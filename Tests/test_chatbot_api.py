from chatbot_service import chatbot_answer

def test_chatbot_answer_structure(base_dir):
    res = chatbot_answer("stagiaire", "hello", base_dir)

    assert "response" in res
    assert "meta" in res
    assert res["meta"]["role"] == "stagiaire"

def test_chatbot_error_handling(base_dir):
    res = chatbot_answer("stagiaire", "", base_dir)
    assert "response" in res
