# Training the page sorter on Colab

About 25 minutes on a free T4 GPU: 10 to rebuild the training pages from their seeds, 10–15 to train. Nothing needs uploading.

1. Open a new notebook at https://colab.research.google.com and choose **Runtime → Change runtime type → T4 GPU**.
2. Run these cells in order.

```python
!git clone https://github.com/thanishqueharshaabusiness/packet-firewall.git
%cd packet-firewall
!pip install -q uv
!uv sync --all-packages
```

```python
# Rebuild the two training splits; same seeds, so identical to everyone else's
!uv run python -m synthetic_packets.generate --split classifier_train --count 300 --workers 4 > /dev/null
!uv run python -m synthetic_packets.generate --split classifier_val --count 50 --workers 4 > /dev/null
```

```python
# Optional: a one-minute check that everything is wired up
!uv run --with torch --with timm --with onnx python evals/training/train_sorter.py --smoke --out /tmp/smoke
```

```python
# The real run (downloads ImageNet weights for EfficientNet-B0 from Hugging Face)
!uv run --with torch --with timm --with onnx python evals/training/train_sorter.py --out models/page_sorter
```

```python
!zip -j page_sorter.zip models/page_sorter/*
from google.colab import files
files.download("page_sorter.zip")
```

3. On your Mac, unzip into `~/packet-firewall/models/page_sorter/` (`models/` is not committed). The zip holds three files:
   - `page_sorter.onnx`: the model
   - `page_sorter.json`: labels and input size, read by the library
   - `page_sorter_metrics.json`: the report card. Copy it to `evals/results/page_sorter.json` to commit it, but only if it says `"smoke_run": false`.

The script prints one line per epoch and a final report card comparing the model with two baselines: always guessing the most common page type, and treating every page as its own document.
