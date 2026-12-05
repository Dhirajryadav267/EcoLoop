# AI Models

EcoLoop's AI features are **assistive and optional**. Every workflow works without them, and no AI output is treated as fact without a person confirming it.

## Hosted models (NVIDIA Build)

| Setting | Model | Used for |
|---|---|---|
| `NVIDIA_MODEL` | `nvidia/nemotron-3.5-bolt-e4b` | Food listing assistant, e-waste explanations, platform assistant |
| `NVIDIA_VISION_MODEL` | `nvidia/nemotron-3-nano-omni-30b-a3b-reasoning` | Suggesting an e-waste category from a photo |

### How they were chosen (measured 2026-12-05)

Candidates came from NVIDIA's public model list (`GET /v1/models`, 31 models at the time). They were tested with [backend/scripts/probe_nvidia_models.py](../backend/scripts/probe_nvidia_models.py), 2 runs per model, from a home connection in India against `integrate.api.nvidia.com`.

**Text task.** Turn a donor message ("leftover veg biryani from today's lunch buffet, around 40 plates, packed in steel containers, pick up before 9pm") into listing JSON. A model passes if it returns valid JSON, extracts quantity 40, and doesn't invent a clock time, temperature or food-safety claim.

| Model | Median latency | Valid JSON | qty = 40 | No invented facts | Notes |
|---|---|---|---|---|---|
| nvidia/nemotron-3.5-bolt-e4b | 1.2 s | 2/2 | 2/2 | 2/2 | **Selected.** Returned `missing_fields: ["null"]` (quirk; see below). |
| minimaxai/minimax-m3.1-flash | 21.4 s | 2/2 | 2/2 | 2/2 | Correct but too slow for Vercel's 30 s limit |
| nvidia/nemotron-3.5-lightning-30b-a3b | 19.0 s | 0/2 | — | — | Used the whole 2,000-token budget on reasoning; empty answer |
| z-ai/glm-5.3-flash | > 90 s | — | — | — | Timed out |
| moonshotai/kimi-k3.1-pro | > 90 s | — | — | — | Timed out |
| mistralai/mistral-large-4-1t-a52b | > 90 s | — | — | — | Timed out |
| google/gemma-3-12b-it | — | — | — | — | 404 for this account despite being listed |

**Vision task.** Pick one category from the e-waste list for a photo showing a tablet in a folio case and several chargers, including a laptop power brick. `charger_adapter` is an acceptable answer.

| Model | Median latency | Answers | Notes |
|---|---|---|---|
| nvidia/nemotron-3-nano-omni-30b-a3b-reasoning | 4.3 s | charger_adapter, charger_adapter | **Selected.** Valid JSON, accurate description |
| nvidia/nemotron-3.5-super-vl-120b-a12b | 11.6 s | laptop (malformed JSON), charger_adapter | Inconsistent |
| moonshotai/kimi-k3.1-pro | — | — | HTTP 503 (provider overloaded) |

**These results show the models work and are fast enough. They are not an accuracy measurement:** one photo and one text prompt cannot establish accuracy. No accuracy figure is claimed anywhere in the product.

## E-waste photo classification (implemented, Phase 4)

`POST /api/v1/ewaste/classify` sends the verified photo to `NVIDIA_VISION_MODEL`. The prompt lists the category slugs and asks for at most three predictions, each with a likelihood. The server:
- keeps only known slugs with likelihoods in [0, 1], sorted, top 3;
- returns `ok` (and pre-selects the category) only when the top likelihood ≥ `EWASTE_CONFIDENCE_THRESHOLD` (default 0.6). Otherwise the result is `low_confidence` and the user must choose;
- treats a missing model, timeout, HTTP error or unparseable reply as `unavailable` / `error`, and the user picks the category manually;
- logs every attempt in `ai_prediction_logs`.

The likelihoods are **the model's own estimates, not calibrated probabilities**, and the UI says so next to them. Because the suggestion is copied from the server log, a client can't fake one.

## Safeguards (implemented with the AI features, Phase 5)

- **Suggestions only.** The AI-predicted e-waste category and the user-confirmed category are stored separately. The user always confirms or corrects, and low-confidence or invalid answers require manual selection.
- **No invented facts.** Prompts forbid inventing times, temperatures or safety claims. The server also rejects such values unless they appear in the donor's own text.
- **Deterministic checks.** Missing listing fields are computed by the server, not taken from the model (see the `missing_fields` quirk above).
- **Validation and fallback.** Every reply is parsed against a Pydantic schema. One retry is allowed, after which the normal form is used. Short timeouts keep requests well inside Vercel's 30 s limit.
- **No private data to the provider.** Only the text or photo the user is submitting is sent; never other users' records or secrets.
- **No hazard decisions from photos.** Disposal safety is never inferred from an image.

## Local classifier (planned)

The brief also calls for a PyTorch MobileNetV3/ResNet18 classifier trained on a properly licensed e-waste dataset. It hasn't been built yet. Before it ships, this section will record the dataset and its license, the training method, and evaluation results measured on a held-out test set. Until then, classification relies on the hosted vision model above, or on manual selection when AI is off.

## Re-running the comparison

```
backend\.venv\Scripts\python backend\scripts\probe_nvidia_models.py --image path\to\photo.jpg
```

The key is asked for without being displayed. Raw replies are saved to `backend/scripts/probe_results.json`, which is excluded from git.
