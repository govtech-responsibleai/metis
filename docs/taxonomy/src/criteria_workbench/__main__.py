"""CLI: python -m src.criteria_workbench --help."""
import argparse
import json
import math
import os
import sys
from pathlib import Path

from .core import (PROTOCOL, case_hash, digest, documents, lineage_candidates,
                   load_versions, paired_report, retrieve, scorecard, seed_corpus,
                   validate_corpus, validate_lineage, validate_reviews, regression_gate,
                   validate_redundancy, redundancy_summary)

ROOT = Path(__file__).resolve().parents[2]


def read(path, default=None):
    return json.loads(path.read_text()) if path.exists() else default


def write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + '.tmp')
    temporary.write_text(json.dumps(data, ensure_ascii=False, indent=2) + '\n')
    os.replace(temporary, path)


def state(root):
    folder = root / 'data' / 'criteria_workbench'
    corpus = read(folder / 'corpus.json')
    if corpus is None:
        raise ValueError('Run init first')
    validate_corpus(corpus)
    versions = load_versions(root)
    reviews = read(folder / 'reviews.json', [])
    lineage = read(folder / 'lineage.json', [])
    validate_reviews(reviews, versions, corpus['items'])
    validate_lineage(lineage, versions)
    validate_redundancy(read(folder/'redundancy.json',[]),versions)
    return folder, corpus, versions, reviews, lineage


def freeze(root, folder, versions):
    for v in versions:
        dest = folder / 'snapshots' / (v['sha256'] + '.csv')
        raw = (root / v['source']).read_bytes()
        dest.parent.mkdir(parents=True, exist_ok=True)
        if dest.exists():
            if digest(dest.read_bytes()) != v['sha256']:
                raise ValueError('Snapshot integrity failure: ' + str(dest))
        else:
            with dest.open('xb') as handle:
                handle.write(raw)
    write(folder / 'registry.json', [{k: v[k] for k in ('id','source','sha256','identity_note')} | {'criterion_count':len(v['criteria']), 'snapshot': 'snapshots/'+v['sha256']+'.csv'} for v in versions])


def load_vectors(path, docs):
    package = read(path)
    if not package or package.get('documents_hash') != digest(docs):
        raise ValueError('Embedding documents changed; regenerate vectors for this exact corpus/representation')
    if not package.get('model'):
        raise ValueError('Embedding model provenance required')
    vectors = package.get('vectors', [])
    if len(vectors) != len(docs) or not vectors or not vectors[0]:
        raise ValueError('Incorrect embedding row count')
    width = len(vectors[0])
    if width<2:
        raise ValueError('At least two embedding dimensions required')
    result = []
    for v in vectors:
        if len(v) != width or any(type(n) not in (int,float) or not math.isfinite(n) for n in v):
            raise ValueError('Embedding dimensions or values invalid')
        norm = math.sqrt(sum(n*n for n in v))
        if not norm:
            raise ValueError('Zero vector')
        result.append([n/norm for n in v])
    return result, package['model']


