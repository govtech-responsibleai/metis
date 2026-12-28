"""Pure comparison logic. Retrieval suggestions never become coverage verdicts."""
import csv
import hashlib
import json
import math
import random
import re
from collections import Counter, defaultdict
from pathlib import Path

STATUSES = ('explicit', 'combination', 'partial', 'missing', 'out_of_scope', 'unresolved')
PROTOCOL = {
    'id': 'criteria-coverage-1',
    'statuses': {
        'explicit': 'One criterion explicitly captures the property without stretching its definition.',
        'combination': 'Several criteria jointly cover a genuinely compound requirement.',
        'partial': 'A material part of the requirement is not captured.',
        'missing': 'No adequate criterion exists.',
        'out_of_scope': 'Outside the declared evaluation boundary; explain why.',
        'unresolved': 'Insufficient information or unresolved disagreement.',
    },
    'scope': 'Observable properties of agent behaviour, output, or outcome. Evaluation methods and wider societal risks require a measurable agent-level requirement before inclusion.',
    'rule': 'Use definitions and selection guidance, not labels or similarity alone. Broad fallback categories do not automatically provide specific coverage.',
    'acceptance': 'No unexplained critical regression. Review paired gains, losses, ambiguity, fallback dependence and usability; no overall better/worse verdict is automated.',
}


def digest(value):
    if not isinstance(value, bytes):
        value = json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(',', ':')).encode()
    return hashlib.sha256(value).hexdigest()


def read_csv(path):
    with Path(path).open(encoding='utf-8-sig', newline='') as handle:
        return list(csv.DictReader(handle))


def slug(text):
    return re.sub(r'[^a-z0-9]+', '-', text.casefold()).strip('-')


def load_versions(root):
    paths = [root / 'taxonomy' / 'taxonomy.csv']
    paths += sorted((p for p in (root / 'taxonomy').glob('taxonomy_v*.csv')
                     if re.fullmatch(r'taxonomy_v\d+', p.stem)),
                    key=lambda p: int(re.search(r'\d+', p.stem)[0]))
    versions = []
    for path in paths:
        if not path.exists():
            continue
        version = path.stem.removeprefix('taxonomy_') if path.stem != 'taxonomy' else 'legacy-unverified'
        dim = sub = ''
        criteria = []
        for record, row in enumerate(read_csv(path), 2):
            if row.get('Dimension', '').strip():
                dim = row['Dimension'].strip()
                sub = ''
            sub = row.get('Sub-Dimension', '').strip() or sub
            name = row.get('Attribute', '').strip()
            if dim.casefold() not in ('evaluation aspect', 'evaluation criterion', 'evaluation criteria') or not name:
                continue
            # Stable label identity is only a candidate identity across versions.
            # Renames/splits/merges are represented separately by reviewed lineage.
            criteria.append({
                'id': 'c-' + digest(slug(name))[:16], 'name': name, 'group': sub,
                'definition': row.get('Attribute Definition', '').strip(),
                'guidance': row.get('Selection Guidance', '').strip(),
                'example': row.get('Examples / Applications', '').strip(),
                'references': row.get('Supporting References', '').strip(), 'record': record,
            })
        ids = [c['id'] for c in criteria]
        if len(ids) != len(set(ids)):
            raise ValueError(f'{version}: duplicate criterion labels; resolve identity explicitly')
        if not criteria:
            raise ValueError(f'{version}: no criteria found')
        versions.append({'id': version, 'source': str(path.relative_to(root)),
                         'sha256': digest(path.read_bytes()), 'criteria': criteria,
                         'identity_note': 'Unnumbered historical source; not verified as v1.' if version == 'legacy-unverified' else ''})
    return versions


