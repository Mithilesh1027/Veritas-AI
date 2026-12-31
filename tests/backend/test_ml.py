from types import SimpleNamespace

from app.services.ml import classifier


def test_ml_reports_not_configured_without_faking():
    r = classifier.predict("anything")
    assert r["label"] == "MODEL_NOT_CONFIGURED"
    assert r["probability"] is None and r["model_name"] is None and r["model_version"] is None


def test_local_classifier_inference_uses_only_configured_directory(tmp_path, monkeypatch):
    model_dir = tmp_path / "local-model"
    model_dir.mkdir()
    monkeypatch.setattr(classifier, "get_settings", lambda: SimpleNamespace(ml_model_path=str(model_dir)))

    class FakeModel:
        config = SimpleNamespace(_name_or_path="local-model", _commit_hash="abc123")

    class FakePipeline:
        model = FakeModel()

        def __call__(self, text, **kwargs):
            assert text == "A claim sentence."
            assert kwargs["truncation"] is True
            return [{"label": "CLAIM", "score": 0.91}]

    monkeypatch.setattr(classifier, "_load_local_classifier", lambda path: FakePipeline())
    result = classifier.predict("A claim sentence.")
    assert result["label"] == "CLAIM" and result["probability"] == 0.91
    assert result["model_name"] == "local-model" and result["model_version"] == "abc123"
    assert "does not determine" in result["message"]
