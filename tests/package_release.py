"""Verify the built EXE without paid API calls, then package allowlisted files."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import zipfile


def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("version")
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    folder = root / "dist" / ("v" + args.version)
    exe = folder / "BlueArchiveReaderTypecast.exe"
    report = root / "test-output" / ("release-v" + args.version + "-selftest.json")
    report.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run([str(exe), "--self-test-report", str(report)], check=True, timeout=90)
    data = json.loads(report.read_text(encoding="utf-8"))
    assert data["ok"] and data["version"] == args.version + "-typecast"
    assert data["mapped_names"] == 226 and not data["network_called"]
    assert data["name_retry_seconds"] == .2
    assert data["name_fallback_seconds"] == .8
    assert data["voice_tuning"]["키쿄"] == {
        "voice_id": "tc_676cda78bde49be9d17f38e0", "pitch": 1, "tempo": 1.0}
    assert data["voice_tuning"]["주인"] == {
        "voice_id": "tc_67e38d8c771b5511659c4534", "pitch": 0, "tempo": 1.15}
    sys.path.insert(0, str(root))
    from character_voices import CHARACTER_VOICES
    assert data["voice_tuning"] == {
        name: {"voice_id": ident, "tempo": tempo, "pitch": pitch}
        for name, (ident, tempo, pitch) in CHARACTER_VOICES.items()}
    assert data["default_voice_id"] == "tc_676cda78bde49be9d17f38e0"
    assert data["bracket_attenuation_db"] == -10
    for misread, name in (("하마리", "히마리"), ("토기", "토키"), ("고큦트", "골공트")):
        assert data["name_alias_checks"][misread] == name
    assert data["name_alias_checks"]["이부기"] == "이부키"
    assert data["name_alias_checks"]["제리노"] == "체리노"
    assert data["voice_tuning"]["아코"]["voice_id"] == "tc_6aab6f4f07622ec83b7ec21a"
    assert data["voice_tuning"]["사키"]["pitch"] == -2
    assert data["voice_tuning"]["미유"]["tempo"] == .9775
    assert data["individual_voice_settings"]
    assert data["api_console_url"] == "https://studio.typecast.ai/developers/api/api-key"
    for name, pitch, tempo in (("사오리", -1, 1.0), ("아츠코", -1, 1.15),
                              ("오웰", -2, .9), ("데칼코마니", -1, 1.15),
                              ("아리우스", 1, 1.0), ("게헨나", -1, 1.0)):
        assert data["voice_tuning"][name]["pitch"] == pitch
        assert data["voice_tuning"][name]["tempo"] == tempo
    assert data["voice_tuning"]["사오리"]["voice_id"] == "tc_676cda78bde49be9d17f38e0"
    from PyInstaller.archive.readers import CArchiveReader
    archive = CArchiveReader(str(exe))
    modules = set(archive.open_embedded_archive("PYZ.pyz").toc)
    for name in ("app", "speaker_voices", "character_voices", "ocr", "worker", "error_log", "typecast_speech"):
        assert name in modules or name in archive.toc, name
    assert not any(name.split(".")[0] in {"paddle", "paddleocr", "paddle_ocr", "numpy", "cv2", "tests",
                                         "legacy_voice_groups"}
                   for name in modules)
    for name in archive.toc:
        parts = Path(name).parts
        assert not any(part in {".venv", ".venv-paddle", "test-output", "fixtures"} for part in parts)
        assert Path(name).name not in {"settings.json", ".env", "errors.log"}
        # pygame ships its own fallback font; it is not the user's game font.
        assert (not name.lower().endswith((".png", ".jpg", ".ttf"))
                or name.replace("\\", "/") == "pygame/freesansbold.ttf")
    package = folder / ("BlueArchiveReader-Typecast-v" + args.version + "-Windows-x64.zip")
    with zipfile.ZipFile(package, "w", compression=zipfile.ZIP_DEFLATED) as bundle:
        bundle.write(exe, exe.name)
        bundle.write(root / "배포_사용안내.md", "배포_사용안내.md")
        notes = "RELEASE-v" + args.version + ".md"
        bundle.write(root / "docs" / notes, notes)
    with zipfile.ZipFile(package) as bundle:
        assert bundle.testzip() is None
        assert len(bundle.namelist()) == 3
        assert hashlib.sha256(bundle.read(exe.name)).hexdigest() == sha256(exe)
    (folder / "SHA256SUMS.txt").write_text(
        "".join(sha256(path) + "  " + path.name + "\n" for path in (exe, package)), encoding="utf-8")
    print("EXE self-test: passed; no network requests.")
    print("Archive exclusions: passed; no PaddleOCR/models/private files.")
    print("ZIP integrity and embedded EXE hash: passed.")
    print("Assets:", exe.name, package.name, "SHA256SUMS.txt")


if __name__ == "__main__":
    main()
