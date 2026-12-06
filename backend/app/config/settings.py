import os
from pydantic import BaseModel

class ModelConfig(BaseModel):
    sentiment_model: str = "cardiffnlp/twitter-roberta-base-sentiment-latest"
    sarcasm_model: str = "cardiffnlp/twitter-roberta-base-irony"
    device: int = -1  # -1 for CPU, 0 for GPU
    max_length: int = 512

class FusionConfig(BaseModel):
    # Sarcasm probability must exceed this to trigger fusion re-weighting
    sarcasm_activation_threshold: float = 0.65
    
    # If the literal sentiment is Positive but Sarcasm > threshold, 
    # the Negative sentiment probability will be boosted by this multiplier
    sarcasm_penalty_multiplier: float = 1.5

class ThresholdConfig(BaseModel):
    # If the highest probability class is below this threshold, return Neutral
    adaptive_neutral_threshold: float = 0.55

class AppSettings(BaseModel):
    models: ModelConfig = ModelConfig()
    fusion: FusionConfig = FusionConfig()
    thresholds: ThresholdConfig = ThresholdConfig()

# Global settings instance
settings = AppSettings()


def is_nlp_models_enabled() -> bool:
    """
    Controls whether optional PyTorch/Transformers/RoBERTa NLP model inference
    and lazy model loading are enabled across all endpoints and startup hooks.
    Defaults to True to preserve normal deployments; set ENABLE_NLP_MODELS=false
    for low-memory (<= 1 GB RAM) deployments so no endpoint can load PyTorch or RoBERTa.
    """
    raw = os.getenv("ENABLE_NLP_MODELS")
    if raw is None or not raw.strip():
        return True
    norm = raw.strip().lower()
    if norm in ("false", "0", "no", "off"):
        return False
    return True
