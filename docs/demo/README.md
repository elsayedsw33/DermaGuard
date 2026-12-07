# Synthetic demo records

`python -m app.seed_demo` creates two fictional patient references and two draft skin cases for the seeded clinic. Their labels start with `SYN-`, and each case note identifies the record as synthetic. The seed is safe to rerun and does not add prediction or diagnosis results.

The images in [`images/`](images/) are simple computer-drawn graphics with a visible **SYNTHETIC — NOT MEDICAL** watermark. They are visual placeholders, not clinical photographs or examples of any condition. Regenerate them from the repository root with:

```powershell
python scripts/generate_synthetic_demo_images.py
```

The clinic workspace lets a signed-in demo user upload a synthetic photo or choose a bundled sample. Either source is sanitized and stored privately alongside the queued case. The optional visit date and examining doctor are saved with the case. Seeded draft cases start without an image.
