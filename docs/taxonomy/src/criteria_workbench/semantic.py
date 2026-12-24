"""Reproducible local embedding pipeline; network used only to fetch public weights."""
from .core import digest, documents

MODEL = 'sentence-transformers/all-MiniLM-L6-v2'
REVISION = '1110a243fdf4706b3f48f1d95db1a4f5529b4d41'


def semantic_build(root, algorithm='umap', offline=False):
    from .__main__ import state, read, write, build, load_vectors
    folder, corpus, versions, _, _ = state(root)
    docs = documents(versions, corpus['items'])
    cache = folder/'embeddings'/'core.json'
    package = read(cache, {})
    if package.get('documents_hash') != digest(docs) or package.get('model', {}).get('revision') != REVISION:
        try:
            from huggingface_hub import snapshot_download
            from sentence_transformers import SentenceTransformer
        except ImportError as exc:
            raise ValueError("Install dependencies: pip install -e '.[comparison,embeddings]'") from exc
        model_dir = folder/'models'/REVISION
        if not offline:
            # Use OS-managed roots (including enterprise CAs), retaining TLS verification.
            import truststore
            truststore.inject_into_ssl()
            snapshot_download(MODEL, revision=REVISION, local_dir=str(model_dir),
                              allow_patterns=['*.json', '*.txt', 'model.safetensors', '1_Pooling/*'])
        if not (model_dir/'model.safetensors').exists():
            raise ValueError('No cached model. Run semantic once with network access.')
        model = SentenceTransformer(str(model_dir.resolve()), local_files_only=True, trust_remote_code=False, device='cpu')
        # Identical texts across versions must produce exactly identical vectors.
        texts = list(dict.fromkeys(d['text'] for d in docs))
        encoded = model.encode(texts, normalize_embeddings=True, show_progress_bar=True)
        lookup = dict(zip(texts, encoded.tolist()))
        lengths = [len(model.tokenizer.encode(t, truncation=False)) for t in texts]
        package = {'documents_hash':digest(docs), 'model':{
            'provider':'local SentenceTransformers', 'name':MODEL, 'revision':REVISION,
            'dimensions':len(encoded[0]), 'max_sequence_length':model.max_seq_length,
            'truncated_unique_texts':sum(n > model.max_seq_length for n in lengths),
            'files_sha256':digest({str(p.relative_to(model_dir)):digest(p.read_bytes()) for p in sorted(model_dir.rglob('*')) if p.is_file() and '.cache' not in p.parts})},
            'vectors':[lookup[d['text']] for d in docs]}
        write(cache, package)
    else:
        print('Using cached embeddings for the exact current documents and pinned model.')
    load_vectors(cache, docs)
    return build(root, cache, algorithm=algorithm)
