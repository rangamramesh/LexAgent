# Saved embeddings

`vectors.npy` and `manifest.json` hold the embedding of every chunk of the bundled law texts
(`deploy/raw/*.txt`), made with the model named in the manifest. Image builds run
`lexagent ingest --vectors deploy/index`, which re-chunks the texts and reuses a vector only when
the chunk's text hash and the model match, so builds skip the slow embedding step and a stale file
can never change answers.

The `build-index` workflow regenerates these files whenever the texts, the chunker, the embedding
code or the settings change. To make them by hand:

```bash
mkdir -p data/raw && cp deploy/raw/*.txt data/raw/
lexagent ingest --save-vectors deploy/index
```
