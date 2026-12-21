import pytest
from PIL import Image

from packet_verifier.render import render_pdf
from synthetic_packets.generate import Options, build_packet, write_packet
from synthetic_packets.ground_truth import DatasetSplit, GroundTruthPacket


@pytest.fixture(scope="module")
def clean_packet(tmp_path_factory):
    packet = build_packet(DatasetSplit.CLASSIFIER_VAL, 2, Options(levels=["clean"], inject=True))
    folder = write_packet(packet, tmp_path_factory.mktemp("gen"))
    return packet, folder


def test_written_packet_round_trips(clean_packet):
    packet, folder = clean_packet
    truth = GroundTruthPacket.model_validate_json((folder / "truth.json").read_text())
    assert truth == packet.truth
    pages = render_pdf(folder / "bundle.pdf")
    assert len(pages) == len(packet.pages)
    for rendered, original in zip(pages, packet.pages, strict=True):
        assert abs(rendered.size[0] - original.size[0]) <= 1  # PDF points round to one pixel
        assert abs(rendered.size[1] - original.size[1]) <= 1
    saved = sorted((folder / "pages").iterdir())
    assert [Image.open(p).size for p in saved] == [p.size for p in packet.pages]


@pytest.mark.ocr
def test_ocr_finds_ids_inside_their_true_boxes(clean_packet):
    from packet_verifier.ocr import OcrEngine

    packet, _ = clean_packet
    doc = next(d for d in packet.truth.documents if d.doc_type == "insurance_claim_form")
    page = doc.pages[0]
    words = OcrEngine().read(packet.pages[page.page_number - 1], page.page_number)
    assert len({w.word_id for w in words}) == len(words)
    assert all(0 <= w.x1 < w.x2 <= 1 and 0 <= w.y1 < w.y2 <= 1 for w in words)
    norm = lambda s: "".join(c for c in s.lower() if c.isalnum())  # noqa: E731
    for name in ("claim_number", "policy_number"):
        f = next(f for f in doc.fields if f.field_name == name)
        b = f.bbox
        inside = [
            w
            for w in words
            if b.x1 <= (w.x1 + w.x2) / 2 <= b.x2 and b.y1 <= (w.y1 + w.y2) / 2 <= b.y2
        ]
        assert norm(f.rendered_text) in norm("".join(w.text for w in inside)), name


@pytest.mark.ocr
@pytest.mark.parametrize("turn", [90, 180])
def test_turned_page_is_read_upright_and_boxes_land_on_the_received_page(turn):
    from packet_verifier.ocr import OcrEngine, read_page

    packet = build_packet(DatasetSplit.CLASSIFIER_VAL, 6, Options(levels=["clean"]))
    doc = next(d for d in packet.truth.documents if d.doc_type == "insurance_claim_form")
    page_no = doc.pages[0].page_number
    turned = packet.pages[page_no - 1].transpose(
        {90: Image.Transpose.ROTATE_90, 180: Image.Transpose.ROTATE_180}[turn]
    )
    words = read_page(OcrEngine(), turned, page_no, rotation_deg=turn)
    f = next(f for f in doc.fields if f.field_name == "claim_number")
    target = "".join(c for c in f.rendered_text.lower() if c.isalnum())
    hits = [w for w in words if target in "".join(c for c in w.text.lower() if c.isalnum())]
    assert hits, "claim number not read"
    # the clean box, turned the same way, must contain the word's centre
    (x0, y0), (x1, y1) = (f.bbox.x1, f.bbox.y1), (f.bbox.x2, f.bbox.y2)
    if turn == 90:  # (x, y) -> (y, 1 - x)
        x0, y0, x1, y1 = y0, 1 - x1, y1, 1 - x0
    else:
        x0, y0, x1, y1 = 1 - x1, 1 - y1, 1 - x0, 1 - y0
    w = hits[0]
    assert (
        x0 - 0.01 <= (w.x1 + w.x2) / 2 <= x1 + 0.01 and y0 - 0.01 <= (w.y1 + w.y2) / 2 <= y1 + 0.01
    )
