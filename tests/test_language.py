from agent.language import is_model_question, looks_english, strip_script_noise


def test_looks_english_true():
    assert looks_english("Sure, I can help you with that.")
    assert looks_english("Here is the file you asked for.")


def test_looks_english_turkish_false():
    assert not looks_english("Tabii, buna yardimci olabilirim.")
    assert not looks_english("Merhaba, nasilsin?")


def test_looks_english_short_false():
    assert not looks_english("OK")
    assert not looks_english("Tamamlandi.")


def test_strip_cjk():
    raw = 'Dil modeli "tr" olarak 選擇 olmuş gibi görünüyorsun.'
    out = strip_script_noise(raw)
    assert "選擇" not in out
    assert "görünüyorsun" in out


def test_is_model_question():
    assert is_model_question("hangi dil modelini kullaniyorsun")
    assert is_model_question("hangi modelini kullanıyorsun")
    assert is_model_question("which model are you using")
    assert not is_model_question("chrome ac")
    assert not is_model_question("ollama calisiyor mu")
