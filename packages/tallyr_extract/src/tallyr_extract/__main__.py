import argparse
from pathlib import Path

from PIL import ImageDraw

from tallyr_extract import LEVELS, TEMPLATES, degrade, rasterize, render_invoice
from tallyr_synth import read_split

DPI = 150
COLORS = {
    "VENDOR": "red", "NUMBER": "blue", "DATE": "green", "PO": "purple",
    "ROUTING": "orange", "ACCOUNT": "brown", "TOTAL": "magenta", "DESC": "teal",
    "QTY": "navy", "PRICE": "olive", "AMOUNT": "gray", "O": "#cccccc",
}  # fmt: skip


def main() -> None:
    parser = argparse.ArgumentParser(
        prog="tallyr_extract", description="Render sample invoices as images"
    )
    parser.add_argument("--data", type=Path, default=Path("data/synthetic"))
    parser.add_argument("--out", type=Path, default=Path("samples"))
    args = parser.parse_args()
    invoice = read_split(args.data, "test").invoices[0].invoice
    args.out.mkdir(parents=True, exist_ok=True)
    for number in range(len(TEMPLATES)):
        rendered = render_invoice(invoice, number)
        image = rasterize(rendered.pdf, DPI)
        boxes = image.copy()
        draw = ImageDraw.Draw(boxes)
        for word in rendered.words:
            scaled = [v * DPI / 72 for v in word.box]
            draw.rectangle(scaled, outline=COLORS[word.label], width=2)
        boxes.save(args.out / f"t{number}_boxes.png")
        for level in LEVELS:
            degrade(image, level, seed=number).save(args.out / f"t{number}_{level}.png")
    print(f"wrote {len(TEMPLATES) * (len(LEVELS) + 1)} images to {args.out}")


if __name__ == "__main__":
    main()