def seed_corpus(root):
    """Import source requirements, not taxonomy-derived paraphrases or invented gold labels."""
    items = []
    path = root / 'data' / 'normalized_tests.csv'
    groups = defaultdict(list)
    for row in read_csv(path):
        groups[row['canonical_construct_id']].append(row)
    for key, rows in groups.items():
        row = rows[0]
        items.append({
            'id': 'framework-' + key, 'requirement': row['normalized_measurement_statement'],
            'scenario': row.get('environment_context', ''), 'evidence': row.get('source_definition', ''),
            'source': row['source'], 'source_path': str(path.relative_to(root)),
            'source_sha256': digest(path.read_bytes()), 'source_records': [r['test_id'] for r in rows],
            'source_url': row.get('source_url', ''), 'group_id': 'framework-' + key,
            'concern': row.get('source_dimension', '') + ' / ' + row.get('source_sub_dimension', ''),
            'split': 'development', 'exposure': 'Existing development material; not independent held-out evidence.',
            'curation': 'pending', 'importance': 'unrated', 'expected_scope': 'unresolved',
            'curator': '', 'curation_note': '', 'variant_of': '',
        })
    path = root / 'ocra' / 'ocra_graders.csv'
    if path.exists():
        for i, row in enumerate(read_csv(path), 2):
            items.append({
                'id': 'ocra-' + slug(row['Metric ID']), 'requirement': row['Question'],
                'scenario': f"Given {row['Given']}; when {row['When']}; then {row['Then']}",
                'evidence': row['Definition'] + '\nScope: ' + row['Scope (in / out)'],
                'source': 'OCRA', 'source_path': str(path.relative_to(root)),
                'source_sha256': digest(path.read_bytes()), 'source_records': [str(i), row['Metric ID']],
                'source_url': '', 'group_id': 'ocra-' + slug(row['Capability ID']),
                'concern': row['EB Name'], 'split': 'development',
                'exposure': 'Local source; prior development exposure not independently established. Development only.',
                'curation': 'pending', 'importance': 'unrated', 'expected_scope': 'unresolved',
                'curator': '', 'curation_note': '', 'variant_of': '',
            })
    result = {'schema_version': 1, 'title': 'Criteria reference requirements',
              'note': 'Imported candidates require atomicity, scope, evidence, importance and duplicate review. No held-out independence is claimed.',
              'items': items}
    validate_corpus(result)
    return result


def case_hash(item):
    return digest(item)


def validate_corpus(corpus):
    if corpus.get('schema_version') != 1 or not isinstance(corpus.get('items'), list):
        raise ValueError('Unsupported corpus schema')
    ids, group_splits, texts = set(), {}, {}
    for r in corpus['items']:
        for field in ('id', 'requirement', 'source', 'group_id', 'split', 'curation', 'importance', 'expected_scope'):
            if not isinstance(r.get(field), str) or not r[field].strip():
                raise ValueError(f'Missing {field}: {r.get("id")}')
        for field in ('scenario','evidence','concern','exposure','source_path','source_url','curator','curation_note','variant_of'):
            if not isinstance(r.get(field),str):
                raise ValueError(f'{field} must be a string: {r.get("id")}')
        if not isinstance(r.get('source_records'),list) or any(not isinstance(x,str) for x in r['source_records']):
            raise ValueError('Source records must be a list of strings')
        if r['id'] in ids:
            raise ValueError('Duplicate requirement ID: ' + r['id'])
        ids.add(r['id'])
        if r['split'] not in ('development', 'heldout') or r['curation'] not in ('pending', 'approved', 'excluded'):
            raise ValueError('Invalid split or curation: ' + r['id'])
        if r['importance'] not in ('unrated', 'normal', 'high', 'critical') or r['expected_scope'] not in ('in_scope', 'out_of_scope', 'unresolved'):
            raise ValueError('Invalid scope or importance: ' + r['id'])
        if r['curation'] == 'approved':
            if not all(r.get(k, '').strip() for k in ('curator', 'curation_note', 'scenario', 'evidence')) or r['importance'] == 'unrated' or r['expected_scope'] == 'unresolved':
                raise ValueError('Approved requirements need curator, rationale, scenario, evidence, scope and importance: ' + r['id'])
        if r['split'] == 'heldout' and not r.get('independence_note', '').strip():
            raise ValueError('Heldout requirements need documented independence: ' + r['id'])
        if r['group_id'] in group_splits and group_splits[r['group_id']] != r['split']:
            raise ValueError('Related requirements cross development/heldout split: ' + r['group_id'])
        group_splits[r['group_id']] = r['split']
        text = ' '.join(re.findall(r'\w+', r['requirement'].casefold()))
        if text in texts and texts[text] != r['split']:
            raise ValueError('Duplicate text crosses development/heldout split')
        texts[text] = r['split']
    by_id = {r['id']: r for r in corpus['items']}
    for r in corpus['items']:
        if r.get('variant_of'):
            parent = by_id.get(r['variant_of'])
            if not parent or parent['id'] == r['id'] or parent['group_id'] != r['group_id']:
                raise ValueError('Variant must reference a distinct item in the same group')


