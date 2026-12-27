from locky.storage import COMPANY, OLD_ID, prepare_folder


def old_file(support, name, text):
    path = support / OLD_ID / "Config" / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    path.chmod(0o600)
    return path


def test_creates_folder(tmp_path):
    folder = prepare_folder(tmp_path)
    assert folder == tmp_path / COMPANY / "Locky"
    assert folder.is_dir() and not list(folder.iterdir())


def test_moves_old_files(tmp_path):
    old = old_file(tmp_path, "access.json", "acceso")
    old_file(tmp_path, "language.txt", "fr")
    folder = prepare_folder(tmp_path)
    assert (folder / "access.json").read_text() == "acceso"
    assert (folder / "access.json").stat().st_mode & 0o777 == 0o600
    assert (folder / "language.txt").read_text() == "fr"
    assert not old.exists()


def test_keeps_current_files(tmp_path):
    current = prepare_folder(tmp_path) / "access.json"
    current.write_text("nuevo")
    old = old_file(tmp_path, "access.json", "antiguo")
    prepare_folder(tmp_path)
    assert current.read_text() == "nuevo" and old.exists()
