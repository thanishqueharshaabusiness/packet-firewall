"""The training script's labels must match the answer key. These checks need no PyTorch."""

import importlib.util
import random
from pathlib import Path

from PIL import Image

from packet_verifier.page_sorter import DOC_TYPES, ROTATIONS
from synthetic_packets.generate import Options, build_packet, write_packet
from synthetic_packets.ground_truth import DatasetSplit

SPEC = importlib.util.spec_from_file_location(
    "train_sorter", Path(__file__).resolve().parents[1] / "evals" / "training" / "train_sorter.py"
)
train_sorter = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(train_sorter)


def test_labels_come_from_truth(tmp_path):
    packet = build_packet(DatasetSplit.CLASSIFIER_VAL, 1, Options(double_tow=True))
    write_packet(packet, tmp_path)
    items = train_sorter.load_items(tmp_path, "classifier_val")
    assert len(items) == len(packet.pages)
    by_page = {it["page_number"]: it for it in items}
    for doc in packet.truth.documents:
        for k, page in enumerate(doc.pages):
            it = by_page[page.page_number]
            assert DOC_TYPES[it["doc_type"]] == doc.doc_type
            assert it["first"] == (k == 0)
            assert ROTATIONS[it["rotation"]] == page.degradation.rotation_deg
            assert it["clean"] == (page.degradation == type(page.degradation)())
            assert Image.open(it["path"]).size == (page.width_px, page.height_px)


def test_augment_updates_rotation_label_with_the_turn():
    img = Image.new("RGB", (300, 500), "white")
    seen = set()
    for seed in range(40):
        out, rot = train_sorter.augment(img, 1, random.Random(seed))  # page already turned 90
        k = (rot - 1) % 4
        seen.add(k)
        expected_portrait = k % 2 == 0
        assert (out.size[1] > out.size[0]) == expected_portrait
    assert seen == {0, 1, 2, 3}