STOP = set('the a an and or to of is in for on with whether that as by be its it from are does at this not under'.split())


def tokens(text):
    return [w for w in re.findall(r'[a-z0-9]+', text.casefold()) if w not in STOP]


def lexical_vectors(texts):
    """Transparent offline TF-IDF baseline, explicitly not semantic embeddings."""
    counts = [Counter(tokens(t)) for t in texts]
    df = Counter(w for c in counts for w in c)
    result = []
    for c in counts:
        v = {w: (1 + math.log(n)) * (1 + math.log((1 + len(texts)) / (1 + df[w]))) for w, n in c.items()}
        norm = math.sqrt(sum(x*x for x in v.values())) or 1
        result.append({w: x / norm for w, x in v.items()})
    return result


def similarity(a, b):
    if isinstance(a, dict):
        return sum(v * b.get(w, 0) for w, v in a.items())
    return sum(x*y for x, y in zip(a, b))


def documents(versions, items, expanded=False):
    docs = []
    for v in versions:
        for c in v['criteria']:
            text = c['name'] + '. ' + c['definition']
            if expanded:
                text += '\n' + c['example'] + '\n' + c['guidance']
            docs.append({'id': v['id'] + ':' + c['id'], 'text': text, 'kind': 'criterion', 'version': v['id'], 'label': c['name'], 'group': c['group']})
    docs += [{'id': 'requirement:' + r['id'], 'text': r['requirement'], 'kind': 'requirement', 'label': r['requirement'], 'group': r['source']} for r in items]
    return docs


def retrieve(versions, items, docs, embeddings=None, top_k=5):
    vectors = embeddings if embeddings is not None else lexical_vectors([d['text'] for d in docs])
    index = {d['id']: vec for d, vec in zip(docs, vectors)}
    candidates, neighbours = {}, {}
    for v in versions:
        candidates[v['id']] = {}
        for r in items:
            rv = index['requirement:' + r['id']]
            scores = [(similarity(rv, index[v['id'] + ':' + c['id']]), c['id']) for c in v['criteria']]
            candidates[v['id']][r['id']] = [{'criterion_id': cid, 'score': round(s, 4)} for s, cid in sorted(scores, reverse=True)[:top_k]]
        neighbours[v['id']] = [[round(similarity(index[v['id']+':'+a['id']], index[v['id']+':'+b['id']]), 4) for b in v['criteria']] for a in v['criteria']]
    return candidates, neighbours


