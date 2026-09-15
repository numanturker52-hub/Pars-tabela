from agent.paths import find_existing_path, resolve_path


def test_find_existing_path_pas():
    found = find_existing_path([r"C:\pas", "pas", r"E:\PAS"])
    if found is None:
        assert resolve_path("pas").upper().endswith("PAS")
        return
    assert "PAS" in found


def test_find_existing_path_missing():
    assert find_existing_path([r"C:\nonexistent_xyz_abc123"]) is None


def test_single_letter_drive():
    assert resolve_path("e").upper().startswith("E:")
