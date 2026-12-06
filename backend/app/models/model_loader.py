import os
import warnings

# Suppress noisy environment and framework warnings
os.environ["USE_TF"] = "0"
os.environ["USE_TORCH"] = "1"
os.environ["HF_HUB_DISABLE_SYMLINKS_WARNING"] = "1"
os.environ["HF_HUB_DISABLE_PROGRESS_BARS"] = "1"
os.environ["TOKENIZERS_PARALLELISM"] = "false"

# Filter out unauthenticated HF Hub warning and model pooler unexpected keys notices
warnings.filterwarnings("ignore", category=UserWarning)
warnings.filterwarnings("ignore", message=".*HF_TOKEN.*")
warnings.filterwarnings("ignore", message=".*unauthenticated requests.*")
warnings.filterwarnings("ignore", message=".*RobertaForSequenceClassification.*")

import time
import threading
from backend.app.config.settings import settings, is_nlp_models_enabled

_torch = None
_hf_pipeline = None
_ml_import_lock = threading.Lock()


class NLPModelsDisabledError(RuntimeError):
    """Raised centrally when PyTorch/Transformers/RoBERTa loading is attempted while ENABLE_NLP_MODELS=false."""


def _require_nlp_models_enabled() -> None:
    if not is_nlp_models_enabled():
        raise NLPModelsDisabledError(
            "Optional PyTorch/RoBERTa NLP models are disabled (ENABLE_NLP_MODELS=false)."
        )


def _ensure_ml_imports():
    """Lazily imports PyTorch & Transformers only when NLP models are enabled and requested."""
    _require_nlp_models_enabled()
    global _torch, _hf_pipeline
    if _torch is not None and _hf_pipeline is not None:
        return _torch, _hf_pipeline
    with _ml_import_lock:
        if _torch is not None and _hf_pipeline is not None:
            return _torch, _hf_pipeline
        import torch
        from transformers import pipeline, logging as hf_logging
        hf_logging.set_verbosity_error()
        hf_logging.disable_progress_bar()
        try:
            from huggingface_hub.utils import disable_progress_bars, logging as hub_logging
            disable_progress_bars()
            hub_logging.set_verbosity_error()
        except ImportError:
            pass
        _torch = torch
        _hf_pipeline = pipeline
        return _torch, _hf_pipeline

class ModelLoader:
    def __init__(self):
        self._sentiment_model = None
        self._sarcasm_model = None
        self._lock = threading.Lock()
        
    def _load_sentiment(self):
        _require_nlp_models_enabled()
        with self._lock:
            _require_nlp_models_enabled()
            if self._sentiment_model is None:
                t0 = time.time()
                from pathlib import Path
                local_model = Path("models/distilbert")
                if not local_model.exists():
                    _repo_root = next((p for p in Path(__file__).resolve().parents if (p / "pyproject.toml").exists() or (p / "backend").exists() or (p / "Backend").exists()), Path(__file__).resolve().parents[3])
                    local_model = _repo_root / "models" / "distilbert"

                try:
                    _, hf_pipeline = _ensure_ml_imports()
                    self._sentiment_model = hf_pipeline(
                        'text-classification', 
                        model=settings.models.sentiment_model, 
                        framework="pt",
                        device=settings.models.device,
                        top_k=None # Get all scores
                    )
                except Exception as e:
                    # Fallback to local model if remote pipeline had issues
                    if (local_model / "model.safetensors").exists():
                        print(f"Falling back to local DistilBERT model due to: {e}")
                        _, hf_pipeline = _ensure_ml_imports()
                        self._sentiment_model = hf_pipeline(
                            'text-classification', 
                            model=str(local_model), 
                            framework="pt",
                            device=settings.models.device,
                            top_k=None
                        )
                    else:
                        raise e
                print(f"Loaded Sentiment Model in {time.time() - t0:.2f}s")
            return self._sentiment_model

    def _load_sarcasm(self):
        _require_nlp_models_enabled()
        with self._lock:
            _require_nlp_models_enabled()
            if self._sarcasm_model is None:
                t0 = time.time()
                try:
                    _, hf_pipeline = _ensure_ml_imports()
                    self._sarcasm_model = hf_pipeline(
                        'text-classification', 
                        model=settings.models.sarcasm_model, 
                        framework="pt",
                        device=settings.models.device
                    )
                except NLPModelsDisabledError:
                    raise
                except Exception as e:
                    print(f"Warning loading sarcasm model: {e}")
                    self._sarcasm_model = None
                print(f"Loaded Sarcasm Model in {time.time() - t0:.2f}s")
            return self._sarcasm_model

    def get_sentiment(self):
        _require_nlp_models_enabled()
        return self._load_sentiment()
        
    def get_sarcasm(self):
        _require_nlp_models_enabled()
        return self._load_sarcasm()

# Global singleton
loader = ModelLoader()

def no_grad_inference(model, text):
    """
    Helper function to run inference efficiently on CPU without gradient overhead.
    """
    torch_mod, _ = _ensure_ml_imports()
    with torch_mod.no_grad():
        return model(text)