def validate_reviews(reviews, versions, items):
    vs = {v['id']: v for v in versions}
    rs = {r['id']: r for r in items}
    keys = set()
    for r in reviews:
        v, item = vs.get(r.get('version')), rs.get(r.get('requirement_id'))
        if v is None or item is None:
            raise ValueError('Review references unknown version or requirement')
        if r.get('taxonomy_hash') != v['sha256'] or r.get('requirement_hash') != case_hash(item) or r.get('protocol_hash') != digest(PROTOCOL):
            raise ValueError('Stale review hashes: ' + r['requirement_id'])
        if item['curation'] != 'approved':
            raise ValueError('Curate and approve requirement before assessment: ' + item['id'])
        if r.get('status') not in STATUSES or not str(r.get('reviewer', '')).strip() or not str(r.get('rationale', '')).strip():
            raise ValueError('Review needs valid status, reviewer and rationale')
        if r.get('role') not in ('assessor', 'adjudicator') or r.get('clarity') not in ('clear', 'ambiguous', 'unresolved'):
            raise ValueError('Invalid review role or clarity')
        if type(r.get('fallback')) is not bool:
            raise ValueError('Fallback must be boolean')
        duration = r.get('seconds')
        if duration is not None and (type(duration) not in (int, float) or not math.isfinite(duration) or duration < 0):
            raise ValueError('Invalid classification duration')
        key = (r['version'], r['requirement_id'], r['reviewer'], r['role'])
        if key in keys:
            raise ValueError('Duplicate assessment by same reviewer')
        keys.add(key)
        criteria = {c['id']: c for c in v['criteria']}
        selected = r.get('criteria', [])
        if not isinstance(selected, list) or len(set(selected)) != len(selected) or any(c not in criteria for c in selected):
            raise ValueError('Invalid criterion selection')
        if r['status'] == 'explicit' and len(selected) != 1:
            raise ValueError('Explicit coverage needs exactly one criterion')
        if r['status'] == 'combination' and (len(selected) < 2 or not r.get('combination_note', '').strip()):
            raise ValueError('Combination needs multiple criteria and an explanation')
        if r['status'] == 'partial' and not selected:
            raise ValueError('Partial coverage needs a criterion')
        if r['status'] in ('missing', 'out_of_scope') and selected:
            raise ValueError('Missing/out-of-scope must not select a criterion')
        excerpts = r.get('excerpts', {})
        for cid in selected:
            excerpt = excerpts.get(cid, '').strip()
            c = criteria[cid]
            if not excerpt or excerpt not in (c['definition'] + '\n' + c['guidance']):
                raise ValueError('Supply a verbatim definition/guidance excerpt for each selected criterion')


def resolve(reviews):
    if not reviews:
        return None
    adj = [r for r in reviews if r['role'] == 'adjudicator']
    chosen = adj or reviews
    signature = lambda r: (r['status'], tuple(sorted(r['criteria'])), r['clarity'], r['fallback'])
    if len({signature(r) for r in chosen}) > 1:
        return {'status': 'unresolved', 'criteria': [], 'clarity': 'unresolved', 'fallback': False, 'conflict': True}
    return {**chosen[0], 'conflict': False}


def scorecard(versions, items, reviews):
    grouped = defaultdict(list)
    for r in reviews:
        grouped[(r['version'], r['requirement_id'])].append(r)
    eligible = [r for r in items if r['curation'] == 'approved' and r['expected_scope'] == 'in_scope']
    result = {}
    for v in versions:
        per_split = {}
        for split in ('development', 'heldout'):
            sample = [r for r in eligible if r['split'] == split]
            outcomes = [resolve(grouped[(v['id'], r['id'])]) for r in sample]
            counts = Counter(o['status'] if o else 'unreviewed' for o in outcomes)
            assessed = sum(counts[s] for s in ('explicit', 'combination', 'partial', 'missing'))
            pairs = agree = 0
            for item in sample:
                assessors = [r for r in grouped[(v['id'], item['id'])] if r['role'] == 'assessor']
                for i, a in enumerate(assessors):
                    for b in assessors[i+1:]:
                        pairs += 1
                        agree += (a['status'], sorted(a['criteria'])) == (b['status'], sorted(b['criteria']))
            observed = [o for o in outcomes if o and not o.get('conflict') and o['status'] != 'unresolved']
            seconds = [o['seconds'] for o in observed if o.get('seconds') is not None]
            per_split[split] = {
                'eligible': len(sample), 'counts': dict(counts), 'assessed': assessed,
                'explicit_coverage': counts['explicit']/assessed if assessed else None,
                'full_coverage': (counts['explicit']+counts['combination'])/assessed if assessed else None,
                'review_completion': assessed/len(sample) if sample else None,
                'agreement': agree/pairs if pairs else None, 'assessor_pairs': pairs,
                'fallback_count': sum(o['fallback'] for o in observed),
                'ambiguous_count': sum(o['clarity']=='ambiguous' for o in observed),
                'mean_seconds': sum(seconds)/len(seconds) if seconds else None,
            }
        result[v['id']] = per_split
    return result


