import json
import tempfile
from pathlib import Path

import pytest

pytest.importorskip("torch")
pytest.importorskip("transformers")

import torch
from tokenizers import (
    ByteLevelBPETokenizer,
    Tokenizer,
    models,
    pre_tokenizers,
    processors,
    trainers,
)
from transformers import (
    LayoutLMv3Tokenizer,
    LiltConfig,
    LiltForTokenClassification,
    PreTrainedTokenizerFast,
)

from tallyr_extract.layout_data import LayoutExample
from tallyr_extract.layout_train import (
    IGNORE,
    LABEL_ID,
    collate,
    encode,
    evaluate,
    predict,
    train,
)

WORDS = ["Invoice", "INV-004556", "Total", "$12.50", "Hex", "bolt,", "heavy", "duty"]


def _example(key: int, words: list[str], labels: list[str]) -> LayoutExample:
    top = 20 * (key % 5 + 1)
    boxes = tuple(
        (min(10 * i, 990), top, min(10 * i + 8, 998), top + 8)
        for i in range(len(words))
    )
    return LayoutExample(
        key=key,
        level="clean",
        template_id=0,
        words=tuple(words),
        boxes=boxes,
        labels=tuple(labels),
    )


def _wordpiece() -> PreTrainedTokenizerFast:
    core = Tokenizer(models.WordPiece(unk_token="[UNK]"))
    core.pre_tokenizer = pre_tokenizers.Whitespace()
    trainer = trainers.WordPieceTrainer(
        vocab_size=120, special_tokens=["[PAD]", "[UNK]", "[CLS]", "[SEP]"]
    )
    core.train_from_iterator([" ".join(WORDS)] * 20, trainer)
    core.post_processor = processors.TemplateProcessing(
        single="[CLS] $A [SEP]",
        special_tokens=[
            ("[CLS]", core.token_to_id("[CLS]")),
            ("[SEP]", core.token_to_id("[SEP]")),
        ],
    )
    return PreTrainedTokenizerFast(
        tokenizer_object=core, pad_token="[PAD]", unk_token="[UNK]"
    )


def _layout_tokenizer() -> LayoutLMv3Tokenizer:
    """The tokenizer class LiLT ships with, built from a tiny local vocabulary."""
    bpe = ByteLevelBPETokenizer()
    bpe.train_from_iterator(
        [" ".join(WORDS)] * 30,
        vocab_size=300,
        special_tokens=["<s>", "<pad>", "</s>", "<unk>", "<mask>"],
    )
    with tempfile.TemporaryDirectory() as folder:
        bpe.save_model(folder)
        vocab = json.loads((Path(folder) / "vocab.json").read_text(encoding="utf-8"))
        lines = (Path(folder) / "merges.txt").read_text(encoding="utf-8").splitlines()
    merges = [tuple(line.split()) for line in lines if line and line[0] != "#"]
    return LayoutLMv3Tokenizer(vocab=vocab, merges=merges, add_prefix_space=True)


TOKENIZER = _wordpiece()
LAYOUT_TOKENIZER = _layout_tokenizer()
BOTH = pytest.mark.parametrize(
    "tokenizer", [TOKENIZER, LAYOUT_TOKENIZER], ids=["wordpiece", "layoutlmv3"]
)
FIELD_EXAMPLES = [
    _example(
        1, ["Invoice", "INV-004556", "Total", "$12.50"], ["O", "NUMBER", "O", "TOTAL"]
    ),
    _example(2, ["Hex", "bolt,", "heavy", "duty"], ["DESC", "DESC", "DESC", "DESC"]),
    _example(3, ["Total", "$12.50", "INV-004556"], ["O", "TOTAL", "NUMBER"]),
]


def _model(
    tokenizer: PreTrainedTokenizerFast = TOKENIZER,
) -> LiltForTokenClassification:
    config = LiltConfig(
        vocab_size=len(tokenizer),
        hidden_size=48,
        num_hidden_layers=2,
        num_attention_heads=2,
        intermediate_size=96,
        channel_shrink_ratio=2,
        max_position_embeddings=520,
        pad_token_id=tokenizer.pad_token_id,
        num_labels=len(LABEL_ID),
    )
    return LiltForTokenClassification(config)


@BOTH
def test_only_the_first_token_of_a_word_is_labeled_and_all_share_its_box(
    tokenizer: PreTrainedTokenizerFast,
) -> None:
    example = FIELD_EXAMPLES[0]
    encoded = encode(tokenizer, example)
    assert encoded.word_ids[0] is None and encoded.word_ids[-1] is None
    assert encoded.labels[0] == IGNORE and encoded.labels[-1] == IGNORE
    seen: set[int] = set()
    for position, word in enumerate(encoded.word_ids):
        if word is None:
            assert encoded.bbox[position] == [0, 0, 0, 0]
            continue
        assert encoded.bbox[position] == list(example.boxes[word])
        if word in seen:
            assert encoded.labels[position] == IGNORE
        else:
            assert encoded.labels[position] == LABEL_ID[example.labels[word]]
            seen.add(word)
    assert seen == set(range(len(example.words)))
    assert len(encoded.word_ids) > len(example.words) + 2  # some words split