def projection(vectors, docs, algorithm, seed=42, neighbors=15, min_dist=0.2):
    if vectors is None:
        return {'available': False, 'reason': 'No semantic embeddings loaded. Lexical similarities are available; no semantic map is fabricated.'}
    try:
        import numpy as np
    except ImportError as exc:
        raise ValueError('Projection needs the optional comparison dependencies') from exc
    x = np.asarray(vectors)
    centered = x - x.mean(axis=0)
    _, singular, right = np.linalg.svd(centered, full_matrices=False)
    xy = centered @ right[:2].T
    variance = float(sum(singular[:2]**2)/sum(singular**2)) if sum(singular**2) else 0
    metadata = {'algorithm': 'PCA', 'explained_variance_2d': variance}
    if algorithm == 'umap':
        try:
            from umap import UMAP
            from sklearn.manifold import trustworthiness
        except ImportError as exc:
            raise ValueError('UMAP needs the optional comparison dependencies') from exc
        if len(x)<4 or neighbors<2 or not 0<=min_dist<=1:
            raise ValueError('UMAP requires at least four documents, neighbors >= 2 and min_dist in [0,1]')
        xy = UMAP(n_components=2, n_neighbors=min(neighbors, len(x)-1), min_dist=min_dist, metric='cosine', random_state=seed).fit_transform(x)
        metadata = {'algorithm':'UMAP', 'seed':seed, 'n_neighbors':min(neighbors,len(x)-1), 'min_dist':min_dist,
                    'trustworthiness_5':float(trustworthiness(x,xy,n_neighbors=min(5,(len(x)-1)//2),metric='cosine'))}
    return {'available': True, **metadata, 'points':[{**d, 'x':float(p[0]), 'y':float(p[1])} for d,p in zip(docs,xy)],
            'note':'One shared fit across all versions and requirements. Distances, empty regions and cluster area are not coverage measurements.'}


def build(root, embeddings=None, expanded=False, algorithm='pca', seed=42, neighbors=15, min_dist=0.2):
    folder, corpus, versions, reviews, lineage = state(root)
    freeze(root, folder, versions)
    docs = documents(versions, corpus['items'], expanded)
    vectors, model = load_vectors(embeddings, docs) if embeddings else (None, None)
    candidates, matrices = retrieve(versions, corpus['items'], docs, vectors)
    comparison = paired_report('v7','v8',corpus['items'],reviews)
    bundle = {
        'schema_version':1, 'protocol':PROTOCOL, 'protocol_hash':digest(PROTOCOL),
        'corpus':corpus, 'corpus_hash':digest(corpus), 'versions':versions, 'reviews':reviews,
        'case_hashes':{r['id']:case_hash(r) for r in corpus['items']},
        'retrieval':{'method':'semantic cosine' if vectors else 'lexical TF-IDF cosine', 'model':model,
                     'representation':'expanded' if expanded else 'core', 'documents_hash':digest(docs)},
        'candidates':candidates, 'similarities':matrices, 'projection':projection(vectors,docs,algorithm,seed,neighbors,min_dist),
        'scorecards':scorecard(versions,corpus['items'],reviews), 'comparison':comparison,
        'lineage_candidates':lineage_candidates(versions), 'lineage':lineage,
        'redundancy_reviews':read(folder/'redundancy.json',[]),
        'redundancy_summary':redundancy_summary(read(folder/'redundancy.json',[]),versions),
        'limitations':['Legacy source is not verified as v1.', 'Unreviewed candidates do not establish coverage.',
                        'No independent heldout claim is made by the starter corpus.', 'Similarity does not establish equivalence or coverage.'],
    }
    bundle['build_id'] = digest(bundle)
    report_dir = root / 'reports'
    report_dir.mkdir(exist_ok=True)
    write(report_dir / 'criteria_comparison.json', bundle)
    # Content-addressed report preserves the basis of past comparisons.
    run = folder / 'runs' / (bundle['build_id'] + '.json')
    if run.exists() and read(run) != bundle:
        raise ValueError('Stored report integrity failure')
    if not run.exists():
        write(run,bundle)
    template = Path(__file__).with_name('dashboard.html').read_text()
    data = json.dumps(bundle,ensure_ascii=False).replace('<','\\u003c').replace('\u2028','\\u2028').replace('\u2029','\\u2029')
    (report_dir / 'criteria_comparison.html').write_text(template.replace('__SEMANTIC_SCRIPT__', Path(__file__).with_name('semantic.js').read_text()).replace('__WORKBENCH_DATA__',data))
    print(f'Built {len(versions)} snapshots, {len(corpus["items"])} reference candidates, {len(reviews)} reviews.')
    print(f'Retrieval: {bundle["retrieval"]["method"]}. Semantic map: {bundle["projection"]["available"]}.')
    print(report_dir / 'criteria_comparison.html')
    return bundle


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root',type=Path,default=ROOT)
    sub = parser.add_subparsers(dest='command',required=True)
    sub.add_parser('init',help='Import development candidates without overwriting an existing corpus')
    sem = sub.add_parser('semantic', help='Download a pinned public model once, cache local embeddings, and build the semantic map')
    sem.add_argument('--projection', choices=['pca','umap'], default='umap')
    sem.add_argument('--offline', action='store_true', help='Require an already cached model')
    sub.add_parser('validate',help='Validate references, review hashes and reviewed lineage')
    sub.add_parser('retire-stale',help='Archive stale assessments after an intentional reference or taxonomy revision')
    compare = sub.add_parser('compare',help='Export paired evidence and a conservative regression gate')
    compare.add_argument('--before',default='v7')
    compare.add_argument('--after',default='v8')
    compare.add_argument('--split',choices=['development','heldout'],default='heldout')
    compare.add_argument('--min-pairs',type=int,default=20)
    compare.add_argument('--max-regressions',type=int,default=0)
    compare.add_argument('--output',type=Path,required=True)
    compare.add_argument('--enforce',action='store_true',help='Exit 3 when the gate needs review')
    b = sub.add_parser('build',help='Build the offline comparison dashboard and report')
    b.add_argument('--embeddings',type=Path)
    b.add_argument('--expanded',action='store_true')
    b.add_argument('--projection',choices=['pca','umap'],default='pca')
    b.add_argument('--seed',type=int,default=42)
    b.add_argument('--neighbors',type=int,default=15)
    b.add_argument('--min-dist',type=float,default=0.2)
    imp = sub.add_parser('import-review',help='Validate and merge a dashboard export; conflicting records require --replace')
    imp.add_argument('file',type=Path)
    imp.add_argument('--replace',action='store_true')
    lin = sub.add_parser('import-lineage',help='Import reviewed rename/split/merge relationships')
    lin.add_argument('file',type=Path)
    red = sub.add_parser('import-redundancy',help='Import reviewed within-version duplicate/distinct pairs')
    red.add_argument('file',type=Path)
    docs = sub.add_parser('embedding-input',help='Export exact texts and hash for an external embedding producer')
    docs.add_argument('output',type=Path)
    docs.add_argument('--expanded',action='store_true')
    em = sub.add_parser('embed',help='Generate sentence embeddings with an explicitly supplied local model')
    em.add_argument('--model-path',type=Path,required=True)
    em.add_argument('--output',type=Path,required=True)
    em.add_argument('--expanded',action='store_true')
    args = parser.parse_args()
    root = args.root.resolve()
    folder = root / 'data' / 'criteria_workbench'
    try:
        if args.command == 'init':
            if not (folder/'corpus.json').exists():
                write(folder/'corpus.json',seed_corpus(root))
            for name in ('reviews','lineage','redundancy'):
                if not (folder/(name+'.json')).exists(): write(folder/(name+'.json'),[])
            folder,corpus,versions,reviews,lineage=state(root)
            freeze(root,folder,versions)
            print(f'Initialized {len(corpus["items"])} candidates. Existing corpus retained when present.')
        elif args.command == 'semantic':
            from .semantic import semantic_build
            semantic_build(root, args.projection, args.offline)
        elif args.command == 'build':
            cached = folder/'embeddings'/'core.json'
            embeddings = args.embeddings
            if embeddings is None and not args.expanded and cached.exists():
                embeddings = cached
            build(root,embeddings,args.expanded,args.projection,args.seed,args.neighbors,args.min_dist)
        elif args.command == 'retire-stale':
            corpus=read(folder/'corpus.json')
            validate_corpus(corpus)
            versions=load_versions(root)
            raw=read(folder/'reviews.json',[])
            kept,stale=[],[]
            for r in raw:
                try: validate_reviews([r],versions,corpus['items'])
                except ValueError as exc:
                    if 'Stale review hashes' not in str(exc): raise
                    stale.append(r)
                else: kept.append(r)
            if stale:
                write(folder/'retired_reviews'/(digest(stale)+'.json'),stale)
                write(folder/'reviews.json',kept)
            print(f'Archived {len(stale)} stale assessments; retained {len(kept)}. Historical report snapshots remain unchanged.')
        else:
            folder,corpus,versions,reviews,lineage=state(root)
            if args.command == 'validate':
                freeze(root,folder,versions)
                print('Corpus, reviews, lineage and snapshots validated.')
            elif args.command == 'compare':
                if args.before==args.after or any(v not in {x['id'] for x in versions} for v in (args.before,args.after)):
                    raise ValueError('Select two distinct registered versions')
                if args.min_pairs<1 or args.max_regressions<0:
                    raise ValueError('Invalid gate thresholds')
                report=paired_report(args.before,args.after,corpus['items'],reviews)
                report['gate']=regression_gate(report,corpus['items'],args.split,args.min_pairs,args.max_regressions)
                report['provenance']={'corpus_hash':digest(corpus),'protocol_hash':digest(PROTOCOL),'taxonomy_hashes':{v['id']:v['sha256'] for v in versions}}
                write(args.output,report)
                print(json.dumps(report['gate'],indent=2))
                if args.enforce and report['gate']['status']!='checks_passed':
                    raise SystemExit(3)
            elif args.command == 'import-review':
                package=read(args.file)
                if package.get('schema_version') != 1 or package.get('protocol_hash') != digest(PROTOCOL):
                    raise ValueError('Review export uses a different protocol')
                updated=package.get('corpus',corpus)
                validate_corpus(updated)
                validate_reviews(package.get('reviews',[]),versions,updated['items'])
                # Existing decisions cannot survive changed requirement text unnoticed.
                combined={(r['version'],r['requirement_id'],r['reviewer'],r['role']):r for r in reviews}
                for r in package.get('reviews',[]):
                    key=(r['version'],r['requirement_id'],r['reviewer'],r['role'])
                    if key in combined and combined[key]!=r and not args.replace:
                        raise ValueError('Conflicting review; inspect before using --replace')
                    combined[key]=r
                validate_reviews(list(combined.values()),versions,updated['items'])
                # All validation occurs before either destination is changed.
                write(folder/'imports'/(digest(package)+'.json'),package)
                write(folder/'corpus.json',updated)
                write(folder/'reviews.json',list(combined.values()))
                print(f'Imported {len(combined)} validated assessments. Run build to refresh reports.')
            elif args.command == 'import-lineage':
                incoming=read(args.file)
                validate_lineage(incoming,versions)
                merged=lineage+[r for r in incoming if r not in lineage]
                write(folder/'lineage.json',merged)
                print(f'Saved {len(merged)} reviewed lineage relations.')
            elif args.command == 'import-redundancy':
                incoming=read(args.file)
                validate_redundancy(incoming,versions)
                existing=read(folder/'redundancy.json',[])
                merged=existing+[r for r in incoming if r not in existing]
                validate_redundancy(merged,versions)
                write(folder/'redundancy.json',merged)
                print(f'Saved {len(merged)} redundancy assessments.')
            else:
                documents_=documents(versions,corpus['items'],args.expanded)
                package={'documents':documents_,'documents_hash':digest(documents_)}
                if args.command == 'embedding-input':
                    write(args.output,package)
                elif args.command == 'embed':
                    if not args.model_path.is_dir(): raise ValueError('Supply a local sentence-transformer model directory; automatic downloads are disabled')
                    try:
                        from sentence_transformers import SentenceTransformer
                    except ImportError as exc:
                        raise ValueError('Install the optional embeddings dependencies first') from exc
                    model=SentenceTransformer(str(args.model_path.resolve()),local_files_only=True,trust_remote_code=False)
                    package['model']={'path':str(args.model_path.resolve()),'files_sha256':digest({str(p.relative_to(args.model_path)):digest(p.read_bytes()) for p in sorted(args.model_path.rglob('*')) if p.is_file()})}
                    package['vectors']=model.encode([d['text'] for d in documents_],normalize_embeddings=True,show_progress_bar=True).tolist()
                    write(args.output,package)
                print(args.output)
    except (ValueError,KeyError,TypeError) as exc:
        parser.exit(2, f'Error: {exc}\n')


if __name__=='__main__':
    main()