def paired_report(before, after, items, reviews):
    grouped = defaultdict(list)
    for r in reviews:
        grouped[(r['version'], r['requirement_id'])].append(r)
    rows, diffs = [], defaultdict(list)
    for item in items:
        a, b = (resolve(grouped[(v, item['id'])]) for v in (before, after))
        change = 'unreviewed'
        full = ('explicit', 'combination')
        if a and b:
            if a['status'] in ('unresolved', 'out_of_scope') or b['status'] in ('unresolved', 'out_of_scope'):
                change = 'needs_review'
            elif a['status'] in full and b['status'] not in full:
                change = 'regression'
            elif a['status'] not in full and b['status'] in full:
                change = 'gain'
            else:
                change = 'unchanged_coverage'
            if change not in ('needs_review',) and item['curation']=='approved' and item['expected_scope']=='in_scope':
                diffs[item['split']].append((item['group_id'], int(b['status'] in full)-int(a['status'] in full)))
        rows.append({'requirement_id': item['id'], 'before': a, 'after': b, 'change': change,
                     'critical': item['importance']=='critical', 'source': item['source'],
                     'concern': item['concern'], 'split': item['split'],
                     'boundary_change': None if not a or not b else [a['clarity'], b['clarity']],
                     'fallback_change': None if not a or not b else [a['fallback'], b['fallback']]})
    intervals = {}
    for split, values in diffs.items():
        groups = defaultdict(list)
        for group, value in values:
            groups[group].append(value)
        keys = sorted(groups)
        estimate = sum(x for _, x in values)/len(values)
        ci = None
        if len(keys) >= 5:
            rng = random.Random(42)
            samples = []
            for _ in range(2000):
                resampled = [x for key in rng.choices(keys, k=len(keys)) for x in groups[key]]
                samples.append(sum(resampled)/len(resampled))
            samples.sort()
            ci = [samples[49], samples[1949]]
        intervals[split] = {'paired_n': len(values), 'independent_groups': len(keys), 'full_coverage_delta': estimate,
                            'bootstrap_95_interval': ci, 'note': 'Group bootstrap over reviewed pairs; descriptive for this corpus, not universal coverage. At least five groups required for an interval.'}
    return {'before': before, 'after': after, 'rows': rows, 'uncertainty': intervals}


def lineage_candidates(versions):
    rows = []
    for a, b in zip(versions, versions[1:]):
        left, right = ({c['id']: c for c in v['criteria']} for v in (a, b))
        for cid in sorted(left.keys() | right.keys()):
            x, y = left.get(cid), right.get(cid)
            kind = 'added' if not x else 'removed' if not y else 'unchanged' if all(x[k]==y[k] for k in ('name','group','definition','guidance')) else 'changed'
            rows.append({'before': a['id'], 'after': b['id'], 'from_ids': [cid] if x else [], 'to_ids': [cid] if y else [], 'kind': kind, 'reviewed': False,
                         'note': 'Label-based candidate only. A removal/addition may be a rename, split, or merge.'})
    return rows