@BOTH
def test_pages_longer_than_the_limit_are_cut(
    tokenizer: PreTrainedTokenizerFast,
) -> None:
    long = _example(4, ["Hex", "bolt,"] * 40, ["DESC"] * 80)
    encoded = encode(tokenizer, long, max_length=20)
    assert len(encoded.input_ids) == 20


@BOTH
def test_collate_pads_every_field_to_the_longest_item(
    tokenizer: PreTrainedTokenizerFast,
) -> None:
    items = [encode(tokenizer, e) for e in FIELD_EXAMPLES[:2]]
    batch = collate(items, tokenizer.pad_token_id)
    longest = max(len(i.input_ids) for i in items)
    assert batch["input_ids"].shape == (2, longest)
    assert batch["bbox"].shape == (2, longest, 4)
    short = min(items, key=lambda i: len(i.input_ids))
    row = items.index(short)
    assert batch["labels"][row, -1] == IGNORE or len(short.input_ids) == longest
    assert batch["attention_mask"][row, len(short.input_ids) :].sum() == 0


def test_a_tiny_model_learns_the_fields_and_predicts_one_label_per_word() -> None:
    torch.manual_seed(0)
    model = _model()
    optimizer = torch.optim.AdamW(model.parameters(), lr=3e-3)
    items = [encode(TOKENIZER, e) for e in FIELD_EXAMPLES]
    batch = collate(items, TOKENIZER.pad_token_id)
    model.train()
    for _ in range(150):
        loss = model(**batch).loss
        loss.backward()
        optimizer.step()
        optimizer.zero_grad()
    predicted = predict(model, TOKENIZER, FIELD_EXAMPLES, "cpu")
    assert [len(p) for p in predicted] == [len(e.words) for e in FIELD_EXAMPLES]
    assert predicted == [list(e.labels) for e in FIELD_EXAMPLES]


def test_the_layout_tokenizer_trains_and_predicts_through_the_same_code(
    tmp_path: Path,
) -> None:
    torch.manual_seed(0)
    model = _model(LAYOUT_TOKENIZER)
    history = train(
        model,
        LAYOUT_TOKENIZER,
        FIELD_EXAMPLES * 4,
        {"fit": FIELD_EXAMPLES},
        select_on="fit",
        out_dir=tmp_path / "model",
        device="cpu",
        epochs=3,
        batch_size=4,
        lr=3e-3,
    )
    assert history[-1]["loss"] < history[0]["loss"]
    labels = predict(model, LAYOUT_TOKENIZER, FIELD_EXAMPLES, "cpu")
    assert [len(p) for p in labels] == [len(e.words) for e in FIELD_EXAMPLES]


def test_training_runs_and_keeps_the_best_epoch(tmp_path: Path) -> None:
    torch.manual_seed(0)
    model = _model()
    history = train(
        model,
        TOKENIZER,
        FIELD_EXAMPLES * 4,
        {"fit": FIELD_EXAMPLES},
        select_on="fit",
        out_dir=tmp_path / "model",
        device="cpu",
        epochs=3,
        batch_size=4,
        lr=3e-3,
    )
    assert [row["epoch"] for row in history] == [1.0, 2.0, 3.0]
    assert history[-1]["loss"] < history[0]["loss"]
    assert (tmp_path / "model" / "config.json").exists()
    saved = LiltForTokenClassification.from_pretrained(tmp_path / "model")
    assert saved.config.num_labels == len(LABEL_ID)


def test_words_cut_by_the_length_limit_stay_outside_every_field() -> None:
    model = _model()
    long = _example(5, ["Hex", "bolt,"] * 300, ["DESC"] * 600)
    labels = predict(model, TOKENIZER, [long], "cpu")[0]
    assert len(labels) == 600
    assert labels[-1] == "O"


@BOTH
def test_a_page_without_words_gets_no_labels(
    tokenizer: PreTrainedTokenizerFast,
) -> None:
    empty = _example(6, [], [])
    model = _model(tokenizer)
    results = predict(model, tokenizer, [empty, FIELD_EXAMPLES[0]], "cpu")
    assert results[0] == []
    assert len(results[1]) == 4


def test_evaluation_scores_fields_and_ignores_outside_words_for_field_accuracy() -> (
    None
):
    examples = [
        _example(1, ["a", "b", "c", "d"], ["O", "NUMBER", "TOTAL", "TOTAL"]),
    ]
    report = evaluate(examples, [["O", "NUMBER", "TOTAL", "O"]])
    assert report["accuracy"] == pytest.approx(0.75)
    assert report["field_accuracy"] == pytest.approx(2 / 3)
    assert report["f1_NUMBER"] == pytest.approx(1.0)
    assert report["f1_TOTAL"] == pytest.approx(2 / 3)
    assert "f1_DATE" not in report