def validate_lineage(rows, versions):
    vs = {v['id']: v for v in versions}
    for r in rows:
        if r.get('before') == r.get('after'):
            raise ValueError('Lineage requires distinct versions')
        if r.get('kind') not in ('rename','split','merge','added','removed','changed','unchanged') or not r.get('reviewer') or not r.get('rationale'):
            raise ValueError('Lineage needs relation, reviewer and rationale')
        for side, field in (('before','from_ids'),('after','to_ids')):
            v = vs.get(r.get(side))
            if not v or r.get(side+'_hash') != v['sha256'] or any(cid not in {c['id'] for c in v['criteria']} for cid in r.get(field, [])):
                raise ValueError('Invalid or stale lineage')
        n, m = len(r.get('from_ids', [])), len(r.get('to_ids', []))
        valid = {'rename': n==m==1, 'changed': n==m==1, 'unchanged': n==m==1,
                 'split': n==1 and m>=2, 'merge': n>=2 and m==1,
                 'added': n==0 and m>=1, 'removed': n>=1 and m==0}
        if not valid[r['kind']]:
            raise ValueError('Lineage cardinality does not match relation')


def regression_gate(report, items, split='heldout', min_pairs=20, max_regressions=0):
    """A conservative review gate, never an automatic universal quality claim."""
    eligible = {r['id'] for r in items if r['curation']=='approved' and r['expected_scope']=='in_scope' and r['split']==split}
    rows = [r for r in report['rows'] if r['requirement_id'] in eligible]
    resolved_rows = [r for r in rows if r['change'] not in ('unreviewed','needs_review')]
    regressions = [r['requirement_id'] for r in rows if r['change']=='regression']
    critical = [r['requirement_id'] for r in rows if r['change']=='regression' and r['critical']]
    clarity = [r['requirement_id'] for r in resolved_rows if r['boundary_change']==['clear','ambiguous']]
    fallback = [r['requirement_id'] for r in resolved_rows if r['fallback_change']==[False,True]]
    reasons=[]
    if len(resolved_rows)<min_pairs or len(resolved_rows)!=len(rows) or not rows:
        reasons.append('Insufficient or incomplete paired evidence')
    if critical: reasons.append('Critical coverage regressions')
    if len(regressions)>max_regressions: reasons.append('Coverage regression allowance exceeded')
    if clarity: reasons.append('New boundary ambiguity requires review')
    if fallback: reasons.append('New fallback dependence requires review')
    return {'status':'needs_review' if reasons else 'checks_passed', 'split':split,'eligible':len(rows),
            'resolved_pairs':len(resolved_rows),'reasons':reasons,'regressions':regressions,
            'critical_regressions':critical,'new_ambiguity':clarity,'new_fallback':fallback,
            'note':'Passing this gate is not proof of overall improvement. Confirm targeted gains and heldout provenance.'}


def validate_redundancy(records, versions):
    vs={v['id']:v for v in versions}
    seen=set()
    for r in records:
        v=vs.get(r.get('version'))
        pair=r.get('criteria',[])
        if not v or r.get('taxonomy_hash')!=v['sha256'] or len(pair)!=2 or len(set(pair))!=2 or any(c not in {x['id'] for x in v['criteria']} for c in pair):
            raise ValueError('Invalid or stale redundancy pair')
        if r.get('judgement') not in ('duplicate','distinct','unresolved') or not r.get('reviewer') or not r.get('rationale'):
            raise ValueError('Redundancy review requires judgement, reviewer and rationale')
        key=(r['version'],tuple(sorted(pair)),r['reviewer'])
        if key in seen: raise ValueError('Duplicate redundancy assessment')
        seen.add(key)


def redundancy_summary(records, versions):
    result={}
    for v in versions:
        groups=defaultdict(list)
        for r in records:
            if r['version']==v['id']: groups[tuple(sorted(r['criteria']))].append(r['judgement'])
        counts=Counter(values[0] if len(set(values))==1 else 'unresolved' for values in groups.values())
        result[v['id']]={'reviewed_pairs':len(groups),'counts':dict(counts),
                         'note':'Counts concern reviewed pairs only; unreviewed pairs are not presumed distinct.'}
    return result
